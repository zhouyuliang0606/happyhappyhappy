# PRD：纵向 Demo v1（对话式 Agent 工作台）

> 版本：v1.0 ｜ 日期：2026-12-12 ｜ 状态：原型可运行
>
> 关系：这是 `PRD.md` v1.10 的**第一条纵向切片**，不是完整平台规格。
> 目标：用一条端到端能力证明“只给 URL + scope，对话式 agent 能自动建面、主动验证、给出证据”。
>
> 关联：`PRD.md` §5.10 / §15.19 / §15.24、`docs/Agent运行时与工具.md`、`docs/原型走查清单.md`。
>
> **当前实现口径（2026-12-12）**：本 Demo 是**确定性检测引擎 + 模型编排**，不是模型自主扫。
> 模型只负责理解意图、调用白名单工具、解释结果；接口发现、control/attack、judge 三态、证据与覆盖账本全部由 Python 引擎完成。
> “Super Agent / 模型自主探索循环 / 多 Agent”是后续阶段，本文只描述目标形态，不代表已经实现。

---

## 0. 先把口径说清

你说的“对话式、参考 Super Agent 架构、要流程可视化”，本文按下面理解：

| 概念 | 本文口径 |
|---|---|
| **对话式** | 用户只和主 agent 说话；配置、计划、执行、结果、证据都在对话里出现。**不是**左侧五个菜单、右侧表单的后台。 |
| **Super Agent（目标架构）** | 目标形态是一个主 agent（orchestrator）负责理解目标、制定计划、调用工具、派临时子任务、汇总结果；过程可见、可中断、可追问。**当前 Demo 只实现“主 agent + 白名单工具 + 确定性引擎”，不实现多 Agent 和自主探索。** |
| **参考架构** | orchestrator 是唯一状态写者；任务以 intent / task 表达；事实、证据、finding 分开；图是状态的投影，不是另画一套。 |
| **流程可视化** | 同一事件流的第二视图：左边对话、右边执行图。图上的节点必须来自真实事件，不能预先画死。 |
| **纵向 Demo** | 一条用户可感知的闭环，不是把 43 张表、多 Agent、critic、记忆全做一遍。 |

**明确不是：**

- 不是“配置向导 → 任务列表 → 报告页”的五页控制台。
- 不是“聊天框 + 一张永远一样的 pipeline 图”。
- 不是把模型的思维链展示出来；只展示计划、动作、证据、判定。
- 不是红队 getshell / 横向 / 写操作。

---

## 1. 目标与非目标

### 1.1 目标

只给 `base_url + scope`，完成：

```text
对话提出目标
  → agent 给出计划
  → 自动建面（页面 / 链接 / 表单 / JS 中的接口）
  → 选一个标准做主动验证（v1 先做匿名未授权）
  → control / attack / truth
  → judge 三态
  → 证据 + 覆盖账本
  → 对话里出结论，右侧图同步亮起
```

### 1.2 非目标（v1 不做）

- 多 Agent 池、agent slot、claimed→observed、residual_unknown、critic。
- 43 张表全部落地；只落纵向需要的对象。
- 账号池 / IDOR / 垂直越权（需要 user_a/user_b/admin，放到 v2）。
- SPA 深度爬取、全站目录爆破、全量 payload 扫描。
- 写操作 / 利用链 / 后渗透 / 容器沙箱。
- 记忆 Wiki、复盘成长、通知渠道。

---

## 2. 用户故事与演示脚本

### 2.1 用户故事

> 我是开发者，刚把 staging 环境部署好。我只想给 agent 一个 URL，让它自己看看有哪些接口、有没有匿名就能读的业务数据，并告诉我证据在哪。我不想填八步表单，也不想看一屏 JSON。

### 2.2 演示脚本（本地靶场）

