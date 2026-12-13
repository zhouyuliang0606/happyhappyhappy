"""W1 最小建面：首页 / 同源链接 / 表单 / 脚本 / robots / sitemap -> endpoint 清单。

只做一次浅层抓取，不爆破、不跨域、不登录。所有 endpoint 都记录来源与置信度，
供覆盖账本和前端执行图使用。
"""
from __future__ import annotations

from collections import Counter
from html.parser import HTMLParser
import re
from typing import Callable, Any
from urllib.parse import urljoin, urlparse, parse_qsl

MAX_ENDPOINTS = 200
MAX_SCRIPTS = 10
MAX_PATH_LEN = 300

STATIC_EXTS = {
    ".css", ".js", ".mjs", ".map", ".png", ".jpg", ".jpeg", ".gif", ".svg", ".ico", ".webp",
    ".woff", ".woff2", ".ttf", ".eot", ".mp4", ".webm", ".mp3", ".wav", ".pdf",
}
SKIP_SCHEMES = ("mailto:", "tel:", "javascript:", "data:", "blob:")
SKIP_PATH_PREFIXES = ("/static/", "/assets/", "/cdn-cgi/", "/_next/static/", "/favicon.ico")

SOURCE_RANK = {"form": 5, "js": 4, "sitemap": 3, "robots": 2, "link": 1, "html": 0}

JS_CALL_RE = re.compile(
    r"""(?:fetch|axios(?:\.(?:get|post|put|patch|delete))?|\$\.(?:get|post|ajax))\s*\(\s*['"`]([^'"`\s]{1,300})['"`]""",
    re.IGNORECASE,
)
JS_STRING_RE = re.compile(
    r"""['"`](/(?:api|rest|graphql|v\d+|admin|users?|orders?|products?|news|config|auth|login|search|upload|health)[^'"`\s]{0,200})['"`]""",
    re.IGNORECASE,
)
LOC_RE = re.compile(r"<loc>\s*([^<\s]+)\s*</loc>", re.IGNORECASE)
DYNAMIC_SEG_RE = re.compile(r"^(\{[^/]+\}|:[A-Za-z_][\w-]*)$")


