# ARTEX（RuoJi6 开源版）的人工干预设计

> 来源：`https://github.com/RuoJi6/ARTEX` —— 原始仓库开发者的继续维护版，**含完整 Go 源码 + 测试**。
> 相比 0.4.8 二进制版，多了一整套"人可以在哪插手"的机制。
> 这份文档只记干预点，不记漏洞打法。

---

## 一、七个干预层次

| 层 | 干预什么 | 实现文件 | 粒度 |
|---|---|---|---|
| **① 约束** | 允许/禁止哪些操作 | `agent/constraints.go` + `db/constraints.go` | 任务级，注入 prompt |
| **② 任务** | 暂停 / 恢复 / 停止 | `server/task_control.go` | 整个 task |
| **③ 意图** | 暂停 / 恢复 / 停止 / 重试 | `server/task_control.go` `applyIntentControl` | 单个 intent |
| **④ Worker** | 向暂停的 Worker 插话 | `server/intent_intervention.go` | 单条消息 |
| **⑤ 批量** | 一次控制多个任务 | `controlTasksBatch`（上限 100） | 批量 |
| **⑥ 工具** | 运行时开关（如流量绑定） | `agent/finding_workflow.go` | 特性级 |
| **⑦ 案例** | 人工评审漏洞案例 | `server/finding_case_reviews.go` | 单条 finding |

---

## 二、约束层：优先级高于 agent 的自主扩展

```go
// agent/constraints.go
// constraintBlock renders this task's operation constraints (task_constraints) as a
// high-priority block appended to the planner/worker system prompt.
// The framing deliberately puts these ABOVE the exploration/expansion heuristics
// so a declared boundary wins the tug-of-war against "chase another entry surface".
func constraintBlock(ts *db.ExplorationStore) string
```

**数据模型**：`task_constraints` 表，`kind` 为 `allow` 或 `deny`，`text` 是自然语言描述。

**渲染方式**：拼成一段，追加到 planner/worker 的 system prompt 末尾：

```
【本次任务的操作约束（最高优先级）】
允许的操作：
- 只能测试 example.com 的 GET 接口
禁止的操作：
- 不允许任何写操作
- 不允许测试 /api/pay/*

如果约束之外的目标/端口/服务，即使看起来有权限或像在范围内，
也必须标为 out-of-scope，不得作为新的探索入口继续执行。
```

**关键设计**：注释明确说把约束放在"探索/扩展启发式"**之上**——因为 agent 天然倾向"再追一个入口面"，约束必须赢过这个冲动。

**对我们的价值**：★★★ 这正是我们把 `scope.deny_paths` / `write_deny` 注入 prompt 的正确方式——不是只在代码里拦，而是让 agent 一开始就知道边界。

---

## 三、任务/意图控制：暂停有原因，恢复有模式

```go
func (s *Server) controlTasksBatch(w http.ResponseWriter, r *http.Request)
const maxBatchControlIDs = 100

func (s *Server) applyTaskControl(t *Task, action string) (taskControlResult, error)
func (s *Server) applyTaskControlWithCause(t *Task, action string, pauseCause error) (taskControlResult, error)
func (s *Server) applyIntentControl(ctx, t, iid int64, action, reason, mode string) (intentControlResult, error)

// resumeAdmissionMode — 恢复时的准入模式
func (s *Server) resumeAdmissionMode(t *Task) string
```

**三个设计点值得抄：**

**① 暂停带 cause（原因）**

```go
applyTaskControlWithCause(t, "pause", pauseCause error)
```

不是简单的 `paused: true`，而是记下"为什么暂停"——schedule 触发、proxy 触发、批量控制触发。**恢复时要看 cause 决定怎么恢复**，否则会把"proxy 自动暂停"误当成"用户主动暂停"。

**② 意图级控制，不只是任务级**

```go
applyIntentControl(ctx, t, iid, action, reason, mode)
```

