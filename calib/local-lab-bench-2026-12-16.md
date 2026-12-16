# 本地靶场复跑数据（2026-12-16）

> 生成时间：2026-12-16T18:13:56 ｜ 脚本：`scripts/bench_local_lab.py` ｜ HEAD：`903a667`
> 靶场：`http://127.0.0.1:8000`（本地端口，跑完自动关闭）；每次运行目录：`D:\自动挖漏洞项目\runs\local-bench-20261216-181356`

## 1. 重复性摘要

| 模式 | 重复次数 | 耗时 ms（min/avg/max） | 判定计数（每次一致） | 证据文件数 | 重复一致 |
|---|---:|---|---|---:|---|
| vertical（建面+匿名验证） | 3 | 1447.8 / 1483.5 / 1541.8 | confirmed=2 / inconclusive=3 / not_vuln=3 | 17 | 是 |
| rules（9 条可执行规则） | 3 | 1026.4 / 1059.4 / 1094.3 | confirmed=7 / not_vuln=2 | 10 | 是 |

## 2. vertical 逐接口结果

覆盖账本：total=17 · tested=8 · skipped=9 · missing=0；跳过原因：{"business_data": 2, "waf_or_error": 1, "ambiguous_json": 2, "public_data": 1, "auth_denied": 2, "not_api_endpoint": 9}

| 接口 | 来源 | 状态 | 原因 | 判定 |
|---|---|---|---|---|
| `/api/admin` | js | tested | business_data | confirmed |
| `/api/limited` | js | tested | waf_or_error | inconclusive |
| `/api/news?page=1` | js | tested | ambiguous_json | inconclusive |
| `/api/orders?userId=1` | js | tested | business_data | confirmed |
| `/api/products` | js | tested | ambiguous_json | inconclusive |
| `/api/public/config` | js | tested | public_data | not_vuln |
| `/api/Users` | js | tested | auth_denied | not_vuln |
| `/rest/admin/application-configuration` | js | tested | auth_denied | not_vuln |
| `/search` | form | skipped | not_api_endpoint | — |
| `/` | html | skipped | not_api_endpoint | — |
| `/.env` | robots | skipped | not_api_endpoint | — |
| `/.git/` | robots | skipped | not_api_endpoint | — |
| `/about` | link | skipped | not_api_endpoint | — |
| `/backup.zip` | sitemap | skipped | not_api_endpoint | — |
| `/docs` | link | skipped | not_api_endpoint | — |
| `/ftp` | link | skipped | not_api_endpoint | — |
| `/login` | link | skipped | not_api_endpoint | — |

## 3. rules 逐规则结果

| 规则 | severity | 判定 | 证据 |
|---|---|---|---|
| `authz.anonymous.access` | critical | confirmed | ev-001 |
| `cors.wildcard.credentialed` | high | confirmed | ev-002 |
| `exposure.backup` | high | confirmed | ev-003 |
| `exposure.env` | critical | confirmed | ev-004 |
| `exposure.git` | high | confirmed | ev-005 |
| `hdr.missing.csp` | low | confirmed | ev-006 |
| `hdr.missing.hsts` | medium | not_vuln | ev-007 |
| `secret.error.stacktrace` | low | confirmed | ev-008 |
| `meta.negative.control` | low | not_vuln | ev-009 |

## 4. 每次运行明细

| 模式 | run_id | 退出码 | 耗时 ms | 判定计数 | 证据文件 | 事件数 |
|---|---|---|---|---|---|---|
| vertical | vertical-1 | 0 | 1447.8 | confirmed=2 / inconclusive=3 / not_vuln=3 | 17 | 84 |
| vertical | vertical-2 | 0 | 1541.8 | confirmed=2 / inconclusive=3 / not_vuln=3 | 17 | 84 |
| vertical | vertical-3 | 0 | 1461.0 | confirmed=2 / inconclusive=3 / not_vuln=3 | 17 | 84 |
| rules | rules-1 | 0 | 1026.4 | confirmed=7 / not_vuln=2 | 10 | 31 |
| rules | rules-2 | 0 | 1057.4 | confirmed=7 / not_vuln=2 | 10 | 31 |
| rules | rules-3 | 0 | 1094.3 | confirmed=7 / not_vuln=2 | 10 | 31 |

## 5. 回归校验

- [x] vertical 重复判定一致
- [x] rules 重复判定一致
- [x] vertical 覆盖账本 total=17
- [x] vertical tested=8 / skipped=9 / missing=0
- [x] vertical 判定 2 confirmed / 3 inconclusive / 3 not_vuln
- [x] rules 9 条规则全执行
- [x] rules 判定 7 confirmed / 0 inconclusive / 2 not_vuln

**结论：PASS**

复跑命令：`python scripts/bench_local_lab.py --repeats 3`