```text
用户：对 http://127.0.0.1:8000 做一次只读自检

agent：我准备做三步：
      1. 建面：抓首页、同源链接、表单和 JS 里的接口
      2. 验证：对发现的接口做匿名访问对照
      3. 判定：能证实的给证据，证不了的标待确认

[计划卡]  [开始执行]

（右侧图依次亮起）
目标 → 计划 → 建面 → /api/admin（发现）→ 匿名探测
     → control 401 / attack 200 + JSON → 判定 confirmed
     → 证据卡 → 报告卡

agent：发现 1 个确认问题：/api/admin 允许匿名读取业务数据。
       证据是 ev-004（control）和 ev-005（attack）。
       另有 3 个接口被 WAF 拦截，标为待确认。
```

---

## 3. 架构

### 3.1 运行时

```text
┌─────────────────────────────────────────────┐
│ Browser                                      │
│  左：会话列表                                │
│  中：对话流（文字 / 计划 / 工具 / 结论）      │
│  右：Agent 执行图（同一事件流投影）           │
└───────────────────┬─────────────────────────┘
                    │ SSE / REST
┌───────────────────▼─────────────────────────┐
│ Fastify API                                  │
│  run / event / finding / evidence 投影        │
│  LLM tool calling（可选）+ 确定性 fallback    │
└───────────────────┬─────────────────────────┘
                    │ spawn + JSONL
┌───────────────────▼─────────────────────────┐
│ Python core                                  │
│  surface → probe → judge → evidence → report │
└─────────────────────────────────────────────┘
```

### 3.2 Super Agent 主循环

```text
用户意图
  → orchestrator 理解目标 + scope
  → 产出 plan（可见）
  → 调工具 / 派临时任务
  → 观察结果
  → 更新 plan（增删任务、降级、停止）
  → judge
  → 对话汇报 + 图更新
```

v1 可以只有一个主 agent + 工具，不要求真的多进程子 agent；但**交互和数据形状要按 Super Agent 来设计**，后面加子 agent 不用重做 UI。

### 3.3 与参考架构的映射

|参考架构| v1 UI / 数据 |
|---|---|
| orchestrator | 对话主 agent；唯一状态写者 |
| intent | 图上的“任务”节点；用户目标或 agent 拆出的子任务 |
| fact | 建面得到的事实：endpoint / param / fingerprint |
| evidence | 请求 / 响应 / 哈希 / 角色 / 步骤 |
| finding | 三态结论 + 证据绑定 |
| exploration_edge | 图上的 `spawns / uses / produces / proves / covers` |
| judge | 确定性工具，不是 agent |

---

## 4. 对话式交互

### 4.1 布局

```text
┌──────────┬──────────────────────────────┬────────────────────┐
│ 会话      │ 对话流                        │ Agent 执行图        │
│          │                              │                    │
│ 新对话    │ 用户：对 xxx 做一次只读自检     │ 目标               │
│ 历史会话  │ agent：计划卡                 │  └ 计划            │
│          │ agent：工具卡（建面/探测）      │     ├ 建面         │
│          │ agent：结论卡 + 证据           │     │  └ endpoint  │
│          │ agent：报告卡                 │     ├ 探测         │
│          │                              │     └ 判定         │
│          │ [输入框]                      │  证据 / 报告        │
└──────────┴──────────────────────────────┴────────────────────┘
```

- 左侧是会话，不是功能导航。
- 中间是唯一主入口；所有操作都能用一句话完成。
- 右侧是执行图，不是设置面板；设置放模态框。
- 报告、证据、原始报文都从对话/图里点开，不另开“报告页”作为主入口。

### 4.2 消息类型

| 类型 | 内容 | 交互 |
|---|---|---|
| `text` | agent 的自然语言回复 | 可追问 |
| `plan` | 本次计划、步骤、预期产出 | 开始 / 调整 / 取消 |
| `tool` | 真实工具调用与结果摘要 | 展开参数/结果 |
| `run` | 一次 run 的状态与计数 | 停止 / 查看图 |
| `finding` | 一条结论（三态 + 严重度） | 查看证据 / 追问 |
| `coverage` | 建面/测试覆盖摘要 | 查看 skipped 原因 |
| `report` | 报告入口 | 打开 HTML / MD |
| `error` | 失败原因 + 下一步 | 重试 |

