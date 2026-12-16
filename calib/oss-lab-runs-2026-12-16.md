# 开源靶场实测数据（2026-12-16）

> 两个免 Docker 的开源靶场：OWASP Juice Shop 20.5.0（Node 22）与 VAmPI（Flask，OWASP API Top 10）。
> 均为本地临时端口启动，用 `python -m core.run --url <URL>` 测试；跑完已停进程。

## OWASP Juice Shop 20.5.0

- 来源：https://github.com/juice-shop/juice-shop/releases/tag/v20.5.0
- 运行：Node.js v22.24.0 (portable), release zip node22_win32_x64
- URL：`http://127.0.0.1:3010`

### rules · 9 条可执行规则（默认 authz 路径）（`rules-1`）

- 判定计数：**confirmed=4 / inconclusive=1 / not_vuln=4**；证据文件 10 个

| 规则/接口 | 判定 | 证据 URL | 状态/字节 |
|---|---|---|---|
| `authz.anonymous.access` | confirmed | `http://127.0.0.1:3010/rest/admin/application-configuration` | 200 / 36154B |
| `cors.wildcard.credentialed` | inconclusive | `http://127.0.0.1:3010/` | 200 / 10017B |
| `exposure.backup` | confirmed | `http://127.0.0.1:3010/ftp` | 200 / 11296B |
| `exposure.env` | not_vuln | `http://127.0.0.1:3010/.env` | 200 / 10017B |
| `exposure.git` | not_vuln | `http://127.0.0.1:3010/.git/HEAD` | 200 / 10017B |
| `hdr.missing.csp` | confirmed | `http://127.0.0.1:3010/` | 200 / 10017B |
| `hdr.missing.hsts` | not_vuln | `http://127.0.0.1:3010/` | 200 / 10017B |
| `secret.error.stacktrace` | confirmed | `http://127.0.0.1:3010/api/admin` | 500 / 2968B |
| `meta.negative.control` | not_vuln | `http://127.0.0.1:3010/1af6c38ca96af73ba88cf237` | 200 / 10017B |

### vertical · 自动建面 + 匿名验证（URL 输入）（`vertical-1`）

- 判定计数：**confirmed=1 / inconclusive=24 / not_vuln=15**；证据文件 81 个
- 覆盖账本：total=50 · tested=40 · skipped=10 · missing=0；来源 {"js": 48, "html": 1, "robots": 1}
- 确认接口：`/api/Feedbacks`

