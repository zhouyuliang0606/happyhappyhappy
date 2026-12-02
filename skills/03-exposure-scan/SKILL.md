# 03 · exposure-scan（暴露面）

> 找不该暴露的东西：.git、.env、备份、Swagger、Actuator。命中率最高、风险最低的一类。
>
> 属于 preflight 平台。规则库在 `rules/`，证据落 `runs/<run_id>/`。

## 边界与禁止（Agent 必读 · 违反即越界）

### 任务边界

- 只 `GET`，路径来自固定清单 + 已知站点路径后缀
- 每个已知路径的后缀变体 ≤ 5 个
- 命中后必须验证 body 形态，不能只看 200

### 流程硬禁止

- 禁止全站目录爆破（那是 `surface-burst` 的事）
- 禁止下载大文件（`Content-Length > 5MB` 立即停止并只记头）
- 禁止对 `/.git/objects/` 递归拉取

## 两层模型 + 运行模式

| 模式 | 输入 | 面从哪来 |
|---|---|---|
| `greybox` | URL + OpenAPI + 2 账号 | 规范解析 + 路由表差集 |
| `blackbox` | 只有 URL | 爬 + bundle 提取 + 有限枚举 |

默认 `greybox`。`blackbox` 下本 skill 的所有"推断类"结论必须标 `inferred`。

## 完成定义

- [ ] 5 类暴露面全部跑过（git/env/backup/swagger/actuator）
- [ ] 每个命中都有 body 形态证据（不是只有状态码）
- [ ] 误报已排除（SPA 回 index.html 的情况）
- [ ] 命中项已挂对应 rule id

## 脚本与门禁

| 门禁 | 何时 | 做什么 |
|---|---|---|
| G1 输入门 | 开跑前 | 校验 scope 台账 + 前置条件（见本节末） |
| G2 面门 | 本 skill 结束 | 产出非空、无 source 的已标 `inferred`、口径一致 |

前置条件：known paths（至少首页）；scope 台账

## 工具与输出约束

| 约束 | 说明 |
|---|---|
| 大文件 | >100KB 的 `index-*.js` **禁止** Read/grep 进上下文，用脚本批处理 |
| grep 输出 | 必须 `\| head -20`，对话只保留 path 摘要 |
| 校验 | 用 `wc -l` / `ls \| wc -l`，禁止 Read 整个目录 |
| 中间产物 | 一律写 `runs/<run_id>/03-exposure-scan/`，不贴进对话 |
| 请求上限 | 单接口 ≤ 15 次；全 skill ≤ 60 次 |

## 执行路线图

| Phase | 做什么 | 产出 |
|---|---|---|
| 0 | 定基线：随便取一个不存在路径，记录"404 长什么样" | `baseline_404.json` |
| 1 | `.git` 探测：HEAD → config → 判定 | `git.json` |
| 2 | `.env` 族探测（5 个文件名） | `env.json` |
| 3 | 备份后缀探测（对已知路径） | `backup.json` |
| 4 | 文档/管理端点探测（swagger/actuator/druid） | `docs.json` |
| 5 | 汇总 + 按 rule 归类 | `hits.json` |

## 产出表

| 文件 | 内容 |
|---|---|
| `baseline_404.json` | 误报基线，所有判定都对比它 |
| `git.json` `env.json` `backup.json` `docs.json` | 分类命中 |
| `hits.json` | 汇总，字段对齐 finding |

## 附加资源

- `refs/false-positive-404.md` —— 200 但非命中的识别（待写）
- `refs/path-wordlist.md` —— 固定清单（自带，不要外扩）

---
