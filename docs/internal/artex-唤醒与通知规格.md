# 唤醒与通知：可抄规格（补 P0 缺件）

> 来源：`db/triggers.go` / `server/triggers.go` / `schema.sql` 的 `notification_*`。
> 这两块之前漏了：**心跳唤醒是 3 天任务的 P0 缺件**，没有它 planner 被叫不醒。

---

## 一、心跳唤醒（P0）：六个触发条件

### 表结构

```go
type AgentTrigger struct {
    id, agent_key, enabled,
    interval_sec,           // ① 定时触发间隔（秒），0 = 不用定时
    on_finding,             // ② 有漏洞上报
    on_goal_met,            // ③ 目标达成
    on_task_timeout,        // ④ 任务超时
    on_tool_call,           // ⑤ 调用了某工具（可用 tool_names 过滤）
    on_task_create,         // ⑥ 任务创建
    // 每个条件可配独立消息（拼进 prompt）
    interval_message, finding_message, goal_message,
    task_timeout_message, tool_call_message, task_create_message,
    tool_names,             // on_tool_call 的过滤器
    last_fire,              // 上次触发时间
}
```

### 六个条件覆盖什么

| 条件 | 什么时候用 |
|---|---|
| `interval_sec` | **心跳巡检**：每 N 分钟叫醒 planner 看一遍（3 天任务的核心） |
| `on_finding` | 一出洞就叫醒（可能要立刻调整方向） |
| `on_goal_met` | 目标达成时收尾 |
| `on_task_timeout` | 时间到，触发收尾 |
| `on_tool_call` | 调了某个工具就叫醒（如 `bash` 里跑了 `nuclei` 后） |
| `on_task_create` | 任务创建时初始化 |

### 校验：至少开一个条件

```go
if req.IntervalSec == 0 && !req.OnFinding && !req.OnGoalMet &&
   !req.OnTaskTimeout && !req.OnToolCall && !req.OnTaskCreate {
    return "至少要有一个触发条件"
}
```

**六个全关 = 配置无意义**，所以直接拒。

---

## 二、事件数据结构（唤醒时传给谁、传什么）

```go
type TaskEvent struct {
    NodeID, TaskID, TaskDesc, TaskGoal,
    Summary,              // finding summary / goal text
    VulnClass, Severity,  // ★ finding 专属
    Tool, ToolInput, ToolOutput, ToolIsErr,  // ★ tool-call 专属
}
```

**两类事件共用一张结构**——finding 事件带 vulnclass/severity，tool-call 事件带 tool/tool_input/tool_output。

---

## 三、防重复触发：单调水位线

```go
// NewFindingsSince returns findings with node id > lastID across all live tasks,
// ordered by id (monotonic watermark → no double-fire).
func (d *DB) NewFindingsSince(lastID int64) ([]TaskEvent, error) {
    SELECT n.id, t.id, t.description, t.goal, n.payload
    FROM exploration_nodes n JOIN tasks t ON t.exploration_id = n.exploration_id
    WHERE n.kind='finding' AND n.id > $1 AND t.deleted_at IS NULL
    ORDER BY n.id
}
```

**关键：用自增 `node.id` 当水位线，不用时间戳。**

| 用时间戳 | 用 ID 水位线 |
|---|---|
| 同一秒的两个事件可能漏一个 | ✅ 严格递增，不漏 |
| 时钟回拨会重复触发 | ✅ 不受时钟影响 |
| 需要额外去重表 | ✅ 一个 `last_fire` 或内存变量就够 |

**这个设计直接抄，一行 SQL 解决。**

---

## 四、三态开场白（对应六个条件）

planner prompt 的开场白分三种，和触发来源对应：

| 触发来源 | 开场白 |
|---|---|
| worker 完成 / finding 上报（triggers 非空） | 「刚有具体变动（见下面的【本次触发本轮的实际变动】），据此规划下一步」 |
| 心跳到点（triggers 空） | 「本轮是定时巡检，图不一定有新变动。顺带复查在跑意图：长时间无进展或跑偏的用 steer_work 纠偏、方向整个错的用 kill_work 止损」 |
| 心跳 + **无任何 open/running 意图** | 「探索已停摆。你**必须**在本轮产出一个新意图（不得产 0 意图）」 |

