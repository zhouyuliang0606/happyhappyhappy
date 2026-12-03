"""preflight core runner: decoupled scan engine + CLI + plain-language report + JSONL."""
from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import asdict
from datetime import datetime
import html
import json
from pathlib import Path
import random
import secrets
from urllib.parse import urlparse

import httpx

from core.judge import STRATEGIES
from core.loader import load_rules
from core.models import (
    BODY_PREVIEW_LEN,
    Evidence,
    Finding,
    HttpResp,
    RANDOM_PATHS,
    RETRIES,
    RuleSpec,
    SEV_CN,
    SEV_RANK,
    TIMEOUT,
    UA_POOL,
    media_type,
    normalize_sha,
    now_iso,
    sha256_hex,
)

DEFAULT_RULES_DIR = Path(__file__).resolve().parent.parent / "rules"


def fetch(url: str, method: str = "GET", retries: int = RETRIES, extra_headers: dict[str, str] | None = None) -> HttpResp | None:
    """带 UA 池、重试与重定向跟随的匿名 HTTP 请求；失败返回 None。"""
    for attempt in range(retries + 1):
        ua = random.choice(UA_POOL)
        req_headers = {"User-Agent": ua}
        if extra_headers:
            req_headers.update(extra_headers)
        try:
            r = httpx.request(
                method,
                url,
                headers=req_headers,
                timeout=TIMEOUT,
                verify=True,
                follow_redirects=True,
            )
            headers = {k.lower(): v for k, v in r.headers.items()}
            chain = [str(h.url) for h in r.history] + [str(r.url)]
            return HttpResp(r.status_code, headers, r.content, str(r.url), chain, ua)
        except (httpx.TimeoutException, httpx.HTTPError):
            if attempt == retries:
                return None
        except Exception:
            return None
    return None


def save_evidence(ev: Evidence, run_dir: Path, *, expected_host: str | None = None) -> str:
    """落盘证据；A1 硬断言：同一 run 内绝不允许写入第二个 host。"""
    if expected_host and ev.host != expected_host:
        raise ValueError(f"A1 host 冲突：run 目标为 {expected_host!r}，拒绝写入来自 {ev.host!r} 的证据 ({ev.id})")
    ev_dir = run_dir / "evidence"
    ev_dir.mkdir(parents=True, exist_ok=True)
    for existing in ev_dir.glob("*.json"):
        if existing.stem == ev.id:
            continue
        prev = json.loads(existing.read_text(encoding="utf-8"))
        prev_host = prev.get("host")
        if prev_host and prev_host != ev.host:
            raise ValueError(f"A1 host 冲突：run 目录已存在主机 {prev_host!r}，拒绝写入 {ev.host!r} ({ev.id})")
    (ev_dir / f"{ev.id}.json").write_text(json.dumps(asdict(ev), ensure_ascii=False, indent=2), encoding="utf-8")
    return ev.id


def make_evidence(
    eid: str,
    url: str,
    host: str,
    resp: HttpResp | None,
    *,
    method: str = "GET",
    label: str,
    summary: str,
    kind: str = "probe",
    samples: list[dict] | None = None,
) -> Evidence:
    body = resp.body if resp else b""
    full_hash = sha256_hex(body) if resp else ""
    norm_hash = normalize_sha(body, url) if resp else ""
    return Evidence(
        id=eid,
        kind=kind,
        label=label,
        summary=summary,
        method=method,
        url=url,
        host=urlparse(url).netloc or host,
        final_url=resp.final_url if resp else url,
        redirect_chain=resp.redirect_chain if resp else [url],
        content_type=resp.headers.get("content-type", "") if resp else "",
        status=resp.status if resp else 0,
        bytes=len(body),
        req_headers={"User-Agent": resp.ua if resp else UA_POOL[0]},
        resp_headers=resp.headers if resp else {},
        body_sha256=full_hash,
        body_full_sha256=full_hash,
        norm_sha256=norm_hash,
        body_preview=body[:BODY_PREVIEW_LEN].decode("utf-8", errors="replace") if resp else "<request failed>",
        ts=now_iso(),
        samples=samples or [],
    )


