#!/usr/bin/env python3
"""本地靶场复跑数据：vertical x N + rules x N，输出可复跑的 JSON/Markdown 数据。

用法:
    python scripts/bench_local_lab.py
    python scripts/bench_local_lab.py --repeats 5 --out-dir calib

只连接本机临时端口上的 labs/vuln-site 靶场；不访问外部目标。
"""
from __future__ import annotations

import argparse
import json
import os
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from collections import Counter
from datetime import datetime
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
LAB_SCRIPT = REPO / "labs" / "vuln-site" / "server.py"


def port_free(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        return sock.connect_ex(("127.0.0.1", port)) != 0


def find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def wait_http(url: str, timeout: float = 15.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=1.5) as resp:
                if resp.status == 200:
                    return True
        except (urllib.error.URLError, TimeoutError, OSError):
            time.sleep(0.15)
    return False


def git_head() -> str | None:
    try:
        out = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=REPO, capture_output=True, text=True, timeout=5,
        )
        return out.stdout.strip() or None
    except Exception:
        return None


def parse_run(run_dir: Path) -> dict:
    events = []
    events_path = run_dir / "events.jsonl"
    if events_path.exists():
        for line in events_path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                events.append(json.loads(line))

    findings: list[dict] = []
    done_payload: dict = {}
    for event in events:
        etype = event.get("type")
        payload = event.get("payload") or {}
        if etype == "finding.created":
            finding = payload.get("finding") or payload
            findings.append(finding)
        elif etype == "finding":
            finding = payload.get("finding") or payload
            findings.append(finding)
        elif etype == "done":
            done_payload = payload

    verdict_counts = Counter(f.get("verdict", "unknown") for f in findings)
    evidence_dir = run_dir / "evidence"
    evidence_files = len(list(evidence_dir.glob("*.json"))) if evidence_dir.is_dir() else 0

    result: dict = {
        "findings": [
            {k: f.get(k) for k in ("rule", "verdict", "severity", "evidence_id", "title")}
            for f in findings
        ],
        "verdict_counts": dict(verdict_counts),
        "evidence_files": evidence_files,
        "event_count": len(events),
        "done_counts": done_payload.get("counts"),
        "rules_count": done_payload.get("rules_count"),
    }

    coverage_path = run_dir / "coverage.json"
    if coverage_path.exists():
        coverage = json.loads(coverage_path.read_text(encoding="utf-8"))
        result["coverage"] = {
            "summary": coverage.get("summary"),
            "by_reason": coverage.get("by_reason"),
            "items": [
                {
                    "path": item.get("path"),
                    "method": item.get("method"),
                    "source": item.get("source"),
                    "status": item.get("status"),
                    "reason": item.get("reason"),
                    "verdict": item.get("verdict"),
                }
                for item in coverage.get("items", [])
            ],
        }
    return result


def run_core(mode: str, url: str, run_id: str, runs_root: Path) -> dict:
    args = [
        sys.executable, "-m", "core.run",
        "--url", url, "--mode", mode,
        "--run-id", run_id, "--runs-root", str(runs_root),
    ]
    env = dict(os.environ)
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    started = time.perf_counter()
    proc = subprocess.run(
        args, cwd=REPO, env=env, capture_output=True, text=True,
        encoding="utf-8", errors="replace", timeout=120,
    )
    duration_ms = round((time.perf_counter() - started) * 1000, 1)
    run_dir = runs_root / run_id
    parsed = parse_run(run_dir)
    parsed.update({
        "run_id": run_id,
        "run_dir": str(run_dir),
        "exit_code": proc.returncode,
        "duration_ms": duration_ms,
    })
    if proc.returncode != 0:
        parsed["stderr_tail"] = (proc.stderr or "")[-500:]
    return parsed


def run_signature(mode: str, run: dict) -> str:
    parts = [f"{f.get('rule')}={f.get('verdict')}" for f in run.get("findings", [])]
    parts.sort()
    extra: list[str] = []
    if mode == "vertical" and run.get("coverage"):
        cov = run["coverage"]
        summary = cov.get("summary") or {}
        extra.append("cov:" + json.dumps(summary, sort_keys=True))
        items = [
            f"{i.get('path')}|{i.get('status')}|{i.get('reason')}|{i.get('verdict')}"
            for i in cov.get("items", [])
        ]
        extra.extend(sorted(items))
    return json.dumps({"findings": parts, "coverage": extra}, sort_keys=True, ensure_ascii=False)


def md_table(headers: list[str], rows: list[list[object]]) -> list[str]:
    lines = ["| " + " | ".join(headers) + " |",
             "|" + "|".join(["---"] * len(headers)) + "|"]
    for row in rows:
        lines.append("| " + " | ".join(str(c) for c in row) + " |")
    return lines