class _HtmlScan(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.links: list[str] = []
        self.forms: list[tuple[str, str]] = []
        self.scripts: list[str] = []
        self.inline_scripts: list[str] = []
        self._in_script = False
        self._buf: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        data = {key.lower(): (value or "") for key, value in attrs}
        if tag == "a" and data.get("href"):
            self.links.append(data["href"])
        elif tag == "form":
            self.forms.append((data.get("action") or "", (data.get("method") or "GET").upper()))
        elif tag == "script":
            if data.get("src"):
                self.scripts.append(data["src"])
            else:
                self._in_script = True
                self._buf = []

    def handle_data(self, data: str) -> None:
        if self._in_script:
            self._buf.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "script" and self._in_script:
            text = "".join(self._buf).strip()
            if text:
                self.inline_scripts.append(text)
            self._in_script = False
            self._buf = []


def _same_origin(base_url: str, candidate: str) -> bool:
    base = urlparse(base_url)
    target = urlparse(candidate)
    return target.scheme in ("http", "https") and target.netloc.lower() == base.netloc.lower()


def _clean_candidate(raw: str, base_url: str) -> dict[str, Any] | None:
    value = (raw or "").strip()
    if not value or value.startswith("#") or value.lower().startswith(SKIP_SCHEMES):
        return None
    absolute = urljoin(base_url, value)
    if not _same_origin(base_url, absolute):
        return None
    parsed = urlparse(absolute)
    path = parsed.path or "/"
    if len(path) > MAX_PATH_LEN or path.startswith(SKIP_PATH_PREFIXES):
        return None
    lower = path.lower()
    if any(lower.endswith(ext) for ext in STATIC_EXTS):
        return None
    segments = [seg for seg in path.split("/") if seg]
    dynamic = any(DYNAMIC_SEG_RE.match(seg) or "${" in seg for seg in segments)
    params = [key for key, _ in parse_qsl(parsed.query, keep_blank_values=True) if key]
    params += [seg.strip("{}:").split(":", 1)[0] for seg in segments if DYNAMIC_SEG_RE.match(seg)]
    canonical = path + (f"?{parsed.query}" if parsed.query else "")
    return {
        "path": canonical,
        "url": absolute,
        "params": sorted({param for param in params if param}),
        "dynamic": dynamic,
    }


def _extract_js(script: str) -> list[tuple[str, str]]:
    found: list[tuple[str, str]] = []
    seen: set[str] = set()
    for match in JS_CALL_RE.finditer(script):
        value = match.group(1)
        if value not in seen:
            seen.add(value)
            found.append((value, "explicit"))
    for match in JS_STRING_RE.finditer(script):
        value = match.group(1)
        if value not in seen:
            seen.add(value)
            found.append((value, "inferred"))
    return found


def _push(
    bucket: dict[str, dict[str, Any]],
    base_url: str,
    raw: str,
    source: str,
    method: str = "GET",
    confidence: str = "explicit",
    snippet: str = "",
) -> None:
    item = _clean_candidate(raw, base_url)
    if not item:
        return
    method = method.upper() if method.upper() in ("GET", "HEAD") else method.upper()
    key = f"{method} {item['path']}"
    existing = bucket.get(key)
    if existing:
        if source not in existing["sources"]:
            existing["sources"].append(source)
            existing["sources"].sort(key=lambda name: -SOURCE_RANK.get(name, 0))
        existing["params"] = sorted(set(existing["params"]) | set(item["params"]))
        existing["dynamic"] = existing["dynamic"] or item["dynamic"]
        if confidence == "explicit":
            existing["confidence"] = "explicit"
        if snippet and not existing.get("snippet"):
            existing["snippet"] = snippet
        return
    bucket[key] = {
        "path": item["path"],
        "url": item["url"],
        "method": method,
        "params": item["params"],
        "dynamic": item["dynamic"],
        "sources": [source],
        "source": source,
        "confidence": confidence,
        "snippet": snippet,
    }


def _read_text(resp: Any) -> str:
    return resp.body.decode("utf-8", errors="replace") if resp and getattr(resp, "body", None) else ""


def build_surface(base_url: str, get: Callable[[str], Any]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """抓首页并提取 endpoint。`get(url)` 返回 HttpResp 或 None。"""
    origin = f"{urlparse(base_url).scheme}://{urlparse(base_url).netloc}"
    base = f"{origin}/"
    home = get(base)
    if home is None:
        return [], {"error": "homepage_unreachable", "homepage_status": 0}

    html_text = _read_text(home)
    scanner = _HtmlScan()
    try:
        scanner.feed(html_text)
    except Exception:
        # 残缺 HTML 也保留已经解析出的部分
        pass

    bucket: dict[str, dict[str, Any]] = {}
    _push(bucket, base, "/", "html")

    link_count = 0
    for href in scanner.links:
        before = len(bucket)
        _push(bucket, base, href, "link", snippet=f'<a href="{href[:120]}">')
        if len(bucket) > before:
            link_count += 1
    form_count = 0
    for action, method in scanner.forms:
        before = len(bucket)
        _push(bucket, base, action or "/", "form", method=method, snippet=f'<form action="{action[:100]}" method="{method}">')
        if len(bucket) > before:
            form_count += 1

    scripts_fetched = 0
    for src in scanner.scripts[:MAX_SCRIPTS]:
        script_url = urljoin(base, src)
        if not _same_origin(base, script_url):
            continue
        resp = get(script_url)
        if resp is None or getattr(resp, "status", 0) >= 400:
            continue
        scripts_fetched += 1
        for value, confidence in _extract_js(_read_text(resp)):
            _push(bucket, base, value, "js", confidence=confidence, snippet=value[:120])
    for script in scanner.inline_scripts:
        for value, confidence in _extract_js(script):
            _push(bucket, base, value, "js", confidence=confidence, snippet=value[:120])

    robots = get(urljoin(origin, "/robots.txt"))
    robots_paths = 0
    if robots is not None and getattr(robots, "status", 0) == 200:
        for line in _read_text(robots).splitlines():
            if ":" not in line:
                continue
            key, value = line.split(":", 1)
            if key.strip().lower() in ("allow", "disallow"):
                path = value.strip()
                if path.startswith("/"):
                    before = len(bucket)
                    _push(bucket, base, path, "robots", confidence="inferred", snippet=line.strip()[:120])
                    if len(bucket) > before:
                        robots_paths += 1

    sitemap = get(urljoin(origin, "/sitemap.xml"))
    sitemap_locs = 0
    if sitemap is not None and getattr(sitemap, "status", 0) == 200:
        for loc in LOC_RE.findall(_read_text(sitemap)):
            before = len(bucket)
            _push(bucket, base, loc, "sitemap", confidence="explicit", snippet=loc[:120])
            if len(bucket) > before:
                sitemap_locs += 1

    def sort_key(item: dict[str, Any]) -> tuple[int, str]:
        path = item["path"].lower()
        if any(part in path for part in ("/api/", "/rest/", "/graphql", "/v1/", "/v2/", "/v3/")):
            rank = 0
        elif item["sources"] and item["sources"][0] in ("form", "js"):
            rank = 1
        else:
            rank = 2
        return rank, path

    items = sorted(bucket.values(), key=sort_key)[:MAX_ENDPOINTS]
    for index, item in enumerate(items, 1):
        item["id"] = f"ep-{index:03d}"
    by_source = Counter(src for item in items for src in item["sources"])
    meta = {
        "origin": origin,
        "homepage_status": getattr(home, "status", 0),
        "total": len(items),
        "links": link_count,
        "forms": form_count,
        "scripts_fetched": scripts_fetched,
        "inline_scripts": len(scanner.inline_scripts),
        "robots_paths": robots_paths,
        "sitemap_locs": sitemap_locs,
        "by_source": dict(by_source),
    }
    return items, meta
