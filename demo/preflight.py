#!/usr/bin/env python3
"""preflight demo: 规则注册表 + 5 条规则 + 完整证据字段（A1-C4 校准版）+ 白话报告。

用法:
    python demo/preflight.py --url https://example.com
    python demo/preflight.py --url https://example.com --auth-path /api/admin
"""
from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import asdict, dataclass, field
from datetime import datetime
import hashlib
import json
from pathlib import Path
import random
import re
import secrets
from typing import Callable
from urllib.parse import urlparse

import httpx

# ─── 1. 常量 ─────────────────────────────────────────
UA_POOL = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
]
TIMEOUT = 15
RETRIES = 2
RANDOM_PATHS = 3
BODY_PREVIEW_LEN = 2000
LARGE_ERROR_BYTES = 4096
SEV_RANK = {"critical": 4, "high": 3, "medium": 2, "low": 1}
SEV_CN = {"critical": "严重", "high": "高危", "medium": "中危", "low": "低危"}
WAF_KEYWORDS = (
    b"Access Denied",
    b"Request blocked",
    b"Attention Required",
    b"temporarily blocked",
    b"Shield UI",
    "拦截".encode("utf-8"),
)
BLOCK_STATUSES = {403, 424, 429, 503}
ENV_SECRET_RE = re.compile(rb"(KEY|TOKEN|SECRET|PASSWORD)", re.IGNORECASE)
AUTH_DENY_HINTS = ("login", "signin", "unauthorized", "unauthenticated", "forbidden", "请登录", "未登录", "未授权", "无权限")
ERROR_LEAK_RE = re.compile(
    rb"(SQL syntax|mysql_fetch|ORA-\d{4,5}|PG::|SQLite3::|Traceback \(most recent call last\)|NullPointerException|Fatal error:|Exception in thread|Stack trace:)",
    re.IGNORECASE,
)


# ─── 2. 数据结构与规则注册表 ─────────────────────────
@dataclass
class HttpResp:
    status: int
    headers: dict[str, str]
    body: bytes
    final_url: str
    redirect_chain: list[str]
    ua: str


@dataclass
class Evidence:
    id: str
    kind: str  # "probe" | "baseline"
    label: str
    summary: str
    method: str
    url: str                        # 原始请求 URL（保证同 run 内 host 一致）
    host: str                       # C4：目标主机，用于断言基线一致
    final_url: str                  # A2：跟完重定向后的真实 URL
    redirect_chain: list[str]       # A2：完整重定向路径
    content_type: str               # C3：区分 HTML fallback / JSON
    status: int
    bytes: int
    req_headers: dict[str, str]
    resp_headers: dict[str, str]
    body_sha256: str
    body_full_sha256: str           # 完整响应体 sha256（截断 preview 前）
    norm_sha256: str                # 归一化后的模板指纹（去路径回显/时间戳/随机 token）
    body_preview: str               # C2：前 2000 字符
    ts: str
    samples: list[dict] = field(default_factory=list)  # C1：基线 3 次采样记录


@dataclass
class Finding:
    id: str
    rule: str
    tier: str
    title: str
    severity: str
    verdict: str  # confirmed | not_vuln | inconclusive
    evidence_id: str
    reason: str
    advice: str = ""


@dataclass
class RuleSpec:
    id: str
    tier: str  # R | P
    title: str
    severity: str
    label: str
    advice: str
    fn: Callable[[Context, RuleSpec], Finding]


REGISTRY: list[RuleSpec] = []


def register_rule(*, id: str, tier: str, title: str, severity: str, label: str, advice: str = ""):
    def decorator(fn: Callable[[Context, RuleSpec], Finding]):
        REGISTRY.append(RuleSpec(id=id, tier=tier, title=title, severity=severity, label=label, advice=advice, fn=fn))
        return fn
    return decorator


