"""preflight core runner: decoupled scan engine + CLI + plain-language report + JSONL."""
from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import asdict
from datetime import datetime
import html
import json
import os
from pathlib import Path
import random
import re
import secrets
import sys
import time
from typing import Callable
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
    is_html_body,
    is_same_template,
    is_waf_or_block,
    media_type,
    normalize_sha,
    now_iso,
    sha256_hex,
)
from core.surface import build_surface

DEFAULT_RULES_DIR = Path(__file__).resolve().parent.parent / "rules"
RUN_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,79}$")


def validate_run_id(run_id: str) -> str:
    if not RUN_ID_RE.fullmatch(run_id):
        raise ValueError(f"非法 run_id={run_id!r}：只允许字母、数字、点、下划线与短横线（1-80 字符）")
    return run_id


def last_event_seq(run_dir: Path) -> int:
    events_path = run_dir / "events.jsonl"
    if not events_path.exists():
        return 0
    last = 0
    for line in events_path.read_text(encoding="utf-8").splitlines():
        try:
            last = max(last, int(json.loads(line).get("seq", 0)))
        except (ValueError, json.JSONDecodeError):
            continue
    return last


def make_event_emitter(
    run_id: str,
    run_dir: Path,
    on_event: Callable[[dict], None] | None,
) -> Callable[[str, dict], dict]:
    """事件同时写 events.jsonl 并回调；seq 单调递增，供 SSE 断线重放。"""
    seq = last_event_seq(run_dir)

    def emit(event_type: str, payload: dict) -> dict:
        nonlocal seq
        seq += 1
        event = {"seq": seq, "ts": now_iso(), "run_id": run_id, "type": event_type, "payload": payload}
        with (run_dir / "events.jsonl").open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(event, ensure_ascii=False) + "\n")
        if on_event is not None:
            on_event(event)
        return event

    return emit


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


COVERAGE_REASON_CN = {
    "business_data": "确认匿名可读业务数据",
    "auth_denied": "鉴权正常（401/403/跳登录）",
    "not_deployed": "路径不存在（与基线一致）",
    "public_data": "公开配置/展示数据",
    "page_not_api": "返回页面而非接口",
    "ambiguous_json": "200 + JSON 但语义不明",
    "waf_or_error": "被拦截/限流/异常",
    "unstable": "两次响应不一致",
    "unreachable": "请求失败或超时",
    "not_api_endpoint": "非 API 接口（本目标已有 API 候选）",
    "dynamic_path": "路径含变量，暂不探测",
    "method_not_get": "非 GET 方法，v1 不探测",
    "side_effect_path": "疑似状态变更路径，跳过",
    "probe_budget": "超出单次探测预算",
    "homepage_unreachable": "首页不可达，未能建面",
}


def coverage_reason_text(reason: str) -> str:
    return COVERAGE_REASON_CN.get(reason, reason or "未说明")


def render_coverage_markdown(coverage: dict | None) -> str:
    if not coverage:
        return ""
    summary = coverage.get("summary") or {}
    items = coverage.get("items") or []
    lines = [
        "## 覆盖账本",
        "",
        f"- 应测/发现 {summary.get('total', 0)} 个 endpoint · 已测 {summary.get('tested', 0)} · "
        f"跳过 {summary.get('skipped', 0)} · 缺失 {summary.get('missing', 0)}",
    ]
    skipped = [item for item in items if item.get("status") == "skipped"]
    missing = [item for item in items if item.get("status") == "missing"]
    if skipped:
        lines += ["", "### 未探测（跳过）", ""]
        lines += [f"- `{item.get('path', '')}` — {coverage_reason_text(item.get('reason', ''))}" for item in skipped]
    if missing:
        lines += ["", "### 缺失（未完成检查）", ""]
        lines += [f"- `{item.get('path', '')}` — {coverage_reason_text(item.get('reason', ''))}" for item in missing]
    lines.append("")
    return "\n".join(lines)


