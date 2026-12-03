# ARTEX 的 AI 架构：记忆与上下文管理

> 从二进制符号表 + 字符串还原（`norma/noa` 约 140 个符号、`norma/compaction` 20 个、`agent/compaction.go`）。
> **这是 ARTEX 最值得抄的部分** —— 比它的工具集和 prompt 都值钱。

---

## 一、核心思路：无损压缩，不是丢弃

大多数 agent 的上下文管理是"扔掉旧消息"。ARTEX 不是：

> **Nothing is ever lost.**
> The summary that lands in context ends with a tag carrying the path.
> To recover original text, read that path with the Read tool.
> Never ask the user to re-paste.

压缩做的事是：
```
原始消息  →  摘要进上下文  +  原文归档到磁盘  +  标签带路径
```

模型需要细节时，**自己去读那个归档文件**。

---

## 二、三层记忆结构

```
L1 原始消息      m00012 - m00160        （归档在文件里）
     ↓ Tier 1 压缩
L2 蒸馏摘要      DISTILLATION           "只含决策和结果"
     ↓ Tier 2 压缩
L3 超压缩        ULTRA-CONDENSATION     "裸事实"
```

**Tier 3 的 prompt 原文：**
> You are compressing distilled summaries (Tier 2) into ultra-condensed facts (Tier 3).
> The distilled summaries already contain only decisions and outcomes.
> Your job is to reduce them to bare factual statements.

关键：**Tier 2/3 的归档不含原始消息**，只含上一级的摘要。要还原原文得逐级回溯。

---

## 三、归档标签（这是精髓）

上下文里的摘要长这样：

```xml
<noa-archive block="b6" tier="2" range="m0012-m0160" path="/abs/archives/b6_xxx.md"/>
```

| 字段 | 含义 |
|---|---|
| `block` | 块 ID（`AllocateBlockID` 分配，可反解出 summary ID） |
| `tier` | 压缩级别 |
| `range` | 覆盖的原始消息区间 `m00012-m00160` |
| `path` | 归档文件的绝对路径 |

配套工具：`ParseBlockID` / `BlockIDFromSummaryID` / `IndexToRef` / `RefToIndex` —— 块 ID 和消息索引可互相映射。

---

## 四、压缩管线（pipeline nodes）

不是一次压缩，是一条管道：

| 节点 | 作用 |
|---|---|
| `sizingNodes` | 计算每条消息/块的大小 |
| `syncBlocksNode` | 同步块状态（哪些还活跃） |
| `nudgeInjectNode` | **注入提示**（让模型自己决定压缩什么） |
| `pruneNode` | 修剪已压缩的块 |
| `hideCompressCallsNode` | **隐藏压缩调用**（不污染对话） |
| `emergencyTruncateNode` | 紧急截断（最后手段） |

每个 node 有 `Enabled()` / `Name()` / `Run()`，可插拔。

---

## 五、必须成对，不能拆（这条最容易踩坑）

```
AdjustBoundariesForToolPairs        工具调用 + 工具结果 必须成对
AdjustBoundariesForReasoningPairs   推理块 + 后续动作 必须成对
AdjustBoundariesForReasoningPairs
stripOrphanedToolCalls              清理孤立的 tool_call
stripOrphanedToolResults            清理孤立的 tool_result
stripOrphanedReasoning              清理孤立的 reasoning
keepReasoningForVisibleTurns        可见轮次保留推理
keepCompressPairsWhole              压缩对保持完整
```

**为什么重要**：LLM API 要求 `tool_call` 和 `tool_result` 必须成对出现，压缩时拆开会导致 400 报错。这是实战踩出来的。

---

## 六、保护机制

| 机制 | 符号 | 作用 |
|---|---|---|
| 保护引用 | `ComputeProtectedRefs` / `IsMessageProtected` | 某些消息永不压缩（系统提示、关键上下文） |
| 大小门槛 | `checkSizeGate` / `minPressureBenefit` | 压缩收益太小就不压（避免无意义开销） |
| 大输出截断 | `TruncateLargeToolOutputs` / `truncateBody` | 单条工具输出超限先截断 |
| 紧急截断 | `emergencyTruncateNode` / `renderEmergencyNudge` | 溢出兜底 |