**硬规则：**

- 不把原始 JSON / payload / 工具名当正文；需要时折叠展示。
- agent 先说“我准备做什么”，再执行；计划变化要说明原因。
- 任何结论必须能点回证据；没有证据的结论只能标 `inconclusive`。
- 用户说“停”立即停；已产生的证据保留。
- 刷新页面能从 `Last-Event-ID` 恢复对话和图，不重复、不丢节点。

### 4.3 设置

- 模型配置、API Key、Base URL 放模态框，不占主界面。
- 默认无 Key 也能跑：确定性 fallback + 工具调用链不变。
- 模型 chip 只显示 provider / model / fallback，不显示 Key。

---

## 5. 流程可视化（重点）

### 5.1 它不是静态 pipeline

当前页面的右侧是：

```text
规划 → 基线 → 规则检查（9 条）→ 判定 → 报告
```

这是一张**固定流水线图**，节点在 run 前就画好了；它证明“流程长什么样”，但没有证明“agent 在做什么”。

v1 要改成：

```text
目标
  └─ 计划（agent 生成，可增删）
       ├─ 建面任务
       │    ├─ 抓首页（tool）
       │    ├─ 解析 JS（tool）
       │    └─ 发现 /api/admin（fact）
       ├─ 探测任务
       │    ├─ control 401（evidence）
       │    ├─ attack 200+JSON（evidence）
       │    └─ judge confirmed（decision）
       └─ 报告（report）
```

- **允许有固定泳道做背景**（目标 / 计划 / 执行 / 验证 / 产出），但节点必须由事件生成。
- 没发生的节点不显示；失败的节点显示失败原因，不画成“完成”。
- 被跳过的节点显示 `skipped + reason`。
- 计划变化时图要增删节点，而不是重画一张新图。

### 5.2 节点类型

| 节点 | 含义 | 来源事件 |
|---|---|---|
| `goal` | 用户目标 | `run.started` |
| `plan` | orchestrator 计划 | `plan.created` / `plan.updated` |
| `task` | 一个 intent / 子任务 | `task.started` / `task.done` |
| `tool` | 一次真实工具调用 | `tool.started` / `tool.done` |
| `fact` | 建面事实（endpoint/param） | `surface.node` |
| `evidence` | 一次请求/响应证据 | `probe.evidence` |
| `judge` | 一次判定 | `probe.verdict` |
| `finding` | 三态结论 | `finding.created` |
| `coverage` | 覆盖账本更新 | `coverage.updated` |
| `report` | 报告生成 | `report.ready` |
| `error` | 失败/阻塞 | `run.failed` / `task.blocked` |

### 5.3 边

```text
spawns    计划派生出任务
uses      任务使用工具
produces  工具/请求产生 fact 或 evidence
proves    evidence 支撑 finding
covers    finding/探针覆盖 endpoint
blocks    失败或阻塞影响下游
```

### 5.4 状态与颜色

| 状态 | 表现 |
|---|---|
| pending | 灰色空心 |
| running | 蓝色脉冲 + 已运行时间 |
| done | 绿色实心 |
| failed | 红色 + 原因 |
| skipped | 灰色虚线 + 原因 |
| blocked | 黄色 + 阻塞原因 |

### 5.5 图与对话是同一事件流

- 点图上的节点 → 中间对话滚到对应消息并高亮。
- 点对话里的工具卡/证据卡 → 右侧图高亮对应节点。
- 图上的节点详情只显示真实字段：工具、参数摘要、状态码、耗时、证据 ID；不编造“agent 想法”。
- 图可以缩放/折叠任务，但默认展开当前运行路径。

---

## 6. 纵向能力链

### 6.1 建面（v1 最小）

输入只有 `base_url + scope`：