**第三种是关键**：没有它，3 天任务中途所有 worker 都会停，而 planner 还在“巡检”空转。

---

## 五、终止原因（P1）：枚举 + hint

`terminalReasonLabel` 只是把枚举转字符串（`context_canceled` 等），真正的枚举在私有 `harness.TerminalReason`。

但从 prompt 和 CHANGELOG 能推断出至少这几种：

```python
TERMINAL_REASONS = {
    "max_turns":        ("步数耗尽", "本轮预算用完，已把想清楚的落地；下次唤醒继续"),
    "timeout":          ("时间到", "任务超时，已收尾；如需继续请重开"),
    "no_progress":      ("无成果止损", "连续 N 次无新发现，已自动停；建议换方向或换目标"),
    "context_limit":    ("上下文满", "已压缩归档，可从归档回读"),
    "paused":           ("用户暂停", "恢复后从断点继续，已完成的不重跑"),
    "killed":           ("用户叫停", "已停止，产出保留"),
    "goal_met":         ("目标达成", "所有目标已 prove，任务完成"),
    "aborted_streaming":("流中断", "网络或模型异常，请检查后重试"),
    "aborted_tools":    ("工具中断", "工具执行异常，见日志"),
}
```

**每个原因配一句 hint（告诉用户下一步怎么办）**，这个设计要抄——报告里“为什么停”比“停了”有用得多。

---

## 六、通知（P1）：六渠道 + 两种推送时机

### 表结构

```sql
notification_channels(
  id, name, kind, enabled,
  config JSONB,          -- 六种渠道字段差异极大，统一 JSONB + 按 kind 严格校验
  mode TEXT DEFAULT 'realtime',   -- ★ realtime 命中即推 / digest 汇总成一条
  -- 过滤条件（字段全可选，缺省=不过滤）
  ...
)
```

### 六种渠道的配置字段

| kind | config |
|---|---|
| `dingtalk` | `{webhook, secret}` |
| `feishu` | `{webhook, secret}` |
| `wecom` | `{webhook}` |
| `webhook` | `{url, method, content_type, headers{}, body_template}` |
| `telegram` | `{bot_token, chat_id, base_url}` |
| `email` | `{host, port, username, password, from, to[], tls}` |

**为什么用 JSONB 而不是每渠道一堆列**（原文）：

> 六种渠道字段差异极大，统一 JSONB + Go 侧按 kind 严格校验，避免为每渠道加一堆 NULL 列

### 两种推送时机

| mode | 行为 | 适用 |
|---|---|---|
| `realtime` | 命中即推 | 3 天盯盘，出洞立刻知道 |
| `digest` | 进批次，按全局周期汇总成一条 | 高频噪音类（如低危配置问题） |

**这个区分很实用**：高危走 realtime，低危走 digest，否则会被自己刷屏。

---

## 七、我们该写多少

| 组件 | 行数 | 优先级 | 说明 |
|---|---:|---|---|
| 心跳唤醒（触发条件 + 水位线 + 三态开场白） | 80 | **P0** | 缺它 3 天任务跑完一个 intent 就停 |
| 终止原因 + hint | 40 | P1 | 报告里“为什么停” |
| 通知（先只做 webhook + realtime） | 50 | P1 | 表按六渠道设计，代码先实现一个 |
| 通知（digest 汇总） | 30 | P2 | 有噪音了再加 |

**P0 那个 80 行是所有 P0 里性价比最高的**——它决定 planner 会不会被叫醒。

---

## 八、一句话

**心跳唤醒 = 六个触发条件 + 单调水位线防重复 + 三态开场白，80 行，是 3 天任务的 P0 刚需。** 通知这块，表按六渠道设计（JSONB config），但代码先只做 `webhook + realtime`（50 行），等真被刷屏了再加 digest 汇总。

**终止原因那条要抄的是“每个原因配一句 hint”**——报告里“为什么停、下一步怎么办”比“停了”有用得多。