def build_report(data: dict) -> str:
    v = data["vertical"]
    r = data["rules"]
    lines = [
        f"# 本地靶场复跑数据（{data['date']}）",
        "",
        f"> 生成时间：{data['generated_at']} ｜ 脚本：`scripts/bench_local_lab.py` ｜ HEAD：`{data.get('repo_head')}`",
        f"> 靶场：`{data['lab']['url']}`（本地端口，跑完自动关闭）；每次运行目录：`{data['runs_root']}`",
        "",
        "## 1. 重复性摘要",
        "",
        "| 模式 | 重复次数 | 耗时 ms（min/avg/max） | 判定计数（每次一致） | 证据文件数 | 重复一致 |",
        "|---|---:|---|---|---:|---|",
    ]
    for name, block in (("vertical（建面+匿名验证）", v), ("rules（9 条可执行规则）", r)):
        durs = [x["duration_ms"] for x in block["runs"]]
        avg = round(sum(durs) / len(durs), 1) if durs else 0
        counts = block["verdict_counts"]
        counts_text = " / ".join(f"{k}={v_}" for k, v_ in sorted(counts.items())) or "—"
        ev = block["runs"][0]["evidence_files"] if block["runs"] else 0
        lines.append(
            f"| {name} | {len(block['runs'])} | {min(durs):.1f} / {avg} / {max(durs):.1f} | "
            f"{counts_text} | {ev} | {'是' if block['deterministic'] else '否'} |"
        )

    lines += [
        "",
        "## 2. vertical 逐接口结果",
        "",
    ]
    cov = v.get("coverage", {})
    summary = cov.get("summary", {})
    lines.append(
        f"覆盖账本：total={summary.get('total')} · tested={summary.get('tested')} · "
        f"skipped={summary.get('skipped')} · missing={summary.get('missing')}；"
        f"跳过原因：{json.dumps(cov.get('by_reason', {}), ensure_ascii=False)}"
    )
    lines.append("")
    rows = []
    for item in cov.get("items", []):
        rows.append([
            f"`{item.get('path')}`", item.get("source", "—"), item.get("status", "—"),
            item.get("reason", "—"), item.get("verdict") or "—",
        ])
    lines += md_table(["接口", "来源", "状态", "原因", "判定"], rows)

    lines += ["", "## 3. rules 逐规则结果", ""]
    rows = [
        [f"`{f.get('rule')}`", f.get("severity") or "—", f.get("verdict"), f.get("evidence_id") or "—"]
        for f in r["findings"]
    ]
    lines += md_table(["规则", "severity", "判定", "证据"], rows)

    lines += ["", "## 4. 每次运行明细", ""]
    rows = []
    for name, block in (("vertical", v), ("rules", r)):
        for run in block["runs"]:
            counts = " / ".join(f"{k}={v_}" for k, v_ in sorted(run["verdict_counts"].items()))
            rows.append([
                name, run["run_id"], run["exit_code"], run["duration_ms"],
                counts or "—", run["evidence_files"], run["event_count"],
            ])
    lines += md_table(["模式", "run_id", "退出码", "耗时 ms", "判定计数", "证据文件", "事件数"], rows)

    lines += ["", "## 5. 回归校验", ""]
    for name, ok in data["checks"].items():
        lines.append(f"- [{'x' if ok else ' '}] {name}")
    lines.append("")
    lines.append(f"**结论：{'PASS' if data['all_passed'] else 'FAIL'}**")
    lines.append("")
    lines.append("复跑命令：`python scripts/bench_local_lab.py --repeats "
                 f"{data['repeats']}`")
    lines.append("")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repeats", type=int, default=3, help="每个模式的重复次数（默认 3）")
    parser.add_argument(
        "--port", type=int, default=8000,
        help="靶场端口（默认 8000，与 sitemap 固定端口一致；0 表示自动选空闲端口，但 vertical 覆盖会少 1 条）",
    )
    parser.add_argument("--out-dir", default=str(REPO / "calib"), help="数据文件输出目录")
    parser.add_argument("--stamp", default=None, help="运行目录后缀（默认当前时间）")
    args = parser.parse_args()
    if args.repeats < 1:
        parser.error("--repeats 必须 >= 1")
    if args.port < 0 or args.port > 65535:
        parser.error("--port 必须在 0-65535 之间")

    now = datetime.now()
    date_str = now.strftime("%Y-%m-%d")
    stamp = args.stamp or now.strftime("%Y%m%d-%H%M%S")
    runs_root = REPO / "runs" / f"local-bench-{stamp}"
    runs_root.mkdir(parents=True, exist_ok=True)
    if args.port == 0:
        port = find_free_port()
    else:
        port = args.port
        if not port_free(port):
            print(
                f"[bench] port {port} is already in use; stop the process or pass --port 0",
                file=sys.stderr,
            )
            return 3
    url = f"http://127.0.0.1:{port}"
    lab_log = runs_root / "lab-server.log"

    env = dict(os.environ)
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    with open(lab_log, "w", encoding="utf-8") as log_handle:
        lab = subprocess.Popen(
            [sys.executable, str(LAB_SCRIPT), "--port", str(port)],
            cwd=REPO, env=env, stdout=log_handle, stderr=subprocess.STDOUT,
        )
        try:
            if not wait_http(url):
                print("[bench] lab server did not become ready", file=sys.stderr)
                return 2

            vertical_runs = [
                run_core("vertical", url, f"vertical-{i}", runs_root)
                for i in range(1, args.repeats + 1)
            ]
            rules_runs = [
                run_core("rules", url, f"rules-{i}", runs_root)
                for i in range(1, args.repeats + 1)
            ]
        finally:
            lab.terminate()
            try:
                lab.wait(timeout=5)
            except subprocess.TimeoutExpired:
                lab.kill()

    def combine(runs: list[dict]) -> dict:
        counts: Counter = Counter()
        for run in runs:
            counts.update(run.get("verdict_counts", {}))
        first = runs[0]
        if args.repeats > 1:
            per_run = [Counter(run.get("verdict_counts", {})) for run in runs]
            averaged = {k: per_run[0][k] for k in per_run[0]}
        else:
            averaged = dict(first.get("verdict_counts", {}))
        sigs = {run_signature("vertical" if first["run_id"].startswith("vertical") else "rules", run)
                for run in runs}
        block = {
            "runs": [
                {k: run.get(k) for k in (
                    "run_id", "run_dir", "exit_code", "duration_ms",
                    "verdict_counts", "evidence_files", "event_count", "rules_count",
                )}
                for run in runs
            ],
            "verdict_counts": averaged,
            "deterministic": len(sigs) == 1 and all(run["exit_code"] == 0 for run in runs),
            "findings": first.get("findings", []),
        }
        if "coverage" in first:
            block["coverage"] = first["coverage"]
        return block

    vertical = combine(vertical_runs)
    rules = combine(rules_runs)

    v_summary = (vertical.get("coverage") or {}).get("summary") or {}
    checks = {
        "vertical 重复判定一致": vertical["deterministic"],
        "rules 重复判定一致": rules["deterministic"],
        "vertical 覆盖账本 total=17": v_summary.get("total") == 17,
        "vertical tested=8 / skipped=9 / missing=0":
            (v_summary.get("tested"), v_summary.get("skipped"), v_summary.get("missing")) == (8, 9, 0),
        "vertical 判定 2 confirmed / 3 inconclusive / 3 not_vuln":
            (vertical["verdict_counts"].get("confirmed"),
             vertical["verdict_counts"].get("inconclusive"),
             vertical["verdict_counts"].get("not_vuln")) == (2, 3, 3),
        "rules 9 条规则全执行": len(rules["findings"]) == 9,
        "rules 判定 7 confirmed / 0 inconclusive / 2 not_vuln":
            (rules["verdict_counts"].get("confirmed"),
             rules["verdict_counts"].get("inconclusive", 0),
             rules["verdict_counts"].get("not_vuln")) == (7, 0, 2),
    }
    data = {
        "generated_at": now.isoformat(timespec="seconds"),
        "date": date_str,
        "repo_head": git_head(),
        "python": sys.version.split()[0],
        "repeats": args.repeats,
        "runs_root": str(runs_root),
        "lab": {"script": "labs/vuln-site/server.py", "port": port, "url": url},
        "vertical": vertical,
        "rules": rules,
        "checks": checks,
        "all_passed": all(checks.values()),
    }

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    json_path = out_dir / f"local-lab-bench-{date_str}.json"
    md_path = out_dir / f"local-lab-bench-{date_str}.md"
    json_path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    md_path.write_text(build_report(data), encoding="utf-8")
    print(f"[bench] vertical: {vertical['verdict_counts']} deterministic={vertical['deterministic']}")
    print(f"[bench] rules:    {rules['verdict_counts']} deterministic={rules['deterministic']}")
    print(f"[bench] data -> {json_path}")
    print(f"[bench] report -> {md_path}")
    print(f"[bench] {'PASS' if data['all_passed'] else 'FAIL'} checks={sum(checks.values())}/{len(checks)}")
    return 0 if data["all_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