1. 抓首页 HTML。
2. 解析同源 `<a href>`、`<form action>`、`<script src>`。
3. 从内联 JS / bundle 字符串提取 `/api/...`、`/v1/...`、`fetch(`、`axios` 等模式。
4. 生成 endpoint + param 清单；同源、去重、限量（默认 200 个 endpoint）。
5. 记录 `source`（html/js/form/sitemap/robots）和 `confidence`。

**不做：** 全站爆破、跨域爬取、登录后爬取、无限深爬。

> v1 的 scope 口径：**同源 + 只读 GET/HEAD**；不做路径 allow/deny 列表（留到 v2）。发现阶段只抓同源首页、脚本、robots、sitemap，不跟随外域链接。

### 6.2 验证（v1 只做匿名未授权）

对建面发现的 endpoint：

```text
baseline：随机不存在路径（已有）
control：不带凭据访问 endpoint
attack：重复 control（确认稳定性）
truth：用响应内容判断是否为业务数据（JSON 非空、非登录页、非静态 HTML）
```

判定：

- `401/403`、跳登录、明确“未登录/无权限” → `not_vuln`
- `200 + 非空 JSON` 且不是公开配置/展示数据 → `confirmed`（匿名可读）
- 被 WAF/429/大错误页/无法区分 → `inconclusive`
- 路径不存在（与 baseline 同模板）→ `not_vuln`

**v1 不要求账号池**；拿不到“登录后对照”时，证据里写清 `missing_identity`，不要把匿名可读硬说成越权。

**探测顺序**：优先探测 `/api`、`/rest`、`/graphql` 等 API 候选；如果一个 API 候选都没有，则对建面发现的 GET 页面做一次回退匿名探测，避免“整份报告 0 实测”。

**授权口径（自测模式）**：授权是操作者 / 项目级属性，不在每个 URL 上弹窗。当前 Demo 进入自测模式：操作者负责确认目标为自有或已授权；工具用**同源、GET/HEAD、预算、无写入**收缩范围。正式版把授权收进项目创建时的 scope / 授权台账，仍然不做逐目标拦截。模型不参与授权裁决，授权后直接启动确定性 `scan_target`。

### 6.3 判定与证据

- judge 是确定性工具：硬排除 → 证据对比 → 三态。
- 模型不参与 judge，也不选择接口/参数/payload；它只调用 `scan_target` 等白名单工具并读取结果摘要。
- 每条 finding 至少绑定 control + attack 两份 evidence；`confirmed` 必须有可复现请求。
- evidence 记录：method/url/status/headers/hash/body_preview/完整 body 路径/角色/步骤。
- coverage 记录：`tested / skipped / missing + reason`。

> “模型看 surface 事实 → 选下一个 intent → 引擎执行”的自主循环是下一阶段，不在当前 Demo 的验收内。

### 6.4 报告

- 对话里先给结论卡，再给报告入口。
- 报告包含：结论、证据、复现步骤、覆盖账本、未测原因。
- 不把 `skipped` 写成 `not_vuln`。

---

## 7. 最小数据与事件契约

### 7.1 对象

v1 只要求这几个对象（可先 JSON / 内存，后落 SQLite）：

```text
run
surface_endpoint   // 或 exploration_node(kind=fact)
probe
evidence
finding
coverage
event
```

不需要先落 43 张表；但字段口径要能映射到 `PRD.md` §8 的 `run / probe / evidence / finding / coverage / exploration_node`。

### 7.2 事件

```text
run.started
plan.created / plan.updated
surface.started / surface.node / surface.done
task.started / task.done / task.blocked
tool.started / tool.done
probe.started / probe.evidence / probe.verdict
finding.created
coverage.updated
report.ready
run.done / run.failed / run.aborted
```

- 所有事件带 `seq / ts / run_id / type / payload`。
- SSE 用 `Last-Event-ID` 重放。
- 图只消费事件，不自己猜状态。

### 7.3 工具

v1 只需要：