def take_baseline(origin: str, host: str, run_dir: Path) -> tuple[dict | None, Evidence | None]:
    """C1 + 归一化双深度基线：3 个一级随机路径 + 1 个二级随机路径。"""
    probe_urls = [f"{origin}/{secrets.token_hex(8)}" for _ in range(RANDOM_PATHS)]
    probe_urls.append(f"{origin}/{secrets.token_hex(6)}/{secrets.token_hex(6)}")

    samples_raw: list[tuple[str, HttpResp, str, str]] = []
    sample_records: list[dict] = []
    for url in probe_urls:
        resp = fetch(url, retries=1)
        if resp is not None:
            h = sha256_hex(resp.body)
            nh = normalize_sha(resp.body, url)
            samples_raw.append((url, resp, h, nh))
            sample_records.append({
                "url": url,
                "final_url": resp.final_url,
                "status": resp.status,
                "bytes": len(resp.body),
                "sha256": h,
                "norm_sha256": nh,
                "content_type": resp.headers.get("content-type", ""),
            })
    if not samples_raw:
        return None, None

    root_samples = samples_raw[: min(RANDOM_PATHS, len(samples_raw))]
    counts = Counter((r.status, len(r.body)) for _, r, _, _ in root_samples)
    top_key, top_cnt = counts.most_common(1)[0]
    chosen_url, chosen_resp, chosen_hash, chosen_nh = next(
        (u, r, h, nh) for u, r, h, nh in root_samples if (r.status, len(r.body)) == top_key
    )

    templates: list[dict] = []
    seen_tpl: set[tuple[int, str, str]] = set()
    for _, r, h, nh in samples_raw:
        mt = media_type(r.headers.get("content-type", ""))
        key = (r.status, mt, nh)
        if key not in seen_tpl:
            seen_tpl.add(key)
            templates.append({"status": r.status, "bytes": len(r.body), "sha256": h, "norm_sha256": nh, "media_type": mt})

    note = (
        f"为了识别“假正常页面（软 404）”与不同层级的错误模板，我们随机访问了 {len(samples_raw)} 个必然不存在的地址"
        f"（一级路径 {top_cnt}/{len(root_samples)} 次一致：状态码 {chosen_resp.status}、大小 {len(chosen_resp.body)} 字节；"
        f"共提取出 {len(templates)} 种归一化错误模板）。后续检查命中同一模板时会自动排除，避免噪音误报。"
    )
    ev = make_evidence("base-001", chosen_url, host, chosen_resp, label="不存在页面对照基准", summary=note, kind="baseline", samples=sample_records)
    save_evidence(ev, run_dir, expected_host=host)
    baseline = {
        "id": ev.id,
        "status": ev.status,
        "bytes": ev.bytes,
        "sha256": chosen_hash,
        "norm_sha256": chosen_nh,
        "templates": templates,
        "sample_count": len(samples_raw),
    }
    return baseline, ev


def resolve_target_urls(raw_url: str, origin: str, rule: RuleSpec, auth_path: str | None) -> list[str]:
    """解析单路径或多路径规则；若命令行显式传了 --auth-path 则优先覆盖 authz 路径。"""
    if auth_path and rule.id == "authz.anonymous.access":
        p = auth_path if auth_path.startswith("/") else f"/{auth_path}"
        return [f"{origin}{p}"]
    raw_paths = rule.request.get("paths") or [rule.request["path"]]
    urls: list[str] = []
    for path_tpl in raw_paths:
        tpl = str(path_tpl)
        if tpl == "{target}":
            parsed = urlparse(raw_url)
            urls.append(raw_url if parsed.path else f"{raw_url}/")
        elif tpl == "{auth_path}":
            p = (auth_path or "/api/admin")
            p = p if p.startswith("/") else f"/{p}"
            urls.append(f"{origin}{p}")
        elif tpl == "{random_path}":
            urls.append(f"{origin}/{secrets.token_hex(12)}")
        else:
            p = tpl if tpl.startswith("/") else f"/{tpl}"
            urls.append(f"{origin}{p}")
    return urls


