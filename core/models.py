"""Core data models, normalization, baseline template matching, and HTTP helpers."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
import hashlib
import re
from urllib.parse import urlparse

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
ERROR_LEAK_RE = re.compile(
    rb"(SQL syntax|mysql_fetch|ORA-\d{4,5}|PG::|SQLite3::|Traceback \(most recent call last\)|NullPointerException|Fatal error:|Exception in thread|Stack trace:)",
    re.IGNORECASE,
)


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
    url: str
    host: str
    final_url: str
    redirect_chain: list[str]
    content_type: str
    status: int
    bytes: int
    req_headers: dict[str, str]
    resp_headers: dict[str, str]
    body_sha256: str
    body_full_sha256: str
    norm_sha256: str
    body_preview: str
    ts: str
    samples: list[dict] = field(default_factory=list)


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
    name: str
    category: str
    tier: str
    severity: str
    label: str
    advice: str
    request: dict
    strategy: str
    params: dict
    constraints: list | dict
    source_file: str = ""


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
    return bool(ERROR_LEAK_RE.search(resp.body[:16384]))


def is_waf_or_block(resp: HttpResp) -> bool:
    if resp.status in BLOCK_STATUSES or resp.status >= 500:
        return True
    return any(k in resp.body[:4096] for k in WAF_KEYWORDS)


def is_html_body(resp: HttpResp) -> bool:
    ct = resp.headers.get("content-type", "").lower()
    if "text/html" in ct:
        return True
    head = resp.body[:300].lstrip().lower()
    return head.startswith((b"<!doctype html", b"<html", b"<head", b"<body")) or b"<html" in head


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


def is_baseline_near(resp: HttpResp, baseline: dict | None) -> bool:
    if not baseline or resp.status not in (200, 403, 404) or has_error_leak_hint(resp):
        return False
    templates = baseline.get("templates") or [baseline]
    return any(
        resp.status == tpl["status"] and abs(len(resp.body) - tpl["bytes"]) / max(tpl["bytes"], 1) < 0.1
        for tpl in templates
    )


def is_large_unexpected_error(resp: HttpResp, baseline: dict | None, url: str = "", threshold: int = LARGE_ERROR_BYTES) -> bool:
    if has_error_leak_hint(resp):
        return True
    return resp.status != 200 and len(resp.body) > threshold and not is_same_template(resp, baseline, url)