| 工具 | 用途 |
|---|---|
| `surface_build` | 抓首页 / 链接 / 表单 / JS，产出 endpoint |
| `http_request` | 发 GET/HEAD，记录证据 |
| `judge` | 确定性判定（内部，不暴露给模型） |
| `report` | 生成 HTML/MD |
| `run_status` / `stop` | 查询与停止 |

现有 9 条规则保留为 `safe` 档和回归集，不删。

---

## 8. 当前前端的偏差与修正

| 现状 | 问题 | v1 修正 |
|---|---|---|
| 三栏布局 | 布局本身对，保留 | 左会话 / 中对话 / 右执行图 |
| 右侧“Agent 工作流” | 画的是固定 pipeline：规划→基线→9 条规则→判定→报告 | 改成事件驱动的 Agent 执行图；节点来自 `plan / task / tool / evidence / judge` |
| 底部文案“当前是确定性编排；LLM planner / 多 Agent 尚未接入” | 直接告诉用户“这不是 Super Agent” | 去掉；改成“本图来自本次 run 的真实事件” |
| 聊天消息 | 已有文字/工具卡/运行卡/结论卡，方向对 | 增加计划卡、证据卡、覆盖卡；工具名折叠 |
| 设置 | 模态框，正确 | 保留，不占主界面 |
| 9 条规则 | 作为 fallback / 回归集，正确 | 保留，不作为 v1 主能力 |

**一句话：前端不是要重做布局，而是要把右侧从“流程图”改成“执行图”，把中间从“聊天 + 工具卡”补成“计划 → 执行 → 证据 → 判定”的完整叙事。**

---

## 9. 验收

> 实现状态（2026-12-12）：以下 12 项已在本地靶场实测通过。核心实现见 `core/surface.py`、`core/run.py --mode vertical`、`packages/api/src/runner.ts`、`packages/api/public/app.js`；实测记录：发现 17 个 endpoint，实测 8 个，2 confirmed / 3 inconclusive / 3 not_vuln，9 个跳过。

- [x] 只输入 URL + scope，不填接口路径，能启动 v1 纵向。
- [x] 对话里先出现计划卡，再出现建面/探测工具卡。
- [x] 自动发现 ≥10 个 endpoint/param（本地靶场实测 17 个）。
- [x] 对至少 1 个 endpoint 完成 control / attack / truth（实测 8 个，每个两份证据）。
- [x] 产出 `confirmed` 或 `inconclusive`，每条绑定 evidence。
- [x] 覆盖账本写清 `tested / skipped / reason`；不把没测写成 `not_vuln`。
- [x] 右侧图在 run 过程中按事件增量出现；失败/跳过节点有原因。
- [x] 点图节点能定位对话消息；点证据卡能高亮图节点。
- [x] 刷新页面后对话和图从 `Last-Event-ID` 恢复，不重复、不丢。
- [x] 无 Key 时 fallback 仍能完成同样的纵向；有 Key 时模型只调白名单工具。
- [x] 全程只发 GET/HEAD；没有 shell / 写操作 / 利用链。
- [x] 现有 9 条规则仍可作为 `safe` 档独立运行。

---

## 10. 实施顺序

| 阶段 | 交付 | 不做什么 |
|---|---|---|
| W1 | 事件模型 + 执行图投影 + 计划卡/工具卡/证据卡 | 不改现有 9 条规则 |
| W2 | 建面：首页/链接/表单/JS 提取 endpoint | 不做全站爆破 |
| W3 | 匿名未授权 probe + judge + evidence | 不做 IDOR/账号池 |
| W4 | coverage + 报告 + 刷新恢复 | 不做多 Agent |
| 之后 | agent slot / claimed→observed / critic / 记忆 | 按 `PRD.md` v1.10 逐步接 |

---

## 11. 明确不做

- 五页控制台式导航（配置/任务/报告/仲裁/成长）。
- 静态 pipeline 冒充 Agent 执行图。
- 展示模型思维链。
- 43 张表一次性落地。
- 多 Agent、critic、记忆、复盘、通知。
- 写操作、getshell、横向、持久化。