def save_state(run_dir: Path, state: dict) -> None:
    (run_dir / "state.json").write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")


def load_state(run_dir: Path) -> dict | None:
    p = run_dir / "state.json"
    if not p.exists():
        return None
    return json.loads(p.read_text(encoding="utf-8"))


def load_evidences_from_dir(run_dir: Path) -> list[Evidence]:
    ev_dir = run_dir / "evidence"
    if not ev_dir.exists():
        return []
    out: list[Evidence] = []
    for f in sorted(ev_dir.glob("*.json")):
        raw = json.loads(f.read_text(encoding="utf-8"))
        out.append(Evidence(**raw))
    return out


def render_report(url: str, findings: list[Finding], evidences: list[Evidence]) -> str:
    confirmed = [f for f in findings if f.verdict == "confirmed"]
    inconclusive = [f for f in findings if f.verdict == "inconclusive"]
    not_vuln = [f for f in findings if f.verdict == "not_vuln"]

    if confirmed:
        top_sev = max(confirmed, key=lambda f: SEV_RANK.get(f.severity, 0)).severity
        summary = f"本次共检查 {len(findings)} 项，**发现 {len(confirmed)} 个确认存在的问题**（最高风险：{SEV_CN[top_sev]}）。"
    else:
        summary = f"本次共检查 {len(findings)} 项，**未发现确认存在的问题**。"
    if inconclusive:
        summary += f"另有 **{len(inconclusive)} 项无法自动确认**（例如被防火墙拦下、异常错误页或页面异常），需要人工看一眼。"

    lines = [
        "# 网站上线前安全自检报告",
        "",
        "| 项目 | 内容 |",
        "|---|---|",
        f"| 检查目标 | {url} |",
        f"| 检查时间 | {now_iso()} |",
        f"| 总体结果 | {len(confirmed)} 项确认有问题 · {len(inconclusive)} 项待人工确认 · {len(not_vuln)} 项未发现问题 |",
        "",
        "## 一句话总结",
        "",
        summary,
        "",
        "## 检查结论",
        "",
    ]

    for idx, f in enumerate(confirmed, 1):
        lines += [
            f"### {idx}. 【{SEV_CN[f.severity]}】{f.title}",
            "",
            f"- **为什么有问题**：{f.reason}",
            f"- **怎么修复**：{f.advice}",
            f"- **依据证据**：见下文「{f.evidence_id}」（原始文件 `evidence/{f.evidence_id}.json`）",
            "",
        ]

    if inconclusive:
        lines += ["### 需要人工确认的项", ""]
        for f in inconclusive:
            lines.append(f"- **{f.title}**（证据 `{f.evidence_id}`）：{f.reason}")
        lines.append("")

    if not_vuln:
        lines += ["### 已确认正常的项", ""]
        for f in not_vuln:
            lines.append(f"- **{f.title}**（证据 `{f.evidence_id}`）：{f.reason}")
        lines.append("")

    lines += ["## 核验过程与证据（白话说明）", ""]
    for ev in evidences:
        short_hash = ev.body_full_sha256[:8] if ev.body_full_sha256 else "无"
        lines += [
            f"### {ev.id} · {ev.label}",
            "",
            ev.summary,
            "",
            f"- **请求地址**：{ev.url}（主机 `{ev.host}`）",
        ]
        if len(ev.redirect_chain) > 1:
            lines.append(f"- **重定向路径**：{' → '.join(ev.redirect_chain)}")
        lines += [
            f"- **返回结果**：状态码 {ev.status}，类型 `{ev.content_type or '未知'}`，大小 {ev.bytes} 字节（完整指纹 `{short_hash}`）",
            "",
            "<details>",
            f"<summary>查看实际响应头与技术细节（共 {len(ev.resp_headers)} 个响应头，原始凭证见 evidence/{ev.id}.json）</summary>",
            "",
        ]
        if ev.resp_headers:
            lines += ["实际响应头（完整列表）：", ""]
            lines += [f"- `{k}`: `{v}`" for k, v in ev.resp_headers.items()]
        else:
            lines.append("（本次请求未收到服务器响应头）")
        if ev.samples:
            lines += ["", f"基线采样记录（共 {len(ev.samples)} 次）：", ""]
            for i, s in enumerate(ev.samples, 1):
                lines.append(f"- 第 {i} 次：`{s['url']}` → 状态码 {s['status']}，{s['bytes']} 字节，指纹 `{s['sha256'][:8]}`")
        lines += ["", "</details>", ""]

    return "\n".join(lines).rstrip() + "\n"