| 规则/接口 | 判定 | 证据 URL | 状态/字节 |
|---|---|---|---|
| `authz.anonymous.access@/api/Addresss` | not_vuln | `http://127.0.0.1:3010/api/Addresss` | 401 / 83B |
| `authz.anonymous.access@/api/BasketItems` | not_vuln | `http://127.0.0.1:3010/api/BasketItems` | 401 / 972B |
| `authz.anonymous.access@/api/Cards` | not_vuln | `http://127.0.0.1:3010/api/Cards` | 401 / 83B |
| `authz.anonymous.access@/api/Challenges` | not_vuln | `http://127.0.0.1:3010/api/Challenges` | 200 / 67661B |
| `authz.anonymous.access@/api/Challenges/?key=nftMintChallenge` | inconclusive | `http://127.0.0.1:3010/api/Challenges/?key=nftMintChallenge` | 200 / 987B |
| `authz.anonymous.access@/api/Complaints` | not_vuln | `http://127.0.0.1:3010/api/Complaints` | 401 / 972B |
| `authz.anonymous.access@/api/Deliverys` | inconclusive | `http://127.0.0.1:3010/api/Deliverys` | 200 / 266B |
| `authz.anonymous.access@/api/Feedbacks` | confirmed | `http://127.0.0.1:3010/api/Feedbacks` | 200 / 1734B |
| `authz.anonymous.access@/api/Hints` | not_vuln | `http://127.0.0.1:3010/api/Hints` | 200 / 99623B |
| `authz.anonymous.access@/api/Products` | inconclusive | `http://127.0.0.1:3010/api/Products` | 200 / 26426B |
| `authz.anonymous.access@/api/Quantitys` | inconclusive | `http://127.0.0.1:3010/api/Quantitys` | 200 / 7628B |
| `authz.anonymous.access@/api/Recycles` | inconclusive | `http://127.0.0.1:3010/api/Recycles` | 200 / 76B |
| `authz.anonymous.access@/api/SecurityAnswers` | not_vuln | `http://127.0.0.1:3010/api/SecurityAnswers` | 401 / 972B |
| `authz.anonymous.access@/api/SecurityQuestions` | inconclusive | `http://127.0.0.1:3010/api/SecurityQuestions` | 200 / 1934B |
| `authz.anonymous.access@/api/Users` | not_vuln | `http://127.0.0.1:3010/api/Users` | 401 / 972B |
| `authz.anonymous.access@/rest/admin` | inconclusive | `http://127.0.0.1:3010/rest/admin` | 500 / 2970B |
| `authz.anonymous.access@/rest/captcha` | inconclusive | `http://127.0.0.1:3010/rest/captcha` | 200 / 47B |
| `authz.anonymous.access@/rest/chat` | inconclusive | `http://127.0.0.1:3010/rest/chat` | 500 / 2968B |
| `authz.anonymous.access@/rest/continue-code` | inconclusive | `http://127.0.0.1:3010/rest/continue-code` | 200 / 79B |
| `authz.anonymous.access@/rest/continue-code-findIt` | inconclusive | `http://127.0.0.1:3010/rest/continue-code-findIt` | 200 / 2B |
| `authz.anonymous.access@/rest/continue-code-findIt/apply/` | inconclusive | `http://127.0.0.1:3010/rest/continue-code-findIt/apply/` | 500 / 3014B |
| `authz.anonymous.access@/rest/continue-code-fixIt` | inconclusive | `http://127.0.0.1:3010/rest/continue-code-fixIt` | 200 / 2B |
| `authz.anonymous.access@/rest/continue-code-fixIt/apply/` | inconclusive | `http://127.0.0.1:3010/rest/continue-code-fixIt/apply/` | 500 / 3012B |
| `authz.anonymous.access@/rest/continue-code/apply/` | inconclusive | `http://127.0.0.1:3010/rest/continue-code/apply/` | 500 / 3000B |
| `authz.anonymous.access@/rest/country-mapping` | inconclusive | `http://127.0.0.1:3010/rest/country-mapping` | 500 / 0B |
| `authz.anonymous.access@/rest/deluxe-membership` | inconclusive | `http://127.0.0.1:3010/rest/deluxe-membership` | 400 / 72B |
| `authz.anonymous.access@/rest/image-captcha/` | not_vuln | `http://127.0.0.1:3010/rest/image-captcha/` | 401 / 46B |
| `authz.anonymous.access@/rest/memories` | not_vuln | `http://127.0.0.1:3010/rest/memories` | 200 / 6183B |
| `authz.anonymous.access@/rest/order-history` | inconclusive | `http://127.0.0.1:3010/rest/order-history` | 500 / 3003B |
| `authz.anonymous.access@/rest/products` | inconclusive | `http://127.0.0.1:3010/rest/products` | 500 / 2976B |
| `authz.anonymous.access@/rest/repeat-notification` | inconclusive | `http://127.0.0.1:3010/rest/repeat-notification` | 200 / 2B |
| `authz.anonymous.access@/rest/saveLoginIp` | not_vuln | `http://127.0.0.1:3010/rest/saveLoginIp` | 401 / 12B |
| `authz.anonymous.access@/rest/track-order` | inconclusive | `http://127.0.0.1:3010/rest/track-order` | 500 / 2982B |
| `authz.anonymous.access@/rest/user` | inconclusive | `http://127.0.0.1:3010/rest/user` | 500 / 2968B |
| `authz.anonymous.access@/rest/user/authentication-details/` | not_vuln | `http://127.0.0.1:3010/rest/user/authentication-details/` | 401 / 972B |
| `authz.anonymous.access@/rest/user/change-password?current=` | not_vuln | `http://127.0.0.1:3010/rest/user/change-password?current=` | 401 / 25B |
| `authz.anonymous.access@/rest/user/login` | not_vuln | `http://127.0.0.1:3010/rest/user/login` | 500 / 2980B |
| `authz.anonymous.access@/rest/user/security-question?email=` | inconclusive | `http://127.0.0.1:3010/rest/user/security-question?email=` | 200 / 2B |
| `authz.anonymous.access@/rest/user/whoami` | inconclusive | `http://127.0.0.1:3010/rest/user/whoami` | 200 / 11B |
| `authz.anonymous.access@/rest/wallet/balance` | not_vuln | `http://127.0.0.1:3010/rest/wallet/balance` | 401 / 83B |

## VAmPI (erev0s/VAmPI, master)