可以在**整个任务继续跑**的情况下，单独暂停/重试某一个 intent。三参数设计：
- `action`：pause / resume / stop / retry
- `reason`：为什么
- `mode`：怎么恢复（准入模式）

**③ 终态任务可重开，但有条件**

```go
// resumeOrReopenTask resumes a paused task or reopens a terminal
// (done/failed/timeout) task in place when it still has open goals or open
// intents to execute. Unlike applyTaskControl("resume"), which stays strictly
// paused-only for schedule/proxy/batch control callers, this is the explicit
// operator/agent reopen path.
func (s *Server) resumeOrReopenTask(t *Task, cause error) (taskControlResult, error)
```

**两条路径分开**：
- `applyTaskControl("resume")` —— 严格只对 paused 生效（给调度器/代理调）
- `resumeOrReopenTask` —— 显式的人工/agent 重开，**允许重开 done/failed/timeout，前提是还有未完成的 goal 或 intent**

**这个区分很关键**：自动路径不能碰终态任务，人工路径可以，但要有"未完成工作"这个前提。

---

## 四、Worker 插话：池满也能发

```go
// server/intent_intervention.go
// sendWorkerMessage continues a paused Worker intent with a human-authored message.
// The message is injected as the next turn's input through the same
// resume-from-transcript path the worker uses on a normal resume (ExecuteWithMessage),
// so this reuses the existing pause/resume machinery rather than a bespoke protocol.
// The run happens in a dedicated goroutine outside the worker pool (runDetachedIntent),
// so the message is picked up immediately even when every pool slot is busy.
// In-memory only: a process restart re-runs the intent from its transcript
// without the message, which is acceptable for this rare interrupt-then-continue action.
func (s *Server) sendWorkerMessage(w http.ResponseWriter, r *http.Request)
```

**三个亮点：**

| 设计 | 好处 |
|---|---|
| 复用 `ExecuteWithMessage` 的暂停/恢复路径 | 不发明新协议，减少状态机分支 |
| `runDetachedIntent` 在独立 goroutine | **worker 池满时也能立刻插话** |
| 只用内存，重启即丢 | 承认这是罕见操作，不为它加持久化复杂度 |

**状态检查非常严格**（每条都有中文错误信息）：

```
任务正在删除，无法向 Worker 发送消息
任务已暂停，请先恢复任务再向 Worker 发送消息
排队中的任务无法向 Worker 发送消息
终态任务无法向 Worker 发送消息
任务正在收尾，无法向 Worker 发送消息
继承意图为只读，不能发送 Worker 消息      ← 只读继承，不能干预
已暂停的 Worker 才可以发送消息，请先暂停
消息不能为空 / 不能超过 4000 个字符
request_id 必须是 1-128 位字母数字 - _ . :
```

**注意"继承意图为只读"这条**：跨任务继承来的 intent 不允许干预——防止通过继承的 intent 反向影响原任务。

---

## 五、工具层：开关要在两个时机都查

```go
// agent/finding_workflow.go
// The server supplies the persisted setting. A missing setting/host is off.
// Consulted at assembly and again on writes so an already-running session
// cannot keep binding after the user switches the feature off.
var FindingTrafficBindingEnabled func() bool
```

**"装配时查一次，写入时再查一次"** —— 用户在设置里关掉特性后，**已经在跑的 session 也不能继续使用**。

**这个模式值得抄**：任何"运行时开关"如果只在启动时读一次，就变成"重启才生效"。要做到"立即生效"，必须写路径二次校验。

---

## 六、批量控制

```go
const maxBatchControlIDs = 100

// normalizeBatchTaskIDs trims, canonicalizes and de-duplicates the ids of one
// batch request while preserving the caller's order.
// Shared by every batch endpoint so they agree on what counts as a duplicate.
func normalizeBatchTaskIDs(raw []string) []parsedTaskID

// parsedTaskID carries one requested batch id together with whether it parsed.
// Invalid ids are kept rather than dropped so the response can name them.
type parsedTaskID struct
```