def render_html_report(url: str, findings: list[Finding], evidences: list[Evidence]) -> str:
    """生成单文件离线 HTML 报告：可直接拖拽发给同事，双击浏览器打开，支持打印 PDF 与一键复制摘要。"""
    esc = html.escape
    confirmed = [f for f in findings if f.verdict == "confirmed"]
    inconclusive = [f for f in findings if f.verdict == "inconclusive"]
    not_vuln = [f for f in findings if f.verdict == "not_vuln"]
    ts = now_iso()

    if confirmed:
        top_sev = max(confirmed, key=lambda f: SEV_RANK.get(f.severity, 0)).severity
        summary_text = f"本次共检查 {len(findings)} 项，发现 {len(confirmed)} 个确认存在的问题（最高风险：{SEV_CN[top_sev]}）。"
    else:
        summary_text = f"本次共检查 {len(findings)} 项，未发现确认存在的问题。"
    if inconclusive:
        summary_text += f"另有 {len(inconclusive)} 项无法自动确认（如被拦截或异常错误页），需要人工复核。"

    sev_color = {"critical": "#dc2626", "high": "#ea580c", "medium": "#d97706", "low": "#2563eb"}

    confirmed_html = ""
    for idx, f in enumerate(confirmed, 1):
        c = sev_color.get(f.severity, "#475569")
        confirmed_html += f"""
        <div class="card issue">
          <div class="card-head">
            <span class="badge" style="background:{c}">{SEV_CN[f.severity]}</span>
            <strong>{idx}. {esc(f.title)}</strong>
          </div>
          <p><strong>为什么有问题：</strong>{esc(f.reason)}</p>
          <p><strong>怎么修复：</strong>{esc(f.advice)}</p>
          <p class="meta">依据证据：<a href="#{esc(f.evidence_id)}">{esc(f.evidence_id)}</a>（原始文件 <code>evidence/{esc(f.evidence_id)}.json</code>）</p>
        </div>"""

    inc_html = ""
    if inconclusive:
        items = "".join(
            f'<li><strong>{esc(f.title)}</strong>（<a href="#{esc(f.evidence_id)}">{esc(f.evidence_id)}</a>）：{esc(f.reason)}</li>'
            for f in inconclusive
        )
        inc_html = f'<div class="card warn"><h3>需要人工确认的项</h3><ul>{items}</ul></div>'

    ok_html = ""
    if not_vuln:
        items = "".join(
            f'<li><strong>{esc(f.title)}</strong>（<a href="#{esc(f.evidence_id)}">{esc(f.evidence_id)}</a>）：{esc(f.reason)}</li>'
            for f in not_vuln
        )
        ok_html = f'<div class="card ok"><h3>已确认正常的项</h3><ul>{items}</ul></div>'

    ev_cards = ""
    for ev in evidences:
        short_hash = ev.body_full_sha256[:8] if ev.body_full_sha256 else "无"
        chain_row = (
            f"<p class='meta'><strong>重定向路径：</strong>{esc(' → '.join(ev.redirect_chain))}</p>"
            if len(ev.redirect_chain) > 1
            else ""
        )
        hdr_rows = (
            "".join(f"<tr><td><code>{esc(k)}</code></td><td><code>{esc(v)}</code></td></tr>" for k, v in ev.resp_headers.items())
            if ev.resp_headers
            else "<tr><td colspan='2'>（本次请求未收到服务器响应头）</td></tr>"
        )
        sample_rows = ""
        if ev.samples:
            s_li = "".join(
                f"<li>第 {i} 次：<code>{esc(s['url'])}</code> → 状态码 {s['status']}，{s['bytes']} 字节，指纹 <code>{esc(s['sha256'][:8])}</code></li>"
                for i, s in enumerate(ev.samples, 1)
            )
            sample_rows = f"<p><strong>基线采样记录（共 {len(ev.samples)} 次）：</strong></p><ul>{s_li}</ul>"

        ev_cards += f"""
        <div class="card ev" id="{esc(ev.id)}">
          <div class="card-head"><strong>{esc(ev.id)} · {esc(ev.label)}</strong></div>
          <p>{esc(ev.summary)}</p>
          <p class="meta"><strong>请求地址：</strong><code>{esc(ev.url)}</code>（主机 <code>{esc(ev.host)}</code>）</p>
          {chain_row}
          <p class="meta"><strong>返回结果：</strong>状态码 {ev.status} · 类型 <code>{esc(ev.content_type or '未知')}</code> · 大小 {ev.bytes} 字节 · 指纹 <code>{esc(short_hash)}</code></p>
          <details>
            <summary>查看实际响应头与技术细节（共 {len(ev.resp_headers)} 个响应头）</summary>
            <table><tbody>{hdr_rows}</tbody></table>
            {sample_rows}
          </details>
        </div>"""

    return f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>网站上线前安全自检报告 · {esc(url)}</title>
