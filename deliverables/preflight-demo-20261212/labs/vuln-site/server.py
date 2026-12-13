#!/usr/bin/env python3
"""preflight 本地演示靶场：故意保留若干只读漏洞，仅监听 127.0.0.1。

用法:
    python labs/vuln-site/server.py --port 8000

这不是攻击工具，也不接受任何写操作；所有响应都是固定的合成数据。
"""
from __future__ import annotations

import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json

INDEX_HTML = b"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><title>Acme Shop (demo)</title></head>
<body>
<h1>Acme Shop</h1>
<p>preflight \xe6\x9c\xac\xe5\x9c\xb0\xe6\xbc\x94\xe7\xa4\xba\xe7\x9b\xae\xe6\xa0\x87</p>
<nav>
  <a href="/about">\xe5\x85\xb3\xe4\xba\x8e\xe6\x88\x91\xe4\xbb\xac</a>
  <a href="/docs">\xe6\x8e\xa5\xe5\x8f\xa3\xe6\x96\x87\xe6\xa1\xa3</a>
  <a href="/login">\xe7\x99\xbb\xe5\xbd\x95</a>
  <a href="/ftp">\xe6\x96\x87\xe4\xbb\xb6\xe4\xb8\xad\xe5\xbf\x83</a>
</nav>
<form action="/search" method="get">
  <input name="q" value="demo"><button type="submit">\xe6\x90\x9c\xe7\xb4\xa2</button>
</form>
<script src="/static/app.js"></script>
<script>
  fetch('/api/orders?userId=1');
  fetch('/api/news?page=1');
  fetch('/api/products');
  axios.get('/api/public/config');
</script>
</body></html>"""

STATIC_APP_JS = b"""async function loadAdmin() {
  return fetch('/api/admin');
}
const usersUrl = '/api/Users';
fetch('/api/limited');
axios.get('/rest/admin/application-configuration');
"""

ROBOTS_TXT = b"""User-agent: *
Disallow: /api/Users
Disallow: /rest/admin/application-configuration
Disallow: /.env
Disallow: /.git/
"""

SITEMAP_XML = b"""<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
  <url><loc>http://127.0.0.1:8000/about</loc></url>
  <url><loc>http://127.0.0.1:8000/docs</loc></url>
  <url><loc>http://127.0.0.1:8000/api/news?page=1</loc></url>
  <url><loc>http://127.0.0.1:8000/api/products</loc></url>
  <url><loc>http://127.0.0.1:8000/backup.zip</loc></url>
</urlset>
"""

NOT_FOUND_HTML = b"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>Not Found</title></head>
<body><h1>404 Not Found</h1><p>The page you requested does not exist.</p></body></html>"""

FTP_HTML = b"""<!doctype html>
<html><head><meta charset="utf-8"><title>Index of /ftp</title></head>
<body><h1>Index of /ftp</h1><ul><li><a href="dump.sql">dump.sql</a></li><li><a href="backup.zip">backup.zip</a></li></ul></body></html>"""

ABOUT_HTML = b"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><title>\xe5\x85\xb3\xe4\xba\x8e Acme</title></head>
<body><h1>\xe5\x85\xb3\xe4\xba\x8e Acme</h1><p>\xe6\xbc\x94\xe7\xa4\xba\xe7\x94\xa8\xe7\x9a\x84\xe5\x95\x86\xe5\xba\x97\xe9\xa1\xb5\xe9\x9d\xa2\xe3\x80\x82</p></body></html>"""

DOCS_HTML = b"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><title>\xe6\x8e\xa5\xe5\x8f\xa3\xe6\x96\x87\xe6\xa1\xa3</title></head>
<body><h1>\xe6\x8e\xa5\xe5\x8f\xa3\xe6\x96\x87\xe6\xa1\xa3</h1><p>/api/admin /api/orders /api/news /api/products</p></body></html>"""

LOGIN_HTML = b"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><title>\xe7\x99\xbb\xe5\xbd\x95</title></head>
<body><h1>\xe7\x99\xbb\xe5\xbd\x95</h1><form action="/login" method="post"><input name="username"><input name="password" type="password"></form></body></html>"""

SEARCH_HTML = b"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><title>\xe6\x90\x9c\xe7\xb4\xa2</title></head>
<body><h1>\xe6\x90\x9c\xe7\xb4\xa2\xe7\xbb\x93\xe6\x9e\x9c</h1><p>\xe6\xbc\x94\xe7\xa4\xba\xe6\x90\x9c\xe7\xb4\xa2\xe9\xa1\xb5\xe3\x80\x82</p></body></html>"""

ENV_TEXT = b"""APP_ENV=production
DB_HOST=127.0.0.1
DB_PASSWORD=preflight-demo-pass
API_TOKEN=demo-token-0123456789
SECRET_KEY=demo-secret-key
"""