def render_report(url: str, findings: list[Finding], evidences: list[Evidence], coverage: dict | None = None) -> str:
    confirmed = [f for f in findings if f.verdict == "confirmed"]
    inconclusive = [f for f in findings if f.verdict == "inconclusive"]
    not_vuln = [f for f in findings if f.verdict == "not_vuln"]

    cov_summary = (coverage or {}).get("summary") or {}
    cov_total = int(cov_summary.get("total", 0) or 0)
    cov_tested = int(cov_summary.get("tested", 0) or 0)
    cov_skipped = int(cov_summary.get("skipped", 0) or 0)
    cov_missing = int(cov_summary.get("missing", 0) or 0)
    all_skipped = bool(coverage) and not findings and cov_tested == 0 and cov_missing == 0

    if not findings and cov_missing:
        summary = "本次未能完成有效检查：目标不可达或没有发现可用接口。请查看下方覆盖账本。"
    elif all_skipped:
        summary = (
            f"本次没有可探测的 API endpoint：发现 {cov_total} 个 endpoint，"
            f"全部因范围/方法/预算跳过；不能据此判断目标安全。"
        )
    elif confirmed:
        top_sev = max(confirmed, key=lambda f: SEV_RANK.get(f.severity, 0)).severity
        summary = f"本次共检查 {len(findings)} 项，**发现 {len(confirmed)} 个确认存在的问题**（最高风险：{SEV_CN[top_sev]}）。"
    else:
        summary = f"本次共检查 {len(findings)} 项，**未发现确认存在的问题**。"
    if inconclusive:
        summary += f"另有 **{len(inconclusive)} 项无法自动确认**（例如被防火墙拦下、异常错误页或页面异常），需要人工看一眼。"
    if (cov_skipped or cov_missing) and not all_skipped:
        summary += f" 另有 **{cov_skipped} 个 endpoint 未探测、{cov_missing} 个缺失**，见覆盖账本；这些项没有写成“正常”。"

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

    if not findings:
        lines += ["本次没有生成可判定的结论。原因见覆盖账本；这不等同于“安全”。", ""]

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

    coverage_md = render_coverage_markdown(coverage)
    if coverage_md:
        lines += [coverage_md]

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


def render_html_report(url: str, findings: list[Finding], evidences: list[Evidence], coverage: dict | None = None) -> str:
    """生成单文件离线 HTML 报告：可直接拖拽发给同事，双击浏览器打开，支持打印 PDF 与一键复制摘要。"""
    esc = html.escape
    confirmed = [f for f in findings if f.verdict == "confirmed"]
    inconclusive = [f for f in findings if f.verdict == "inconclusive"]
    not_vuln = [f for f in findings if f.verdict == "not_vuln"]
    ts = now_iso()

    cov_summary = (coverage or {}).get("summary") or {}
    cov_total = int(cov_summary.get("total", 0) or 0)
    cov_tested = int(cov_summary.get("tested", 0) or 0)
    cov_skipped = int(cov_summary.get("skipped", 0) or 0)
    cov_missing = int(cov_summary.get("missing", 0) or 0)
    all_skipped = bool(coverage) and not findings and cov_tested == 0 and cov_missing == 0

    if not findings and cov_missing:
        summary_text = "本次未能完成有效检查：目标不可达或没有发现可用接口。请查看下方覆盖账本。"
    elif all_skipped:
        summary_text = (
            f"本次没有可探测的 API endpoint：发现 {cov_total} 个 endpoint，"
            f"全部因范围/方法/预算跳过；不能据此判断目标安全。"
        )
    elif confirmed:
        top_sev = max(confirmed, key=lambda f: SEV_RANK.get(f.severity, 0)).severity
        summary_text = f"本次共检查 {len(findings)} 项，发现 {len(confirmed)} 个确认存在的问题（最高风险：{SEV_CN[top_sev]}）。"
    else:
        summary_text = f"本次共检查 {len(findings)} 项，未发现确认存在的问题。"
    if inconclusive:
        summary_text += f"另有 {len(inconclusive)} 项无法自动确认（如被拦截或异常错误页），需要人工复核。"
    if (cov_skipped or cov_missing) and not all_skipped:
        summary_text += f" 另有 {cov_skipped} 个 endpoint 未探测、{cov_missing} 个缺失，见覆盖账本；这些项没有写成“正常”。"

    sev_color = {"critical": "#dc2626", "high": "#ea580c", "medium": "#d97706", "low": "#2563eb"}

    no_findings_html = (
        '<div class="card warn"><h3>本次没有生成可判定的结论</h3>'
        '<p>原因见覆盖账本；这不等于目标安全。</p></div>'
        if not findings else ""
    )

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

    cov_html = ""
    if coverage:
        cov = coverage.get("summary") or {}
        cov_items = coverage.get("items") or []
        skip_items = "".join(
            f"<li><code>{esc(str(item.get('path', '')))}</code>：{esc(coverage_reason_text(str(item.get('reason', ''))))}</li>"
            for item in cov_items
            if item.get("status") in ("skipped", "missing")
        )
        skip_block = f"<ul>{skip_items}</ul>" if skip_items else ""
        cov_html = (
            '<div class="card ev"><h3>覆盖账本</h3>'
            f"<p>发现 {int(cov.get('total', 0) or 0)} 个 endpoint · 已测 {int(cov.get('tested', 0) or 0)} · "
            f"跳过 {int(cov.get('skipped', 0) or 0)} · 缺失 {int(cov.get('missing', 0) or 0)}</p>"
            f"{skip_block}</div>"
        )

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
  {no_findings_html}
  {inc_html}
  {ok_html}
  {cov_html}
  <h2>核验过程与证据（白话说明）</h2>
  {ev_cards}