<style>
  body{{font-family:-apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Microsoft YaHei",sans-serif;background:#f8fafc;color:#0f172a;margin:0;padding:24px;line-height:1.65}}
  .wrap{{max-width:880px;margin:0 auto}}
  .header{{background:#fff;border:1px solid #e2e8f0;border-radius:12px;padding:20px 24px;margin-bottom:16px}}
  h1{{margin:0 0 8px;font-size:22px}}
  h2{{font-size:17px;margin:24px 0 12px;border-left:4px solid #2563eb;padding-left:10px}}
  h3{{font-size:15px;margin:0 0 8px}}
  .kpis{{display:flex;gap:10px;flex-wrap:wrap;margin:12px 0}}
  .kpi{{padding:6px 12px;border-radius:8px;font-size:13px;font-weight:600}}
  .kpi-bad{{background:#fef2f2;color:#b91c1c}} .kpi-warn{{background:#fffbeb;color:#b45309}} .kpi-ok{{background:#f0fdf4;color:#15803d}}
  .summary{{background:#eff6ff;border:1px solid #bfdbfe;border-radius:10px;padding:14px 18px;margin-bottom:16px;font-size:15px}}
  .card{{background:#fff;border:1px solid #e2e8f0;border-radius:10px;padding:16px 20px;margin-bottom:12px}}
  .card.issue{{border-left:4px solid #dc2626}} .card.warn{{border-left:4px solid #d97706}} .card.ok{{border-left:4px solid #16a34a}}
  .card-head{{display:flex;align-items:center;gap:8px;margin-bottom:8px;font-size:15px}}
  .badge{{color:#fff;font-size:12px;padding:2px 8px;border-radius:6px;font-weight:600}}
  .meta{{font-size:13px;color:#475569;margin:4px 0}}
  code{{background:#f1f5f9;padding:1px 5px;border-radius:4px;font-size:12.5px;word-break:break-all}}
  ul{{margin:6px 0 0 18px;padding:0}} li{{margin:4px 0}}
  details{{margin-top:10px;font-size:13px}} summary{{cursor:pointer;color:#2563eb;font-weight:500}}
  table{{width:100%;border-collapse:collapse;margin-top:8px;font-size:12.5px}}
  td{{border-top:1px solid #e2e8f0;padding:4px 8px;vertical-align:top}} td:first-child{{white-space:nowrap;color:#334155}}
  .actions{{margin-top:12px;display:flex;gap:8px}}
  button{{border:1px solid #cbd5e1;background:#fff;color:#0f172a;padding:6px 12px;border-radius:6px;cursor:pointer;font-size:13px}}
  button:hover{{background:#f1f5f9}}
  @media print{{.actions{{display:none}} body{{background:#fff;padding:0}}}}
</style>
</head>
<body>
<div class="wrap">
  <div class="header">
    <h1>网站上线前安全自检报告</h1>
    <div class="meta">检查目标：<code>{esc(url)}</code> &nbsp;·&nbsp; 检查时间：{esc(ts)}</div>
    <div class="kpis">
      <span class="kpi kpi-bad">{len(confirmed)} 项确认有问题</span>
      <span class="kpi kpi-warn">{len(inconclusive)} 项待人工确认</span>
      <span class="kpi kpi-ok">{len(not_vuln)} 项未发现问题</span>
    </div>
    <div class="actions">
      <button onclick="navigator.clipboard.writeText(document.getElementById('sum').innerText).then(()=>alert('已复制摘要'))">复制摘要发群</button>
      <button onclick="window.print()">打印 / 导出 PDF</button>
    </div>
  </div>
  <div class="summary" id="sum">{esc(summary_text)}</div>
  <h2>检查结论</h2>
  {confirmed_html}
  {inc_html}
  {ok_html}
  <h2>核验过程与证据（白话说明）</h2>
  {ev_cards}
</div>
</body>
</html>
"""


def run_scan(
    url: str | None = None,
    *,
    rules_dir: Path = DEFAULT_RULES_DIR,
    rule_ids: list[str] | None = None,
    auth_path: str | None = None,
    no_baseline: bool = False,
    runs_root: Path = Path("runs"),
    resume_dir: Path | None = None,
) -> dict:
    """核心扫描入口（与 CLI 解耦；支持多路径与 state.json 断点续跑）。"""
    state: dict | None = None
    if resume_dir is not None:
        state = load_state(resume_dir)
        if not state:
            raise FileNotFoundError(f"无法续跑：未找到 {resume_dir / 'state.json'}")
        run_dir = resume_dir
        raw_url = str(state["target"]).rstrip("/")
    else:
        if not url:
            raise ValueError("必须提供 --url 或 --resume")
        raw_url = url.rstrip("/")
        run_id = datetime.now().strftime("%Y%m%d-%H%M%S")
        run_dir = runs_root / run_id
        if run_dir.exists():
            run_dir = runs_root / f"{run_id}-{secrets.token_hex(2)}"
        run_dir.mkdir(parents=True, exist_ok=True)
        state = {"run_id": run_dir.name, "target": raw_url, "steps": []}
        save_state(run_dir, state)

    parsed = urlparse(raw_url)
    origin = f"{parsed.scheme}://{parsed.netloc}"
    host = parsed.netloc
    rules = load_rules(rules_dir, rule_ids=rule_ids)

    done_steps: dict[str, dict] = {s["id"]: s for s in state.get("steps", []) if s.get("status") == "done"}
    skipped_steps: list[str] = []

    baseline: dict | None = None
    if not no_baseline:
        if "baseline" in done_steps:
            baseline = done_steps["baseline"].get("data")
            skipped_steps.append("baseline")
        else:
            baseline, _ = take_baseline(origin, host, run_dir)
            state["steps"] = [s for s in state["steps"] if s["id"] != "baseline"]
            state["steps"].append({"id": "baseline", "status": "done", "data": baseline})
            save_state(run_dir, state)

    findings: list[Finding] = []
    verdict_priority = {"confirmed": 3, "inconclusive": 2, "not_vuln": 1}

    for idx, rule in enumerate(rules, 1):
        if rule.id in done_steps and "finding" in done_steps[rule.id]:
            findings.append(Finding(**done_steps[rule.id]["finding"]))
            skipped_steps.append(rule.id)
            continue

        eid = f"ev-{idx:03d}"
        fid = f"F-{idx:03d}"
        method = str(rule.request.get("method", "GET")).upper()
        extra_headers = rule.request.get("headers") or None
        targets = resolve_target_urls(raw_url, origin, rule, auth_path)

        best: tuple[int, str, str, str, str, HttpResp | None] | None = None
        for target in targets:
            resp = None if (rule.strategy == "negative_control" and not baseline) else fetch(target, method=method, extra_headers=extra_headers)
            verdict, reason, summary = STRATEGIES[rule.strategy](resp, baseline, target, rule.params, rules)
            prio = verdict_priority.get(verdict, 0)
            if best is None or prio > best[0]:
                best = (prio, verdict, reason, summary, target, resp)
            if verdict == "confirmed":
                break

        assert best is not None
        _, verdict, reason, summary, chosen_target, chosen_resp = best
        ev = make_evidence(eid, chosen_target, host, chosen_resp, method=method, label=rule.label, summary=summary)
        save_evidence(ev, run_dir, expected_host=host)

        finding = Finding(
            id=fid,
            rule=rule.id,
            tier=rule.tier,
            title=rule.name,
            severity=rule.severity,
            verdict=verdict,
            evidence_id=eid,
            reason=reason,
            advice=rule.advice if verdict == "confirmed" else "",
        )
        findings.append(finding)
        state["steps"] = [s for s in state["steps"] if s["id"] != rule.id]
        state["steps"].append({"id": rule.id, "status": "done", "finding": asdict(finding)})
        save_state(run_dir, state)

    evidences = load_evidences_from_dir(run_dir)
    ordered_ev = sorted(evidences, key=lambda e: (0 if e.kind == "probe" else 1, e.id))
    report = render_report(raw_url, findings, ordered_ev)
    report_path = run_dir / "report.md"
    report_path.write_text(report, encoding="utf-8")

    html_report = render_html_report(raw_url, findings, ordered_ev)
    html_path = run_dir / "report.html"
    html_path.write_text(html_report, encoding="utf-8")

    return {
        "run_id": run_dir.name,
        "target": raw_url,
        "run_dir": str(run_dir),
        "report_path": str(report_path),
        "html_report_path": str(html_path),
        "state_path": str(run_dir / "state.json"),
        "skipped_steps": skipped_steps,
        "rules_count": len(rules),
        "findings": findings,
        "evidences": ordered_ev,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="preflight core runner (YAML rules + strategy registry + state.json resume)")
    parser.add_argument("--url", help="目标 URL，例如 https://example.com")
    parser.add_argument("--resume", help="从已有 run 目录断点续跑，例如 runs/20261203-125733")
    parser.add_argument("--rules", help="逗号分隔的规则 ID，例如 hdr.missing.hsts,exposure.git")
    parser.add_argument("--rules-dir", default=str(DEFAULT_RULES_DIR), help="YAML 规则目录，默认 rules/")
    parser.add_argument("--auth-path", default=None, help="覆盖匿名越权探测路径，例如 /rest/admin/application-configuration")
    parser.add_argument("--no-baseline", action="store_true", help="跳过基线采样")
    parser.add_argument("--jsonl", action="store_true", help="输出 JSONL 事件流（供 API/jq 消费）")
    args = parser.parse_args(argv)

    if not args.url and not args.resume:
        parser.error("必须提供 --url 或 --resume")

    rule_ids = [x.strip() for x in args.rules.split(",") if x.strip()] if args.rules else None
    result = run_scan(
        args.url,
        rules_dir=Path(args.rules_dir),
        rule_ids=rule_ids,
        auth_path=args.auth_path,
        no_baseline=args.no_baseline,
        resume_dir=Path(args.resume) if args.resume else None,
    )

    if args.jsonl:
        for f in result["findings"]:
            print(json.dumps({"type": "finding", **asdict(f)}, ensure_ascii=False))
        print(json.dumps({"type": "done", "run_id": result["run_id"], "report": result["report_path"], "html": result["html_report_path"]}, ensure_ascii=False))
        return 0

    counts = Counter(f.verdict for f in result["findings"])
    resume_note = f", resumed_skipped={len(result['skipped_steps'])}" if result["skipped_steps"] else ""
    print(f"[preflight] target={result['target']} (yaml_rules={result['rules_count']}{resume_note})")
    print(f"[preflight] verdicts: {counts['confirmed']} confirmed / {counts['inconclusive']} inconclusive / {counts['not_vuln']} not_vuln")
    for f in result["findings"]:
        print(f"  - [{f.tier}] {f.rule}: {f.verdict} ({f.evidence_id}) — {f.reason}")
    print(f"[preflight] report(md):   {result['report_path']}")
    print(f"[preflight] report(html): {result['html_report_path']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