TRACE_HTML = b"""<!doctype html>
<html><body><h1>Internal Server Error</h1>
<pre>Traceback (most recent call last):
  File "/app/main.py", line 42, in handler
    payload = json.loads(raw)
ValueError: Expecting value: line 1 column 1 (char 0)</pre>
</body></html>"""

ADMIN_JSON = json.dumps({
    "tenant": "demo",
    "users": [
        {"id": 1, "name": "演示用户 A", "phone_tail": "1234"},
        {"id": 2, "name": "演示用户 B", "phone_tail": "5678"},
    ],
}, ensure_ascii=False).encode("utf-8")

ORDERS_JSON = json.dumps({
    "userId": 1,
    "orders": [
        {"orderId": "A1001", "amount": 199, "address": "演示地址 1 号"},
    ],
}, ensure_ascii=False).encode("utf-8")

NEWS_JSON = json.dumps([
    {"id": 1, "title": "演示新闻", "url": "/news/1"},
], ensure_ascii=False).encode("utf-8")

PRODUCTS_JSON = json.dumps([
    {"id": 1, "name": "演示商品", "price": 99},
], ensure_ascii=False).encode("utf-8")

PUBLIC_CONFIG_JSON = json.dumps({
    "id": "site-config",
    "name": "Acme Shop",
    "url": "/",
    "icon": "/favicon.ico",
    "sort": 1,
}, ensure_ascii=False).encode("utf-8")


class LabHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "preflight-lab/0.1"

    def log_message(self, fmt: str, *args) -> None:
        print(f"[lab] {self.address_string()} {fmt % args}", flush=True)

    def _send(self, status: int, body: bytes, content_type: str = "text/html; charset=utf-8", extra_headers: dict | None = None) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Preflight-Lab", "local-demo-target")
        for key, value in (extra_headers or {}).items():
            self.send_header(key, value)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def do_GET(self) -> None:  # noqa: N802 - stdlib naming
        path = self.path.split("?", 1)[0]
        origin = self.headers.get("Origin")
        cors_headers = (
            {
                "Access-Control-Allow-Origin": origin,
                "Access-Control-Allow-Credentials": "true",
            }
            if origin
            else None
        )

        if path == "/":
            self._send(200, INDEX_HTML, extra_headers=cors_headers)
        elif path == "/about":
            self._send(200, ABOUT_HTML)
        elif path == "/docs":
            self._send(200, DOCS_HTML)
        elif path == "/login":
            self._send(200, LOGIN_HTML)
        elif path == "/search":
            self._send(200, SEARCH_HTML)
        elif path == "/robots.txt":
            self._send(200, ROBOTS_TXT, "text/plain; charset=utf-8")
        elif path == "/sitemap.xml":
            self._send(200, SITEMAP_XML, "application/xml; charset=utf-8")
        elif path == "/static/app.js":
            self._send(200, STATIC_APP_JS, "application/javascript; charset=utf-8")
        elif path == "/.git/HEAD":
            self._send(200, b"ref: refs/heads/main\n", "text/plain; charset=utf-8")
        elif path == "/.env":
            self._send(200, ENV_TEXT, "text/plain; charset=utf-8")
        elif path == "/api/admin":
            self._send(200, ADMIN_JSON, "application/json; charset=utf-8")
        elif path == "/api/orders":
            self._send(200, ORDERS_JSON, "application/json; charset=utf-8")
        elif path == "/api/news":
            self._send(200, NEWS_JSON, "application/json; charset=utf-8")
        elif path == "/api/products":
            self._send(200, PRODUCTS_JSON, "application/json; charset=utf-8")
        elif path == "/api/public/config":
            self._send(200, PUBLIC_CONFIG_JSON, "application/json; charset=utf-8")
        elif path == "/api/limited":
            self._send(429, b'{"error":"rate_limited"}', "application/json; charset=utf-8")
        elif path in ("/api/Users", "/rest/admin/application-configuration"):
            self._send(401, b'{"error":"unauthorized"}', "application/json; charset=utf-8")
        elif path == "/api/__preflight_error_probe__":
            self._send(500, TRACE_HTML)
        elif path == "/ftp":
            self._send(200, FTP_HTML)
        elif path == "/backup.zip":
            self._send(200, b"PK\x03\x04" + b"\x00" * 2048, "application/zip")
        else:
            self._send(404, NOT_FOUND_HTML)

    do_HEAD = do_GET


def main() -> None:
    parser = argparse.ArgumentParser(description="preflight local vulnerable demo target")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()

    server = ThreadingHTTPServer((args.host, args.port), LabHandler)
    print(f"[lab] preflight demo target: http://{args.host}:{args.port}", flush=True)
    print("[lab] endpoints: /  /.git/HEAD  /.env  /api/admin  /ftp  /api/__preflight_error_probe__", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("[lab] stopping", flush=True)
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