</div>
</body>
</html>
"""


API_PATH_HINTS = ("/api/", "/rest/", "/graphql", "/v1/", "/v2/", "/v3/", "/services/")
SIDE_EFFECT_HINTS = ("logout", "signout", "delete", "remove", "destroy", "unsubscribe", "reset")
SENSITIVE_KEY_HINTS = (
    "phone", "mobile", "email", "idcard", "id_card", "userid", "user_id", "ownerid", "owner_id",
    "tenantid", "tenant_id", "balance", "orderid", "order_id", "address", "password", "token", "secret",
)
PUBLIC_PATH_HINTS = ("config", "banner", "category", "dict", "public", "advert", "health", "meta")
PUBLIC_FIELDS = {"id", "name", "url", "icon", "sort", "title", "description", "type", "status", "version", "locale"}
ANONYMOUS_ADVICE = "在服务端为该接口强制加上登录态校验与角色权限校验，未登录请求统一返回 401/403，不要仅靠前端隐藏入口。"


def is_api_candidate(path: str) -> bool:
    lower = path.lower().split("?", 1)[0]
    return any(hint in lower for hint in API_PATH_HINTS) or lower in ("/api", "/rest", "/graphql")


def _json_keys(value: object, out: set[str], depth: int = 0) -> None:
    if depth > 4 or len(out) >= 200:
        return
    if isinstance(value, dict):
        for key, child in value.items():
            out.add(str(key))
            _json_keys(child, out, depth + 1)
    elif isinstance(value, list):
        for child in value[:5]:
            _json_keys(child, out, depth + 1)


def classify_anonymous(
    resp: HttpResp | None,
    baseline: dict | None,
    target: str,
    endpoint_path: str,
) -> tuple[str, str, str, str]:
    """匿名访问判定：先复用通用策略，再用字段画像区分业务数据 / 公开数据 / 语义不明。"""
    verdict, base_reason, base_summary = STRATEGIES["anonymous_json_api"](resp, baseline, target, {}, [])

    if verdict != "confirmed":
        if resp is None:
            code = "unreachable"
        elif resp.status in (401, 403):
            code = "auth_denied"
        elif any(key in resp.final_url.lower() for key in ("login", "signin", "sso")):
            code = "auth_denied"
        elif is_waf_or_block(resp):
            code = "waf_or_error"
        elif resp.status in (404, 410) or is_same_template(resp, baseline, target):
            code = "not_deployed"
        elif is_html_body(resp):
            code = "page_not_api"
        else:
            code = "ambiguous_json"
        return verdict, base_reason, base_summary, code

    try:
        data = json.loads(resp.body.decode("utf-8", errors="replace").strip())
    except Exception:
        return "inconclusive", base_reason, base_summary, "ambiguous_json"

    keys: set[str] = set()
    _json_keys(data, keys)
    lowered = {key.lower() for key in keys}
    sensitive = sorted(
        key for key in lowered if any(hint in key for hint in SENSITIVE_KEY_HINTS)
    )
    if sensitive:
        preview = ", ".join(sensitive[:6])
        return (
            "confirmed",
            f"未携带任何身份凭据即可读取包含 {preview} 等字段的非空 JSON 业务数据。",
            f"不带 Cookie/Token 访问 {target} 返回 200 和非空 JSON（{len(resp.body)} 字节），字段包含 {preview}。",
            "business_data",
        )

    public_path = any(hint in endpoint_path.lower() for hint in PUBLIC_PATH_HINTS)
    if public_path and keys and keys <= PUBLIC_FIELDS:
        return (
            "not_vuln",
            f"匿名返回的是公开配置/展示数据（字段仅 {', '.join(sorted(keys)[:6])}），不计入未授权访问。",
            f"不带凭据访问 {target} 返回非空 JSON，但字段与路径形态符合公开配置/展示数据。",
            "public_data",
        )

    return (
        "inconclusive",
        "接口返回非空 JSON，但字段不足以判断是公开数据还是业务数据（未命中手机号/用户/订单等特征），建议人工确认。",
        f"不带凭据访问 {target} 返回 200 和非空 JSON（{len(resp.body)} 字节），字段画像不明确。",
        "ambiguous_json",
    )


def probe_anonymous_endpoint(
    endpoint: dict,
    *,
    host: str,
    run_dir: Path,
    baseline: dict | None,
    emit: Callable[[str, dict], dict],
    index: int,
) -> tuple[Finding, dict]:
    """一次匿名未授权 probe：control + attack 两次请求，truth 由响应字段画像判定。"""
    target = str(endpoint["url"])
    path = str(endpoint["path"])
    probe_id = f"probe-{index:03d}"
    emit("task.started", {"task_id": f"probe:{endpoint['id']}", "title": f"匿名访问 {path}", "endpoint": endpoint})
    emit("probe.started", {
        "probe_id": probe_id,
        "standard": "authz.anonymous.access",
        "endpoint": endpoint,
    })

    control = fetch(target, method="GET", retries=0)
    attack = fetch(target, method="GET", retries=0)
    vc, rc, sc, code_c = classify_anonymous(control, baseline, target, path)
    va, ra, sa, code_a = classify_anonymous(attack, baseline, target, path)

    if control is None or attack is None:
        verdict, reason, summary, code = (
            "inconclusive",
            "两次匿名请求中有一次失败或超时，无法确认鉴权状态。",
            "匿名探测未能拿到稳定响应。",
            "unreachable",
        )
    elif control.status != attack.status:
        verdict, reason, summary, code = (
            "inconclusive",
            f"两次匿名请求状态码不一致（{control.status} / {attack.status}），响应不稳定。",
            "匿名探测的对照与重复结果不一致，按不确定处理。",
            "unstable",
        )
    elif vc != va:
        verdict, reason, summary, code = (
            "inconclusive",
            f"两次匿名请求的判定不一致（{vc} / {va}），响应不稳定。",
            "匿名探测的对照与重复结果不一致，按不确定处理。",
            "unstable",
        )
    else:
        verdict, reason, summary, code = vc, rc, sc, code_c

    eid_control = f"ev-anon-{index:03d}-c"
    eid_attack = f"ev-anon-{index:03d}-a"
    ev_control = make_evidence(
        eid_control, target, host, control,
        label=f"匿名对照 · {path}",
        summary=f"control（第一次匿名访问）：{sc}",
    )
    ev_attack = make_evidence(
        eid_attack, target, host, attack,
        label=f"匿名重复 · {path}",
        summary=f"attack（第二次匿名访问）：{sa}",
    )
    save_evidence(ev_control, run_dir, expected_host=host)
    save_evidence(ev_attack, run_dir, expected_host=host)

    for step, ev in (("control", ev_control), ("attack", ev_attack)):
        emit("probe.evidence", {
            "probe_id": probe_id,
            "step": step,
            "evidence": {
                "id": ev.id,
                "label": ev.label,
                "status": ev.status,
                "bytes": ev.bytes,
                "url": ev.url,
                "summary": ev.summary,
            },
        })

    emit("probe.verdict", {
        "probe_id": probe_id,
        "standard": "authz.anonymous.access",
        "endpoint": {"id": endpoint.get("id"), "path": path, "method": endpoint.get("method"), "params": endpoint.get("params") or []},
        "verdict": verdict,
        "reason": reason,
        "evidence_ids": [eid_control, eid_attack],
    })

    short_path = path if len(path) <= 72 else f"{path[:69]}..."
    if verdict == "confirmed":
        title = f"接口 {short_path} 允许匿名读取业务数据"
    else:
        title = f"接口 {short_path} 匿名访问检查"
    finding = Finding(
        id=f"F-anon-{index:03d}",
        rule=f"authz.anonymous.access@{path}",
        tier="P",
        title=title,
        severity="critical",
        verdict=verdict,
        evidence_id=eid_attack,
        reason=f"{reason}（对照 {eid_control} / 重复 {eid_attack}）",
        advice=ANONYMOUS_ADVICE if verdict == "confirmed" else "",
    )
    emit("finding.created", {"finding": asdict(finding)})
    emit("task.done", {
        "task_id": f"probe:{endpoint['id']}",
        "endpoint": endpoint.get("id"),
        "verdict": verdict,
        "evidence_ids": [eid_control, eid_attack],
    })
    coverage_item = {
        "endpoint_id": endpoint.get("id"),
        "path": path,
        "method": endpoint.get("method"),
        "source": endpoint.get("source"),
        "params": endpoint.get("params") or [],
        "status": "tested",
        "reason": code,
        "verdict": verdict,
        "probe_id": probe_id,
        "evidence_ids": [eid_control, eid_attack],
    }
    return finding, coverage_item


def run_vertical_scan(
    url: str | None,
    *,
    runs_root: Path = Path("runs"),
    run_id: str | None = None,
    on_event: Callable[[dict], None] | None = None,
    delay_ms: int = 0,
) -> dict:
    """PRD 纵向 Demo：建面 -> 基线 -> 匿名 control/attack/truth -> coverage -> 报告。"""
    if not url:
        raise ValueError("纵向模式必须提供 --url")
    raw_url = url.rstrip("/")
    if run_id is not None:
        run_dir = runs_root / validate_run_id(run_id)
        if run_dir.exists():
            raise FileExistsError(f"run 目录已存在：{run_dir}")
    else:
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        run_dir = runs_root / stamp
        if run_dir.exists():
            run_dir = runs_root / f"{stamp}-{secrets.token_hex(2)}"
    run_dir.mkdir(parents=True, exist_ok=True)
    state = {"run_id": run_dir.name, "target": raw_url, "mode": "vertical", "steps": []}
    save_state(run_dir, state)

    parsed = urlparse(raw_url)
    origin = f"{parsed.scheme}://{parsed.netloc}"
    host = parsed.netloc
    emit = make_event_emitter(run_dir.name, run_dir, on_event)

    emit("run.started", {
        "run_id": run_dir.name,
        "target": raw_url,
        "mode": "vertical",
        "rules_count": 0,
        "rules": [],
        "resumed": False,
    })
    emit("plan.created", {
        "plan_id": "plan-vertical-v1",
        "target": raw_url,
        "steps": [
            {"id": "surface", "title": "建面", "detail": "抓首页、同源链接、表单、脚本、robots 与 sitemap，提取接口"},
            {"id": "baseline", "title": "对照基准", "detail": "随机访问不存在的路径，识别软 404 与错误模板"},
            {"id": "probe", "title": "匿名访问验证", "detail": "对发现的接口做 control / attack / truth，确认是否能匿名读取业务数据"},
            {"id": "judge", "title": "判定与证据", "detail": "三态判定；每条结论绑定可复现证据"},
            {"id": "report", "title": "覆盖账本与报告", "detail": "写清 tested / skipped / missing，不把没测写成正常"},
        ],
        "note": "全程只发 GET/HEAD，不写目标数据。",
    })

    findings: list[Finding] = []
    coverage_items: list[dict] = []

    emit("task.started", {"task_id": "surface", "title": "建面"})
    emit("surface.started", {"target": raw_url})
    endpoints, surface_meta = build_surface(raw_url, fetch)
    for endpoint in endpoints:
        emit("surface.node", {"endpoint": endpoint})
    emit("surface.done", {
        "total": len(endpoints),
        "by_source": surface_meta.get("by_source") or {},
        "homepage_status": surface_meta.get("homepage_status"),
        "scripts_fetched": surface_meta.get("scripts_fetched", 0),
        "sitemap_locs": surface_meta.get("sitemap_locs", 0),
        "robots_paths": surface_meta.get("robots_paths", 0),
    })
    state["steps"].append({"id": "surface", "status": "done", "data": {"total": len(endpoints), **surface_meta}})
    save_state(run_dir, state)

    if surface_meta.get("error"):
        emit("task.blocked", {"task_id": "surface", "reason": "homepage_unreachable"})
        coverage_items.append({
            "endpoint_id": "ep-000",
            "path": raw_url,
            "method": "GET",
            "source": "html",
            "params": [],
            "status": "missing",
            "reason": "homepage_unreachable",
        })
    else:
        emit("task.done", {"task_id": "surface", "total": len(endpoints)})

        emit("stage.started", {"stage": "baseline", "label": "采集不存在页面对照基准"})
        baseline, _ = take_baseline(origin, host, run_dir)
        state["steps"].append({"id": "baseline", "status": "done", "data": baseline})
        save_state(run_dir, state)
        emit("stage.done", {
            "stage": "baseline",
            "baseline": baseline and {
                "id": baseline.get("id"),
                "status": baseline.get("status"),
                "bytes": baseline.get("bytes"),
                "templates": len(baseline.get("templates") or []),
            },
        })

        try:
            probe_budget = int(os.environ.get("PREFLIGHT_PROBE_BUDGET", "40") or 40)
        except ValueError:
            probe_budget = 40
        probe_budget = max(1, min(probe_budget, 200))

        def eligible(endpoint: dict) -> bool:
            method = str(endpoint.get("method") or "GET").upper()
            return (
                method in ("GET", "HEAD")
                and not endpoint.get("dynamic")
                and not any(hint in str(endpoint.get("path") or "").lower() for hint in SIDE_EFFECT_HINTS)
            )

        page_fallback = not any(is_api_candidate(str(endpoint["path"])) for endpoint in endpoints if eligible(endpoint))

        probe_index = 0
        for endpoint in endpoints:
            path = str(endpoint["path"])
            method = str(endpoint.get("method") or "GET").upper()
            reason = ""
            if method not in ("GET", "HEAD"):
                reason = "method_not_get"
            elif endpoint.get("dynamic"):
                reason = "dynamic_path"
            elif not is_api_candidate(path) and not page_fallback:
                reason = "not_api_endpoint"
            elif any(hint in path.lower() for hint in SIDE_EFFECT_HINTS):
                reason = "side_effect_path"
            elif probe_index >= probe_budget:
                reason = "probe_budget"

            if reason:
                coverage_items.append({
                    "endpoint_id": endpoint.get("id"),
                    "path": path,
                    "method": method,
                    "source": endpoint.get("source"),
                    "params": endpoint.get("params") or [],
                    "status": "skipped",
                    "reason": reason,
                })
                continue

            probe_index += 1
            if delay_ms > 0:
                time.sleep(delay_ms / 1000)
            finding, item = probe_anonymous_endpoint(
                endpoint,
                host=host,
                run_dir=run_dir,
                baseline=baseline,
                emit=emit,
                index=probe_index,
            )
            findings.append(finding)
            coverage_items.append(item)
            state["steps"].append({"id": f"probe:{endpoint['id']}", "status": "done", "finding": asdict(finding)})
            save_state(run_dir, state)

    tested = sum(1 for item in coverage_items if item["status"] == "tested")
    skipped = sum(1 for item in coverage_items if item["status"] == "skipped")
    missing = sum(1 for item in coverage_items if item["status"] == "missing")
    reason_counts = Counter(item.get("reason", "") for item in coverage_items)
    coverage = {
        "target": raw_url,
        "generated_at": now_iso(),
        "summary": {
            "total": 0 if surface_meta.get("error") else len(coverage_items),
            "tested": tested,
            "skipped": skipped,
            "missing": missing,
        },
        "by_reason": dict(reason_counts),
        "items": coverage_items,
    }
    (run_dir / "coverage.json").write_text(json.dumps(coverage, ensure_ascii=False, indent=2), encoding="utf-8")
    emit("coverage.updated", {
        "summary": coverage["summary"],
        "by_reason": coverage["by_reason"],
        "items": coverage_items,
    })

    evidences = load_evidences_from_dir(run_dir)
    ordered_ev = sorted(evidences, key=lambda e: (0 if e.kind == "probe" else 1, e.id))
    report = render_report(raw_url, findings, ordered_ev, coverage)
    report_path = run_dir / "report.md"
    report_path.write_text(report, encoding="utf-8")
    html_report = render_html_report(raw_url, findings, ordered_ev, coverage)
    html_path = run_dir / "report.html"
    html_path.write_text(html_report, encoding="utf-8")
    emit("report.ready", {"report": str(report_path), "html": str(html_path)})

    counts = Counter(f.verdict for f in findings)
    emit("done", {
        "run_id": run_dir.name,
        "target": raw_url,
        "mode": "vertical",
        "report": str(report_path),
        "html": str(html_path),
        "rules_count": 0,
        "skipped_steps": [],
        "coverage": coverage["summary"],
        "counts": {
            "confirmed": counts.get("confirmed", 0),
            "inconclusive": counts.get("inconclusive", 0),
            "not_vuln": counts.get("not_vuln", 0),
        },
    })

    return {
        "run_id": run_dir.name,
        "target": raw_url,
        "mode": "vertical",
        "run_dir": str(run_dir),
        "report_path": str(report_path),
        "html_report_path": str(html_path),
        "state_path": str(run_dir / "state.json"),
        "skipped_steps": [],
        "rules_count": 0,
        "findings": findings,
        "evidences": ordered_ev,
        "coverage": coverage,
    }


def run_scan(
    url: str | None = None,
    *,
    rules_dir: Path = DEFAULT_RULES_DIR,
    rule_ids: list[str] | None = None,
    auth_path: str | None = None,
    no_baseline: bool = False,
    runs_root: Path = Path("runs"),
    resume_dir: Path | None = None,
    run_id: str | None = None,
    on_event: Callable[[dict], None] | None = None,
    delay_ms: int = 0,
    mode: str = "rules",
) -> dict:
    """核心扫描入口（与 CLI 解耦；支持多路径、state.json 断点续跑与 JSONL 事件）。"""
    if mode == "vertical":
        if resume_dir is not None:
            raise ValueError("纵向模式暂不支持断点续跑")
        return run_vertical_scan(url, runs_root=runs_root, run_id=run_id, on_event=on_event, delay_ms=delay_ms)

    state: dict | None = None
    if resume_dir is not None:
        state = load_state(resume_dir)
        if not state:
            raise FileNotFoundError(f"无法续跑：未找到 {resume_dir / 'state.json'}")
        run_dir = resume_dir
        raw_url = str(state["target"]).rstrip("/")
        state.setdefault("run_id", run_dir.name)
    else:
        if not url:
            raise ValueError("必须提供 --url 或 --resume")
        raw_url = url.rstrip("/")
        if run_id is not None:
            run_dir = runs_root / validate_run_id(run_id)
            if run_dir.exists():
                raise FileExistsError(f"run 目录已存在：{run_dir}")
        else:
            stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
            run_dir = runs_root / stamp
            if run_dir.exists():
                run_dir = runs_root / f"{stamp}-{secrets.token_hex(2)}"
        run_dir.mkdir(parents=True, exist_ok=True)
        state = {"run_id": run_dir.name, "target": raw_url, "steps": []}
        save_state(run_dir, state)

    parsed = urlparse(raw_url)
    origin = f"{parsed.scheme}://{parsed.netloc}"
    host = parsed.netloc
    rules = load_rules(rules_dir, rule_ids=rule_ids)
    emit = make_event_emitter(state["run_id"], run_dir, on_event)
    emit("run.started", {
        "run_id": state["run_id"],
        "target": raw_url,
        "rules_count": len(rules),
        "rules": [r.id for r in rules],
        "resumed": resume_dir is not None,
    })

    done_steps: dict[str, dict] = {s["id"]: s for s in state.get("steps", []) if s.get("status") == "done"}
    skipped_steps: list[str] = []

    baseline: dict | None = None
    if not no_baseline:
        if "baseline" in done_steps:
            baseline = done_steps["baseline"].get("data")
            skipped_steps.append("baseline")
            emit("stage.done", {"stage": "baseline", "skipped": True, "baseline": baseline})
        else:
            emit("stage.started", {"stage": "baseline", "label": "采集不存在页面对照基准"})
            baseline, _ = take_baseline(origin, host, run_dir)
            state["steps"] = [s for s in state["steps"] if s["id"] != "baseline"]
            state["steps"].append({"id": "baseline", "status": "done", "data": baseline})
            save_state(run_dir, state)
            emit("stage.done", {
                "stage": "baseline",
                "baseline": baseline and {
                    "id": baseline.get("id"),
                    "status": baseline.get("status"),
                    "bytes": baseline.get("bytes"),
                    "templates": len(baseline.get("templates") or []),
                },
            })

    findings: list[Finding] = []
    verdict_priority = {"confirmed": 3, "inconclusive": 2, "not_vuln": 1}

    for idx, rule in enumerate(rules, 1):
        if rule.id in done_steps and "finding" in done_steps[rule.id]:
            findings.append(Finding(**done_steps[rule.id]["finding"]))
            skipped_steps.append(rule.id)
            emit("stage.done", {"stage": "rule", "rule": rule.id, "index": idx, "total": len(rules), "skipped": True})
            continue

        emit("stage.started", {
            "stage": "rule",
            "rule": rule.id,
            "name": rule.name,
            "index": idx,
            "total": len(rules),
        })
        if delay_ms > 0:
            time.sleep(delay_ms / 1000)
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
        emit("finding", {"finding": asdict(finding)})
        emit("stage.done", {"stage": "rule", "rule": rule.id, "index": idx, "total": len(rules), "verdict": verdict})

    evidences = load_evidences_from_dir(run_dir)
    ordered_ev = sorted(evidences, key=lambda e: (0 if e.kind == "probe" else 1, e.id))
    report = render_report(raw_url, findings, ordered_ev)
    report_path = run_dir / "report.md"
    report_path.write_text(report, encoding="utf-8")

    html_report = render_html_report(raw_url, findings, ordered_ev)
    html_path = run_dir / "report.html"
    html_path.write_text(html_report, encoding="utf-8")

    counts = Counter(f.verdict for f in findings)
    emit("done", {
        "run_id": run_dir.name,
        "target": raw_url,
        "report": str(report_path),
        "html": str(html_path),
        "rules_count": len(rules),
        "skipped_steps": skipped_steps,
        "counts": {
            "confirmed": counts.get("confirmed", 0),
            "inconclusive": counts.get("inconclusive", 0),
            "not_vuln": counts.get("not_vuln", 0),
        },
    })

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
    parser.add_argument("--run-id", default=None, help="指定 run 目录名（API 使用；默认按时间生成）")
    parser.add_argument("--runs-root", default="runs", help="run 产物根目录，默认 runs/")
    parser.add_argument(
        "--delay-ms",
        type=int,
        default=int(os.environ.get("PREFLIGHT_RULE_DELAY_MS", "0") or 0),
        help="每条规则/每个 probe 开始前暂停的毫秒数（演示用，0-5000）",
    )
    parser.add_argument(
        "--mode",
        choices=("rules", "vertical"),
        default="rules",
        help="rules=固定规则回归集（默认）；vertical=建面 + 匿名访问纵向 Demo",
    )
    args = parser.parse_args(argv)

    if not args.url and not args.resume:
        parser.error("必须提供 --url 或 --resume")
    if not 0 <= args.delay_ms <= 5000:
        parser.error("--delay-ms 必须在 0-5000 之间")

    rule_ids = [x.strip() for x in args.rules.split(",") if x.strip()] if args.rules else None
    on_event = None
    if args.jsonl:
        def on_event(event: dict) -> None:
            print(json.dumps(event, ensure_ascii=False), flush=True)

    try:
        result = run_scan(
            args.url,
            rules_dir=Path(args.rules_dir),
            rule_ids=rule_ids,
            auth_path=args.auth_path,
            no_baseline=args.no_baseline,
            resume_dir=Path(args.resume) if args.resume else None,
            run_id=args.run_id,
            runs_root=Path(args.runs_root),
            on_event=on_event,
            delay_ms=args.delay_ms,
            mode=args.mode,
        )
    except (ValueError, FileNotFoundError, FileExistsError) as exc:
        print(f"[preflight] error: {exc}", file=sys.stderr, flush=True)
        return 2
    except Exception as exc:
        print(f"[preflight] runtime error: {exc}", file=sys.stderr, flush=True)
        return 3

    if args.jsonl:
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
