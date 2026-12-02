# 02 · authz-matrix（权限矩阵）

> 把「哪个身份能访问哪个接口」测成一张表，未授权访问从这张表里掉出来。
>
> 属于 preflight 平台。规则库在 `rules/`，证据落 `runs/<run_id>/`。

## 边界与禁止（Agent 必读 · 违反即越界）

### 任务边界

- 只发只读请求（`GET`/`HEAD`），身份用测试账号
- 身份集合固定四种：`anonymous` / `user_a` / `user_b` / `admin`（有则加）
- 每个接口 × 每个身份 1 次请求，不重复
- 判定看 **响应内容**，不看状态码

### 流程硬禁止

- 禁止用真实用户凭据（只用台账里的测试账号）
- 禁止对写接口发写请求
- 禁止把 200 + 空对象判成"可访问"（必须看 body 形态）
- 禁止跨身份复用 Cookie

## 两层模型 + 运行模式

| 模式 | 输入 | 面从哪来 |
|---|---|---|
| `greybox` | URL + OpenAPI + 2 账号 | 规范解析 + 路由表差集 |
| `blackbox` | 只有 URL | 爬 + bundle 提取 + 有限枚举 |

默认 `greybox`。`blackbox` 下本 skill 的所有"推断类"结论必须标 `inferred`。

## 完成定义

- [ ] 矩阵覆盖 `surface.json` 里 100% 的接口
- [ ] 四身份全部有结果（缺账号时该列标 `skipped` 并写原因）
- [ ] 所有"匿名 200"已人工确认 body 形态
- [ ] `anonymous.php` 类误判（SPA 回 index.html）已排除

## 脚本与门禁

| 门禁 | 何时 | 做什么 |
|---|---|---|
| G1 输入门 | 开跑前 | 校验 scope 台账 + 前置条件（见本节末） |
| G2 面门 | 本 skill 结束 | 产出非空、无 source 的已标 `inferred`、口径一致 |

前置条件：至少 2 个测试账号；`surface.json` 已产出

## 工具与输出约束

| 约束 | 说明 |
|---|---|
| 大文件 | >100KB 的 `index-*.js` **禁止** Read/grep 进上下文，用脚本批处理 |
| grep 输出 | 必须 `\| head -20`，对话只保留 path 摘要 |
| 校验 | 用 `wc -l` / `ls \| wc -l`，禁止 Read 整个目录 |
| 中间产物 | 一律写 `runs/<run_id>/02-authz-matrix/`，不贴进对话 |
| 请求上限 | 单接口 ≤ 1 次；全 skill ≤ 接口数 × 身份数 次 |

## 执行路线图

| Phase | 做什么 | 产出 |
|---|---|---|
| 0 | 建立身份池（登录、取 Cookie/Token） | `identities.json` |
| 1 | 逐接口 × 逐身份请求 | 原始响应落 `raw/` |
| 2 | body 形态判定（业务数据 / 空对象 / 错误页 / 登录页） | `matrix.csv` |
| 3 | 差异分析：同接口不同身份的状态/长度/字段差异 | `diff.json` |
| 4 | 未授权与越权候选 → 交 `06-idor-diff` 深判 | `candidates.json` |

## 产出表

| 文件 | Phase | 内容 |
|---|---|---|
| `identities.json` | 0 | 四身份凭据（加密存储，不入 git） |
| `raw/` | 1 | 每请求原始响应 |
| `matrix.csv` | 2 | `endpoint,identity,status,len,body_kind` |
| `diff.json` | 3 | 身份间差异 |
| `candidates.json` | 4 | 疑似未授权/越权清单 |

## 附加资源

- `refs/body-shape.md` —— 业务数据 / 空对象 / 错误页 的判定特征（待写）
- `refs/spa-false-positive.md` —— SPA 回 index.html 的识别（待写）

---