**两个细节：**
- 上限 100，防止一次控制过多
- **非法 ID 保留在响应里而不是丢弃** —— 调用方能知道哪个 ID 有问题

---

## 七、其他新增能力（非干预类，但相关）

从文件清单看，RuoJi6 版比 0.4.8 多了：

| 能力 | 文件 | 说明 |
|---|---|---|
| **MCP 服务端** | `server/mcp_server*.go`、`mcpdiscover.go`、`mcpstdio.go` | 它自己成了 MCP server，外部 agent 能调它 |
| **重放器** | `server/repeater.go` | 类 Burp Repeater |
| **编排** | `server/orchestration.go` | 多任务编排 |
| **定时/触发** | `scheduler.go`、`calendar_schedule.go`、`db/schedules.go`、`db/triggers.go` | 周期任务 |
| **任务模板** | `db/task_templates.go` | 预设配置 |
| **代理池自动恢复** | `proxy_pool.go`、`proxy_autoresume.go` | — |
| **scopesentry 同步** | `sync_scopesentry.go` | 外部 scope 源 |
| **skill 打包上传** | `skill_zip.go` | 用户可传 skill |
| **系统备份** | `system_backup.go`、`system_metrics*.go` | — |
| **意图准入** | `db/intent_admission.go` | intent 创建前的准入检查 |

---

## 八、对 PRD §5.7（人工仲裁）的三条修正

### ① 仲裁粒度应该可落到"单条 finding"，不是整个 run

ARTEX 有 `applyIntentControl(action, reason, mode)` —— 任务继续跑，单独处理一个 intent。

**我们现在的仲裁队列是整个 run 停下来等人。** 改成：

```
run 继续跑其他检查
  → 这一条进仲裁队列（状态 pending_arbitration）
  → 人裁决后写回，不阻塞其他检查
```

**只有 G4（出报告）才要求队列清空**，不是每个仲裁都阻塞。

### ② 暂停要带 cause

现在 `arbitration.trigger` 记了"为什么进队列"（五条触发之一），但没有"谁暂停的"。

**补一个 `paused_by`**：

```
paused_by: rule_conflict | llm_low_confidence | human_review | auto_threshold
```

因为"自动阈值触发的暂停"和"人主动暂停的"恢复策略不同——前者可以自动恢复，后者必须等人操作。

### ③ 约束注入应该学它的位置和措辞

我们的 `scope.deny_paths` 现在只在代码里拦（G3 门禁）。应该**同时注入到 prompt**，而且放在"探索启发式之上"：

```
【本次任务的操作约束（最高优先级）】
禁止的操作：
- /api/pay/* 任何方法
- 任何写操作（POST/PUT/DELETE）
如果发现约束之外的目标，标为 out-of-scope，不要继续探索。
```

**只靠代码拦 vs 让它一开始就知道** —— 后者能让 agent 主动避开，省掉被拒后重试的浪费。

---

## 九、和我们设计的本质区别（别混）

| | ARTEX 的干预 | 我们的仲裁 |
|---|---|---|
| 干预对象 | **agent 干什么**（任务/意图/worker） | **结论对不对**（finding 判定） |
| 触发时机 | 执行中 | 判定后 |
| 人的角色 | 指挥者（要不要继续挖这个方向） | 裁判（这个结论成不成立） |
| 状态 | task/intent 的 paused/running | finding 的 pending_arbitration |

**两者可以叠加**，但不要合并成一个队列——一个是"控流程"，一个是"定真假"。

---

## 十、一句话

**RuoJi6 版把"人能在哪插手"做成了七层：约束（注入 prompt）、任务、意图、Worker 插话、批量、工具开关、案例评审。** 最值得抄的三条：**约束要注入 prompt 而不是只靠代码拦**、**暂停要带 cause**、**运行时开关要在写路径二次校验**。但我们干预的是"结论真假"，它干预的是"要不要继续挖"，别混成一层。