@dataclass
class Context:
    url: str
    origin: str
    host: str
    run_dir: Path
    auth_path: str = "/api/admin"
    no_baseline: bool = False
    baseline: dict | None = None
    evidences: list[Evidence] = field(default_factory=list)
    _ev_seq: int = 0
    _find_seq: int = 0

    def next_ev_id(self, prefix: str = "ev") -> str:
        self._ev_seq += 1
        return f"{prefix}-{self._ev_seq:03d}"

    def make_finding(self, spec: RuleSpec, verdict: str, ev_id: str, reason: str) -> Finding:
        self._find_seq += 1
        return Finding(
            id=f"F-{self._find_seq:03d}",
            rule=spec.id,
            tier=spec.tier,
            title=spec.title,
            severity=spec.severity,
            verdict=verdict,
            evidence_id=ev_id,
            reason=reason,
            advice=spec.advice if verdict == "confirmed" else "",
        )


# ─── 3. HTTP 与辅助判定 ──────────────────────────────
def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def sha256_hex(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def media_type(ct: str) -> str:
    return ct.split(";", 1)[0].strip().lower()


def normalize_body(body: bytes, url: str) -> bytes:
    """去掉与请求路径、时间戳、随机 ID/token 相关的动态噪声，再算模板指纹。"""
    s = body.decode("utf-8", errors="replace")
    path = urlparse(url).path
    if path and path != "/":
        s = s.replace(path, "<PATH>")
        for seg in path.strip("/").split("/"):
            if len(seg) >= 6:
                s = s.replace(seg, "<SEG>")
    s = re.sub(r"\b\d{10,13}\b", "<TS>", s)
    s = re.sub(r"[0-9a-fA-F]{16,}", "<HEX>", s)
    s = re.sub(r"\b[A-Za-z0-9_-]{24,}\b", "<TOKEN>", s)
    return s.encode("utf-8")


def normalize_sha(body: bytes, url: str) -> str:
    return sha256_hex(normalize_body(body, url))


def has_error_leak_hint(resp: HttpResp) -> bool:
    """防止长度容差或归一化把真正的 SQL 报错/堆栈页当普通 404 放行。"""
    return bool(ERROR_LEAK_RE.search(resp.body[:16384]))


def fetch(url: str, method: str = "GET", retries: int = RETRIES) -> HttpResp | None:
    """带 UA 池、重试与重定向跟随的匿名 HTTP 请求；失败返回 None。"""
    for attempt in range(retries + 1):
        ua = random.choice(UA_POOL)
        try:
            r = httpx.request(
                method,
                url,
                headers={"User-Agent": ua},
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


def is_waf_or_block(resp: HttpResp) -> bool:
    if resp.status in BLOCK_STATUSES or resp.status >= 500:
        return True
    sample = resp.body[:4096]
    return any(k in sample for k in WAF_KEYWORDS)


def is_html_body(resp: HttpResp) -> bool:
    ct = resp.headers.get("content-type", "").lower()
    if "text/html" in ct:
        return True
    head = resp.body[:300].lstrip().lower()
    return head.startswith((b"<!doctype html", b"<html", b"<head", b"<body")) or b"<html" in head


def is_large_unexpected_error(resp: HttpResp, baseline: dict | None, url: str = "") -> bool:
    """A3：命中 SQL/堆栈报错特征，或非 200 + >4KB 且与归一化基线模板不同 → 判 inconclusive。"""
    if has_error_leak_hint(resp):
        return True
    return resp.status != 200 and len(resp.body) > LARGE_ERROR_BYTES and not is_baseline_like(resp, baseline, url)


# ─── 4. 证据落盘与基线 ───────────────────────────────
def save_evidence(ev: Evidence, run_dir: Path) -> str:
    ev_dir = run_dir / "evidence"
    ev_dir.mkdir(parents=True, exist_ok=True)
    (ev_dir / f"{ev.id}.json").write_text(json.dumps(asdict(ev), ensure_ascii=False, indent=2), encoding="utf-8")
    return ev.id


def record_probe(
    ctx: Context,
    url: str,
    resp: HttpResp | None,
    *,
    label: str,
    summary: str,
    kind: str = "probe",
    ev_id: str | None = None,
    samples: list[dict] | None = None,
) -> Evidence:
    eid = ev_id or ctx.next_ev_id()
    body = resp.body if resp else b""
    full_hash = sha256_hex(body) if resp else ""
    norm_hash = normalize_sha(body, url) if resp else ""
    req_host = urlparse(url).netloc or ctx.host
    ev = Evidence(
        id=eid,
        kind=kind,
        label=label,
        summary=summary,
        method="GET",
        url=url,
        host=req_host,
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
    save_evidence(ev, ctx.run_dir)
    ctx.evidences.append(ev)
    return ev


def take_baseline(ctx: Context) -> dict | None:
    """C1 + 归一化双深度基线：采 3 个一级随机路径 + 1 个二级随机路径，提取所有合法 404 模板。"""
    if ctx.no_baseline:
        return None
    probe_urls = [f"{ctx.origin}/{secrets.token_hex(8)}" for _ in range(RANDOM_PATHS)]
    probe_urls.append(f"{ctx.origin}/{secrets.token_hex(6)}/{secrets.token_hex(6)}")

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
        return None

    # 一级路径众数作为主基线；若二级路径模板不同则一并加入合法模板集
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
    ev = record_probe(
        ctx, chosen_url, chosen_resp,
        label="不存在页面对照基准", summary=note, kind="baseline", ev_id="base-001", samples=sample_records,
    )
    return {
        "id": ev.id,
        "status": ev.status,
        "bytes": ev.bytes,
        "sha256": chosen_hash,
        "norm_sha256": chosen_nh,
        "templates": templates,
        "sample_count": len(samples_raw),
    }


def is_same_template(resp: HttpResp, baseline: dict | None, url: str = "") -> bool:
    """归一化指纹 + 同 Content-Type 5% 长度容差匹配；命中报错堆栈特征则拒绝放行。"""
    if not baseline or has_error_leak_hint(resp):
        return False
    req_url = url or resp.final_url
    raw_h = sha256_hex(resp.body)
    norm_h = normalize_sha(resp.body, req_url)
    resp_mt = media_type(resp.headers.get("content-type", ""))

    templates = baseline.get("templates") or [baseline]
    for tpl in templates:
        if resp.status != tpl["status"]:
            continue
        tpl_mt = tpl.get("media_type", "")
        if resp_mt and tpl_mt and resp_mt != tpl_mt:
            continue
        if raw_h == tpl.get("sha256"):
            return True
        if tpl.get("norm_sha256") and norm_h == tpl["norm_sha256"]:
            return True
        if abs(len(resp.body) - tpl["bytes"]) <= max(tpl["bytes"] * 0.05, 64):
            return True
    return False


def is_baseline_like(resp: HttpResp, baseline: dict | None, url: str = "") -> bool:
    return is_same_template(resp, baseline, url)


def is_baseline_near(resp: HttpResp, baseline: dict | None) -> bool:
    if not baseline or resp.status not in (200, 403, 404) or has_error_leak_hint(resp):
        return False
    templates = baseline.get("templates") or [baseline]
    return any(
        resp.status == tpl["status"] and abs(len(resp.body) - tpl["bytes"]) / max(tpl["bytes"], 1) < 0.1
        for tpl in templates
    )


# ─── 5. 纯判定函数（供规则与负样本自检共用，解决 B3）───
def judge_git(r: HttpResp | None, baseline: dict | None, target: str) -> tuple[str, str, str]:
    """返回 (verdict, reason, plain_summary)。"""
    if r is None:
        return "inconclusive", "目标不可达或超时，无法确认是否存在泄露", f"尝试访问源码隐藏文件（{target}），但连接失败或超时，未收到响应。"
    if is_waf_or_block(r):
        return "inconclusive", f"访问被防火墙或服务端拦截（状态码 {r.status}），不能直接判为安全，建议内网复核", f"尝试访问 {target} 时被网站防火墙或限流机制拦下（状态码 {r.status}），无法判断文件是否存在。"
    if is_baseline_like(r, baseline, target):
        msg = "网站返回了伪装成 200 的“页面不存在”提示（与基准页一致），未泄露源码" if r.status == 200 else f"网站明确返回 {r.status}（与不存在页面基准一致），未泄露源码"
        return "not_vuln", msg, f"访问 {target} 返回状态码 {r.status}，内容与不存在页面基准（base-001）属于同一模板，确认没有源码泄露。"
    if is_large_unexpected_error(r, baseline, target):
        return (
            "inconclusive",
            f"返回 {r.status} 但响应体异常庞大（{len(r.body)} 字节，与基准不符），可能含错误页/路由信息，需人工复核",
            f"访问 {target} 返回状态码 {r.status}，但页面大小高达 {len(r.body)} 字节且与错误基准页不同（类型：{r.headers.get('content-type', '未知')}），按规则不直接判安全，需人工确认。",
        )
    if r.status in (404, 410):
        return "not_vuln", f"网站直接返回 {r.status}，确认文件不存在", f"访问 {target} 时网站直接返回 {r.status}（文件不存在），确认没有源码泄露。"
    if is_baseline_near(r, baseline):
        return "inconclusive", "页面大小与错误基准页接近，疑似动态错误页，建议人工打开确认", f"访问 {target} 返回 {r.status}，大小（{len(r.body)} 字节）与错误基准页非常接近，疑似动态错误页。"
    if r.status == 200 and r.body[:100].lstrip().startswith(b"ref: refs/"):
        return "confirmed", "外部可直接读取 /.git/HEAD 文件，攻击者可能借此还原整个网站源代码。", f"访问 {target} 直接成功（状态码 200），且返回内容开头就是标准的 Git 分支指向（ref: refs/...），外部可能下载到站点源码！"
    return "inconclusive", f"返回了 {r.status} 但内容不符合 Git 文件特征，建议人工打开确认", f"访问 {target} 返回了 {r.status}（大小 {len(r.body)} 字节），内容既不是标准 Git 文件也不同于错误页，无法自动拍板。"


def judge_env(r: HttpResp | None, baseline: dict | None, target: str) -> tuple[str, str, str]:
    if r is None:
        return "inconclusive", "目标不可达或超时，无法确认是否存在泄露", f"尝试访问环境配置文件（{target}），但连接失败或超时，未收到响应。"
    if is_waf_or_block(r):
        return "inconclusive", f"访问被防火墙或服务端拦截（状态码 {r.status}），建议内网复核", f"尝试访问 {target} 时被防火墙或服务端拦截（状态码 {r.status}），无法确认文件是否存在。"
    if is_baseline_like(r, baseline, target):
        return "not_vuln", f"网站返回 {r.status}（与不存在页面基准一致），确认不存在 .env 文件泄露", f"访问 {target} 时网站返回 {r.status}，与不存在页面基准（base-001）属于同一模板，确认没有配置文件泄露。"
    if is_large_unexpected_error(r, baseline, target):
        return (
            "inconclusive",
            f"返回 {r.status} 但响应体较大（{len(r.body)} 字节，与基准不符），需人工复核",
            f"访问 {target} 返回状态码 {r.status}，响应体大小 {len(r.body)} 字节且与基准不一致（类型：{r.headers.get('content-type', '未知')}），为避免漏报改判待人工确认。",
        )
    if r.status in (404, 410):
        return "not_vuln", f"网站返回 {r.status}，确认不存在 .env 文件泄露", f"访问 {target} 时网站直接返回 {r.status}（文件不存在），确认没有配置文件泄露。"
    if is_html_body(r):
        return "not_vuln", "返回内容为 HTML 网页而非配置文件，未发现泄露", f"访问 {target} 返回了状态码 {r.status}，但内容是普通 HTML 网页（常见于前端单页应用兜底页），并非 .env 配置文件。"
    if is_baseline_near(r, baseline):
        return "inconclusive", "响应大小与错误基准页接近，建议人工确认", f"访问 {target} 返回 {r.status}，大小与错误基准页接近，疑似动态错误页。"
    kv_lines = [ln for ln in r.body.splitlines() if b"=" in ln and not ln.lstrip().startswith(b"#")]
    if r.status == 200 and len(kv_lines) >= 3 and ENV_SECRET_RE.search(r.body):
        return (
            "confirmed",
            "外部可直接下载 .env 配置文件，数据库密码或第三方 API 密钥已暴露。",
            f"访问 {target} 直接成功（状态码 200），共发现 {len(kv_lines)} 行键值对配置，且包含 KEY/TOKEN/SECRET/PASSWORD 等敏感字段！",
        )
    return "inconclusive", f"返回 {r.status} 但内容不完全符合 .env 敏感配置特征，建议人工确认", f"访问 {target} 返回了状态码 {r.status}（非 HTML 文本），但未同时满足多行配置与敏感词特征，需人工核验。"


# ─── 6. 注册 5 条规则 ────────────────────────────────
@register_rule(
    id="hdr.missing.hsts",
    tier="R",
    title="未启用强制加密访问（HSTS）",
    severity="medium",
    label="首页安全响应头检查",
    advice="在网关或 Web 服务器（如 Nginx / CDN）的 HTTPS 响应头中增加 Strict-Transport-Security，例如 max-age=31536000; includeSubDomains。",
)
def check_hsts(ctx: Context, spec: RuleSpec) -> Finding:
    parsed = urlparse(ctx.url)
    target = ctx.url if parsed.path else f"{ctx.url}/"
    r = fetch(target)

    if r is None:
        ev = record_probe(ctx, target, r, label=spec.label, summary=f"尝试访问网站首页（{target}），但连接失败或超时，未收到响应。")
        return ctx.make_finding(spec, "inconclusive", ev.id, "目标不可达或超时，无法确认是否配置 HSTS")

    jump = f"（经重定向最终到达 {r.final_url}）" if r.final_url.rstrip("/") != target.rstrip("/") else ""
    if r.final_url.startswith("http://"):
        ev = record_probe(ctx, target, r, label=spec.label, summary=f"访问网站首页{jump}后，最终页面是未加密的 HTTP 协议，HSTS 规则仅适用于 HTTPS 网站。")
        return ctx.make_finding(spec, "not_vuln", ev.id, "目标为普通 HTTP 站点，HSTS 不适用")
    if is_waf_or_block(r):
        ev = record_probe(ctx, target, r, label=spec.label, summary=f"访问网站首页{jump}时被防火墙或服务端拦截（状态码 {r.status}），拿不到正常首页响应头。")
        return ctx.make_finding(spec, "inconclusive", ev.id, f"请求被防火墙或服务端拦截（状态码 {r.status}），建议人工在浏览器打开确认")

    hsts_val = r.headers.get("strict-transport-security")
    if not hsts_val:
        ev = record_probe(
            ctx, target, r, label=spec.label,
            summary=f"正常打开了网站首页{jump}（状态码 {r.status}，大小 {len(r.body)} 字节），但在服务器返回的 {len(r.headers)} 个响应头中，找不到 Strict-Transport-Security（强制 HTTPS）设置。",
        )
        return ctx.make_finding(spec, "confirmed", ev.id, "网站未告诉浏览器“以后必须全程加密访问”，用户在公共 Wi-Fi 等不安全网络下可能被降级劫持会话。")

    ev = record_probe(ctx, target, r, label=spec.label, summary=f"正常打开了网站首页{jump}（状态码 {r.status}），服务器已正确返回强制加密头（{hsts_val}）。")
    return ctx.make_finding(spec, "not_vuln", ev.id, "已正确配置强制加密访问（HSTS）")


@register_rule(
    id="exposure.git",
    tier="R",
    title="源码管理目录（.git）暴露",
    severity="high",
    label=".git 源码目录探测",
    advice="立即在 Nginx / CDN 中屏蔽 /.git 路径访问（直接返回 404），并排查代码仓库是否包含过账号密码或密钥。",
)
def check_git(ctx: Context, spec: RuleSpec) -> Finding:
    target = f"{ctx.origin}/.git/HEAD"
    r = fetch(target)
    verdict, reason, summary = judge_git(r, ctx.baseline, target)
    ev = record_probe(ctx, target, r, label=spec.label, summary=summary)
    return ctx.make_finding(spec, verdict, ev.id, reason)


@register_rule(
    id="exposure.env",
    tier="R",
    title="环境配置文件（.env）暴露",
    severity="critical",
    label=".env 配置文件探测",
    advice="立即禁止公网访问 /.env 等点文件，并立刻轮换其中暴露的所有数据库密码、API Key 与密钥。",
)
def check_env(ctx: Context, spec: RuleSpec) -> Finding:
    target = f"{ctx.origin}/.env"
    r = fetch(target)
    verdict, reason, summary = judge_env(r, ctx.baseline, target)
    ev = record_probe(ctx, target, r, label=spec.label, summary=summary)
    return ctx.make_finding(spec, verdict, ev.id, reason)


@register_rule(
    id="authz.anonymous.access",
    tier="P",
    title="敏感接口允许匿名未授权访问",
    severity="critical",
    label="敏感接口匿名访问探测",
    advice="在服务端为该接口强制加上登录态校验与角色权限校验，未登录请求统一返回 401/403，不要仅靠前端隐藏入口。",
)
def check_anonymous_access(ctx: Context, spec: RuleSpec) -> Finding:
    path = ctx.auth_path if ctx.auth_path.startswith("/") else f"/{ctx.auth_path}"
    target = f"{ctx.origin}{path}"
    r = fetch(target)

    if r is None:
        ev = record_probe(ctx, target, r, label=spec.label, summary=f"不带任何登录凭据尝试访问接口（{target}），但连接失败或超时。")
        return ctx.make_finding(spec, "inconclusive", ev.id, "目标不可达或超时，无法完成匿名访问探测")
    if r.status in (401, 403):
        ev = record_probe(ctx, target, r, label=spec.label, summary=f"不带登录凭据访问 {target} 时，网站明确返回 {r.status}（拒绝未授权访问），鉴权已生效。")
        return ctx.make_finding(spec, "not_vuln", ev.id, f"接口返回 {r.status}，已拒绝匿名访问")
    if any(k in r.final_url.lower() for k in ("login", "signin", "sso")):
        ev = record_probe(ctx, target, r, label=spec.label, summary=f"不带登录凭据访问 {target} 时，网站自动跳转到了登录页（{r.final_url}），鉴权已生效。")
        return ctx.make_finding(spec, "not_vuln", ev.id, "未登录访问被自动跳转至登录页，鉴权正常")
    if r.status >= 500 or r.status in (424, 429):
        ev = record_probe(ctx, target, r, label=spec.label, summary=f"不带登录凭据访问 {target} 时，服务端返回异常/限流状态码 {r.status}，无法确认鉴权状态。")
        return ctx.make_finding(spec, "inconclusive", ev.id, f"服务端返回 {r.status}（限流或异常），无法确认是否需要鉴权")
    if is_baseline_like(r, ctx.baseline, target):
        ev = record_probe(ctx, target, r, label=spec.label, summary=f"不带登录凭据访问 {target} 返回 {r.status}（与不存在页面基准模板一致），未暴露该路径。")
        return ctx.make_finding(spec, "not_vuln", ev.id, f"路径 {path} 不存在（与基线模板一致，返回 {r.status}）")
    if is_large_unexpected_error(r, ctx.baseline, target):
        ev = record_probe(
            ctx, target, r, label=spec.label,
            summary=f"不带登录凭据访问 {target} 返回状态码 {r.status}，但响应体高达 {len(r.body)} 字节且与错误基准不符（类型：{r.headers.get('content-type', '未知')}），可能包含自定义页面或内部信息，按安全原则不直接判无风险。",
        )
        return ctx.make_finding(spec, "inconclusive", ev.id, f"返回 {r.status} 但响应体异常庞大（{len(r.body)} 字节，与基准不符），建议人工核验")
    if r.status in (404, 410):
        ev = record_probe(ctx, target, r, label=spec.label, summary=f"不带登录凭据访问 {target} 直接返回 {r.status}（大小 {len(r.body)} 字节），未暴露该路径。")
        return ctx.make_finding(spec, "not_vuln", ev.id, f"路径 {path} 不存在（返回 {r.status}）")

    if r.status == 200:
        if is_html_body(r):
            ev = record_probe(ctx, target, r, label=spec.label, summary=f"访问 {target} 返回了 200，但内容是普通 HTML 页面（类型：{r.headers.get('content-type', 'text/html')}），未直接吐出业务数据。")
            return ctx.make_finding(spec, "not_vuln", ev.id, "返回为 HTML 页面而非业务接口数据")
        text = r.body.decode("utf-8", errors="replace").strip()
        lower = text.lower()
        if any(h in lower for h in AUTH_DENY_HINTS):
            ev = record_probe(ctx, target, r, label=spec.label, summary=f"访问 {target} 虽然状态码是 200，但返回内容明确提示需要登录或无权限，鉴权已生效。")
            return ctx.make_finding(spec, "not_vuln", ev.id, "响应体明确提示未登录或无权限")
        try:
            data = json.loads(text)
            if isinstance(data, (dict, list)) and len(data) > 0:
                ev = record_probe(ctx, target, r, label=spec.label, summary=f"不带任何 Cookie/Token 访问 {target} 直接返回了 200 和非空 JSON 业务数据（共 {len(r.body)} 字节），疑似缺少登录鉴权！")
                return ctx.make_finding(spec, "confirmed", ev.id, f"未携带任何身份凭据即可从 {path} 读取到非空 JSON 业务数据。")
        except Exception:
            pass

    ev = record_probe(ctx, target, r, label=spec.label, summary=f"不带凭据访问 {target} 返回状态码 {r.status}（大小 {len(r.body)} 字节），内容形态不明确，需要人工确认是否为公开接口。")
    return ctx.make_finding(spec, "inconclusive", ev.id, f"返回 {r.status} 但无法自动区分是公开数据还是未授权业务数据，建议人工核验")


@register_rule(
    id="meta.negative.control",
    tier="R",
    title="规则库自检（不存在路径负样本）",
    severity="low",
    label="负样本自检（防误报体检项）",
)
def check_negative_control(ctx: Context, spec: RuleSpec) -> Finding:
    """B3：真正调用各敏感路径判定器跑负样本，任一判定器误报 confirmed 则自检失败。"""
    target = f"{ctx.origin}/{secrets.token_hex(12)}"
    if ctx.no_baseline or not ctx.baseline:
        ev = record_probe(ctx, target, None, label=spec.label, summary="本次未采集不存在页面基准，跳过负样本一致性自检。")
        return ctx.make_finding(spec, "inconclusive", ev.id, "未采集基准页，无法验证防误报基线是否正常")

    r = fetch(target, retries=1)
    if r is None:
        ev = record_probe(ctx, target, r, label=spec.label, summary=f"请求随机不存在路径（{target}）失败或超时，无法完成负样本自检。")
        return ctx.make_finding(spec, "inconclusive", ev.id, "负样本请求超时或不可达")

    # 用真实判定器复测负样本，防止“假通过”
    false_positives = []
    for name, jfn in (("exposure.git", judge_git), ("exposure.env", judge_env)):
        v, _, _ = jfn(r, ctx.baseline, target)
        if v == "confirmed":
            false_positives.append(name)

    if false_positives:
        ev = record_probe(
            ctx, target, r, label=spec.label,
            summary=f"警报：在必然不存在的随机路径（{target}）上，规则 {', '.join(false_positives)} 竟然误报了 confirmed！说明判定逻辑存在严重缺陷，本轮报告不可信。",
        )
        return ctx.make_finding(spec, "inconclusive", ev.id, f"负样本自检失败：{', '.join(false_positives)} 在不存在路径上产生误报")

    if is_baseline_like(r, ctx.baseline):
        ev = record_probe(ctx, target, r, label=spec.label, summary=f"我们故意访问了一个必然不存在的随机地址（{target}），网站返回与基准（base-001）完全一致，且经所有敏感路径判定器复测均未误报。")
        return ctx.make_finding(spec, "not_vuln", ev.id, "负样本自检通过：基线准确且敏感路径判定器零误报")
    if is_baseline_near(r, ctx.baseline):
        ev = record_probe(ctx, target, r, label=spec.label, summary=f"访问必然不存在的随机地址（{target}）返回状态码 {r.status}，大小与基准接近且判定器均未误报。")
        return ctx.make_finding(spec, "not_vuln", ev.id, "负样本自检通过：近似基线生效且判定器零误报")

    ev = record_probe(ctx, target, r, label=spec.label, summary=f"访问必然不存在的随机地址（{target}）返回了 {r.status}（大小 {len(r.body)} 字节），与基准差异较大，说明目标错误页不稳定。")
    return ctx.make_finding(spec, "inconclusive", ev.id, "负样本与基准差异较大，本轮其余结论建议重点复核")


# ─── 7. 报告（白话为主 + 完整可验证响应头）────────────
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
        summary += f"另有 **{len(inconclusive)} 项无法自动确认**（例如被防火墙拦下、大体积错误页或页面异常），需要人工看一眼。"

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


# ─── 8. 编排 ─────────────────────────────────────────
def main() -> int:
    parser = argparse.ArgumentParser(description="preflight demo")
    parser.add_argument("--url", required=True, help="目标 URL，例如 https://example.com")
    parser.add_argument("--auth-path", default="/api/admin", help="匿名越权探测的敏感接口路径，默认 /api/admin")
    parser.add_argument("--no-baseline", action="store_true", help="跳过基线采样（用于校准对照实验）")
    args = parser.parse_args()

    raw_url = args.url.rstrip("/")
    parsed = urlparse(raw_url)
    origin = f"{parsed.scheme}://{parsed.netloc}"
    host = parsed.netloc

    run_id = datetime.now().strftime("%Y%m%d-%H%M%S")
    run_dir = Path("runs") / run_id
    if run_dir.exists():
        run_dir = Path("runs") / f"{run_id}-{secrets.token_hex(2)}"
    run_dir.mkdir(parents=True, exist_ok=True)

    ctx = Context(url=raw_url, origin=origin, host=host, run_dir=run_dir, auth_path=args.auth_path, no_baseline=args.no_baseline)
    ctx.baseline = take_baseline(ctx)

    findings = [spec.fn(ctx, spec) for spec in REGISTRY]
    ordered_ev = sorted(ctx.evidences, key=lambda e: (0 if e.kind == "probe" else 1, e.id))
    report = render_report(raw_url, findings, ordered_ev)
    report_path = run_dir / "report.md"
    report_path.write_text(report, encoding="utf-8")

    counts = Counter(f.verdict for f in findings)
    print(f"[preflight] target={raw_url} (rules={len(REGISTRY)})")
    print(f"[preflight] verdicts: {counts['confirmed']} confirmed / {counts['inconclusive']} inconclusive / {counts['not_vuln']} not_vuln")
    for f in findings:
        print(f"  - [{f.tier}] {f.rule}: {f.verdict} ({f.evidence_id}) — {f.reason}")
    print(f"[preflight] report: {report_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