---

## 七、nudge：主动提示，不是被动截断

这是设计上最聪明的一点：**不直接砍上下文，而是插一条提示让模型自己压缩**。

```
DecideNudge         决定是否提示
NudgeGrowthFloor    增长率下限
decideGrowth        按增长判断
decidePressure      按压力判断
RenderNudgeText     渲染提示文本
+tokens since last nudge   距上次提示的增长
growth / growthLeft / frontier   增长量 / 剩余空间 / 前沿
```

三种提示语气（按紧急程度）：
```
renderGentleNudge     温和提示
renderTierNudge       分级提示
renderEmergencyNudge  紧急提示
```

**好处**：模型自己决定压哪段，比外部粗暴截断更懂"哪段不重要"。

---

## 八、业务对象也压缩（不只是对话）

`agent/compaction.go` 里：

```
compactFact     事实压缩
compactFinding  漏洞压缩
compactIntents  意图压缩
compactNode     图节点压缩
CompactionWindow  压缩窗口
```

**这是关键**：它不只压对话历史，还把**业务数据结构压缩成摘要**放进上下文。
比如 100 条 finding，不是全塞进 prompt，而是压成"N 条高危、M 条中危，关键几条是…"。

---

## 九、sidequestion：中途反问的独立预算

```
EstimateInputTokens / inputBudget / outputBudget
isContextOverflow / snapshotSummaryMessages
```

Agent 中途反问用户时，**用独立的 token 预算**，不占主上下文配额。反问结束后把答案合并回主会话。

---

## 十、llmrec：全量调用记录

```
CaptureFrom / NewCapture / Wrap / WithTaskID / parseSession
```

每次 LLM 调用都被 `Wrap` 包一层，记录：哪个 task、哪个 worker、输入输出、token 用量。
落库到 `llm_records` / `llm_usage`。

---

## 十一、对我们的启示（该抄什么）

| 设计 | 值得抄吗 | 理由 |
|---|---|---|
| **归档 + 引用（无损压缩）** | ★★★ **强烈推荐** | 我们的 skill 跑长任务同样会爆上下文。归档+Read 恢复是最干净的解法 |
| **分级压缩（tier 1/2/3）** | ★★★ **必需** | bounty 是 3 天任务，上下文需压 22 倍（4.3M → 200k）；三级 5×4×2=40 倍刚好覆盖。selfcheck 可只用一级 |
| **工具对/推理对不能拆** | ★★★ **必须** | 不是选择题，拆了就 400 报错 |
| **nudge 主动提示** | ★★★ **强烈推荐** | 比外部截断准，且模型知道自己刚做了什么 |
| **业务对象压缩** | ★★★ **强烈推荐** | 我们恰恰是"finding 多"的场景，必须压 |
| **保护引用** | ★★ 推荐 | 系统提示、scope 台账这类永不压缩 |
| 复杂 pipeline nodes | ★ 不必 | 我们的场景简单，5 个 node 够了 |

## 十二、最小可用版（我们的实现）

```
L1 消息 → 超阈值 → nudge 提示模型压缩
                     ↓
              压成摘要 + 原文写 archives/<block>.md
                     ↓
              上下文里放 <archive block="b3" tier="1" range="m12-m40" path="..."/>
                     ↓
              模型需要细节 → Read 那个 path
```

**核心三件套：**
1. `archives/` 目录 + 摘要标签（无损）
2. `nudge` 提示（不硬截断）
3. `tool_call` / `tool_result` 成对保护（不报错）

**业务层再加一件：** finding/intent 摘要压缩（`compactFinding`）。

---

## 十三、一句话

**ARTEX 的记忆不是"聊天记录"，是"三级压缩 + 归档可回读"——压缩只移动位置不丢内容，靠 nudge 让模型自己决定压哪段，靠成对保护避免 API 报错，还把业务数据（finding/intent）也压成摘要。这套设计比它的工具集值钱，我们的 skill 跑长任务直接能用。**
