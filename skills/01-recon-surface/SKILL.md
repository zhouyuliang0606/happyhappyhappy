# 01 · recon-surface（建面）

> 把「有哪些接口、哪些参数、哪些字段」摸全，且每一条都能指回来源。
>
> 属于 preflight 平台。规则库在 `rules/`，证据落 `runs/<run_id>/`。

## 边界与禁止（Agent 必读 · 违反即越界）

### 任务边界

- 只做只读请求（`GET`/`HEAD`/`OPTIONS`）探面；发现写接口只记录，不调用
- 只测 `scope_rule` 允许的 host
- 每条 endpoint/param **必须带 `source{file,line,snippet}`**；无 source 标 `inferred`，不进主图
- 影子接口（后端有、前端未调）必须单列，它们往往权限最松

### 流程硬禁止

- 禁止在没跑完 Phase 1 静态提取前就对 bundle 反复 grep
- 禁止把 `inferred` 节点写进 `surface_edge`
- 禁止对同一路径做全字典爆破（本 skill 不做爆破，爆破属 `blackbox` 的 `surface-burst`）
- 禁止把整段 bundle 内容贴进对话

## 两层模型 + 运行模式

| 模式 | 输入 | 面从哪来 |
|---|---|---|
| `greybox` | URL + OpenAPI + 2 账号 | 规范解析 + 路由表差集 |
| `blackbox` | 只有 URL | 爬 + bundle 提取 + 有限枚举 |

默认 `greybox`。`blackbox` 下本 skill 的所有"推断类"结论必须标 `inferred`。

## 完成定义

- [ ] `api_static.txt` 非空（`wc -l` > 0）
- [ ] OpenAPI 解析出的接口数 ≥ 规范条目数 × 0.95
- [ ] 影子接口列表已产出（可为空，但必须跑过差集）
- [ ] `params_merged.json` 每条带 `source` 或标 `inferred`
- [ ] 无 source 的节点数 / 总节点数 < 20%

## 脚本与门禁

| 门禁 | 何时 | 做什么 |
|---|---|---|
| G1 输入门 | 开跑前 | 校验 scope 台账 + 前置条件（见本节末） |
| G2 面门 | 本 skill 结束 | 产出非空、无 source 的已标 `inferred`、口径一致 |

前置条件：scope 台账存在且未过期；OpenAPI 可解析（blackbox 模式除外）

## 工具与输出约束

| 约束 | 说明 |
|---|---|
| 大文件 | >100KB 的 `index-*.js` **禁止** Read/grep 进上下文，用脚本批处理 |
| grep 输出 | 必须 `\| head -20`，对话只保留 path 摘要 |
| 校验 | 用 `wc -l` / `ls \| wc -l`，禁止 Read 整个目录 |
| 中间产物 | 一律写 `runs/<run_id>/01-recon-surface/`，不贴进对话 |
| 请求上限 | 单接口 ≤ 1 次；全 skill ≤ 300 次 |

## 执行路线图

| Phase | 做什么 | 产出 |
|---|---|---|
| 0 | 分类：SPA / MPA / API-only / 网关前置 | `mode.json` |
| 1 | 静态提取：OpenAPI 解析 + 路由表解析 + bundle 抓取 | `api_static.txt` `routes.txt` `js/` |
| 1b | 参数逆向：从 bundle 提取字段名 → 候选 | `param_candidates.json` |
| 2 | 鉴权三道门判定（匿名/登录/角色） | `auth_mode.json` |
| 3 | 差集：路由表 − 前端调用集合 = 影子接口 | `shadow_api.txt` |
| 4 | 合并去重 + 置信度标注 | `params_merged.json` `surface.json` |

## 产出表

| 文件 | Phase | 内容 |
|---|---|---|
| `js/`、`api_static.txt`、`routes.txt` | 1 | 静态 bundle 与路径 |
| `param_candidates.json` | 1b | 静态参数候选 |
| `auth_mode.json` | 2 | 三态鉴权判定 |
| `shadow_api.txt` | 3 | 影子接口 |
| `params_merged.json`、`surface.json` | 4 | 合并结果，直接喂 W2 |

## 附加资源

- `refs/static-harvest.md` —— 静态提取的判定与常见失败（待写）
- `refs/shadow-api.md` —— 路由表与前端调用如何对齐（待写）
- `refs/param-merge.md` —— 参数合并的置信度规则（待写）

---