- 来源：https://github.com/erev0s/VAmPI
- 运行：Python 3.11.15 venv, Flask/connexion; /createdb 初始化
- URL：`http://127.0.0.1:5055`

### rules · auth-path=users/v1/_debug（`rules-debug-1`）

- 判定计数：**confirmed=1 / not_vuln=8**；证据文件 10 个

| 规则/接口 | 判定 | 证据 URL | 状态/字节 |
|---|---|---|---|
| `authz.anonymous.access` | confirmed | `http://127.0.0.1:5055/users/v1/_debug` | 200 / 141B |
| `cors.wildcard.credentialed` | not_vuln | `http://127.0.0.1:5055/` | 200 / 271B |
| `exposure.backup` | not_vuln | `http://127.0.0.1:5055/ftp` | 404 / 205B |
| `exposure.env` | not_vuln | `http://127.0.0.1:5055/.env` | 404 / 205B |
| `exposure.git` | not_vuln | `http://127.0.0.1:5055/.git/HEAD` | 404 / 205B |
| `hdr.missing.csp` | not_vuln | `http://127.0.0.1:5055/` | 200 / 271B |
| `hdr.missing.hsts` | not_vuln | `http://127.0.0.1:5055/` | 200 / 271B |
| `secret.error.stacktrace` | not_vuln | `http://127.0.0.1:5055/api/admin` | 404 / 205B |
| `meta.negative.control` | not_vuln | `http://127.0.0.1:5055/eceb8bd6184a1acdbf240493` | 404 / 205B |

### rules · auth-path=users/v1（`rules-users-1`）

- 判定计数：**confirmed=1 / not_vuln=8**；证据文件 10 个

| 规则/接口 | 判定 | 证据 URL | 状态/字节 |
|---|---|---|---|
| `authz.anonymous.access` | confirmed | `http://127.0.0.1:5055/users/v1` | 200 / 92B |
| `cors.wildcard.credentialed` | not_vuln | `http://127.0.0.1:5055/` | 200 / 271B |
| `exposure.backup` | not_vuln | `http://127.0.0.1:5055/ftp` | 404 / 205B |
| `exposure.env` | not_vuln | `http://127.0.0.1:5055/.env` | 404 / 205B |
| `exposure.git` | not_vuln | `http://127.0.0.1:5055/.git/HEAD` | 404 / 205B |
| `hdr.missing.csp` | not_vuln | `http://127.0.0.1:5055/` | 200 / 271B |
| `hdr.missing.hsts` | not_vuln | `http://127.0.0.1:5055/` | 200 / 271B |
| `secret.error.stacktrace` | not_vuln | `http://127.0.0.1:5055/api/admin` | 404 / 205B |
| `meta.negative.control` | not_vuln | `http://127.0.0.1:5055/cb18e1abc74303030e3ad692` | 404 / 205B |

### vertical · URL=/ui/（Swagger UI）（`vertical-ui-1`）

- 判定计数：**inconclusive=1**；证据文件 3 个
- 覆盖账本：total=1 · tested=1 · skipped=0 · missing=0；来源 {"html": 1}
- 确认接口：—

| 规则/接口 | 判定 | 证据 URL | 状态/字节 |
|---|---|---|---|
| `authz.anonymous.access@/` | inconclusive | `http://127.0.0.1:5055/` | 200 / 271B |

## 备注

- 所有运行都在本机临时启动的开源靶场上完成，跑完已停止进程；证据在 runs/oss-20261216-juice 与 runs/oss-20261216-vampi。
- Git Bash 会把以 / 开头的参数转成 Windows 路径（--auth-path /users/... 变成 C:/Program Files/Git/users/...），因此 auth-path 使用不带前导斜杠的写法 users/v1/_debug。
- Juice Shop 要求 Node 22–26；本机 Node 20 会触发 precondition 退出，使用下载的便携 Node v22.24.0。
- Juice Shop secret.error.stacktrace 的 confirmed 证据正文确实包含 Express 错误页和 D:\... 路径堆栈，不是纯误报。

## 复跑提示

- Juice Shop：解压发行包后 `PORT=3010 <node22> build/app.js`，再 `python -m core.run --url http://127.0.0.1:3010 --mode vertical` 或 `--mode rules`。
- VAmPI：venv 安装 requirements 后 `port=5055 python app.py`，先 `GET /createdb`，再 `python -m core.run --url http://127.0.0.1:5055 --mode rules --auth-path users/v1/_debug`。
