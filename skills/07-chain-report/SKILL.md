# 07 · chain-report（链推演 + 报告）

> 把单点 finding 连成链、重新定级、出两份产物：给人看的报告、给 CI 的 JSON。
>
> 属于 preflight 平台。规则库在 `rules/`，证据落 `runs/<run_id>/`。

## 边界与禁止（Agent 必读 · 违反即越界）

### 任务边界

- 链推演是**纯计算**：只在已有 finding 上找路径，不发新请求
- 锚点验证最多 5 条链，每条 1–2 个请求
- 报告里每条结论必须指到 `evidence_id`

### 流程硬禁止

- 禁止为了"让链成立"去补发攻击性请求
- 禁止输出没有 evidence 的 confirmed
- 禁止把 inconclusive 混进 Critical 计数
- 禁止在报告里贴未脱敏的 Cookie/Token/手机号

## 两层模型 + 运行模式

| 模式 | 输入 | 面从哪来 |
|---|---|---|
| `greybox` | URL + OpenAPI + 2 账号 | 规范解析 + 路由表差集 |
| `blackbox` | 只有 URL | 爬 + bundle 提取 + 有限枚举 |

默认 `greybox`。`blackbox` 下本 skill 的所有"推断类"结论必须标 `inferred`。

## 完成定义

- [ ] 关系边已入库（source=llm/human 可区分）
- [ ] 链已按 `severity_after` 排序
- [ ] top 5 链各有一个锚点验证结果
- [ ] 报告 md + CI json 都已生成
- [ ] 覆盖率账本已对账（selfcheck）

## 脚本与门禁

| 门禁 | 何时 | 做什么 |
|---|---|---|
| G1 输入门 | 开跑前 | 校验 scope 台账 + 前置条件（见本节末） |
| G2 面门 | 本 skill 结束 | 产出非空、无 source 的已标 `inferred`、口径一致 |

前置条件：W2 已产出 finding + evidence

## 工具与输出约束

| 约束 | 说明 |
|---|---|
| 大文件 | >100KB 的 `index-*.js` **禁止** Read/grep 进上下文，用脚本批处理 |
| grep 输出 | 必须 `\| head -20`，对话只保留 path 摘要 |
| 校验 | 用 `wc -l` / `ls \| wc -l`，禁止 Read 整个目录 |
| 中间产物 | 一律写 `runs/<run_id>/07-chain-report/`，不贴进对话 |
| 请求上限 | 单接口 ≤ 2 次；全 skill ≤ 10 次 |

## 执行路线图

| Phase | 做什么 | 产出 |
|---|---|---|
| 0 | 读 findings + evidence，构图 | `graph.json` |
| 1 | 生成候选关系边（LLM 出候选，规则过滤） | `edges_candidate.json` |
| 2 | 图上枚举路径 → 候选链 | `chains.json` |
| 3 | 链式定级（证据 × 影响面 × 可达性） | `chains_scored.json` |
| 4 | 锚点抽样验证（top 5） | `anchors.json` |
| 5 | 出报告 | `report.md` `findings.json` `coverage.json` |

## 产出表

| 文件 | 内容 |
|---|---|
| `graph.json` | 资产-接口-凭据的关系图 |
| `edges_candidate.json` | 候选边（含 reason） |
| `chains_scored.json` | 排序后的链 |
| `anchors.json` | 锚点验证结果 |
| `report.md` / `findings.json` / `coverage.json` | 三份交付 |

## 附加资源

- `refs/relation-types.md` —— 四种关系边的判定标准（待写）
- `refs/scoring.md` —— 三系数定级公式的取值（待写）
- `refs/report-format.md` —— 报告结构（待写）

---
