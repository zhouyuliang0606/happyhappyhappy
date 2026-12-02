# ARTEX 的 Agent 骨架（norma 框架）

> 来源：二进制符号表还原。`github.com/Autumn-27/norma` 共 553 个顶层符号，13 个组件。
> **这是"能跑起来"的直接依据** —— 不是一个 agent，是一套 agent 运行时。

---

## 一、组件全景（按符号数）

| 组件 | 符号数 | 职责 | 对应我们的 |
|---|---:|---|---|
| `tool` | 177 | 工具集（Bash/Edit/Read/AskUser…） | 工具适配器 |
| `noa` | 164 | 分块压缩（三级） | memory 压缩 |
| `llm` | 59 | 模型抽象 + 重试 + 流式 | LLM 客户端 |
| `noaadapter` | 46 | 压缩与消息的适配 | — |
| `compaction` | 24 | 摘要压缩 | — |
| **`memory`** | **22** | **长期记忆（recall/record）** | **★ 要抄** |
| `plan` | 13 | 规划模式 | planner 角色 |
| **`harness`** | **14** | **单轮执行器** | **★ 核心** |
| `transcript` | 8 | 会话记录 + resume | state.json |
| **`agentcore`** | **7** | **主循环** | **★ 核心** |
| `skill` | 5 | skill 加载 | 我们的 7 个 skill |
| `permission` | 3 | 权限评估 | **G3 闸门** |
| `hook` | 4 | 生命周期钩子 | 审计/日志 |

---

## 二、主循环（agentcore，7 个符号）

```
NewSession      建会话（session id + transcript + memory + tools）
Run             主循环 ★
buildSystemReminder   构造系统提醒（每轮注入）
cleanResumed    恢复会话时清理（去重/修复孤儿块）
```

`Run` 的大致流程（从配套函数推断）：

```
loop:
  1. buildSystemReminder()     拼系统提醒
  2. harness.Query()           跑一轮
  3. 判断停止条件：
       - 没有 tool_use       → 结束（模型给最终答案）
       - 达到 max_turns      → 收尾（WrapupDefault）
       - 超时                → 收尾（TaskTimeoutWrapupDefault）
       - 预算耗尽            → 中止（IntentBudgetExceeded）
       - FrontierFull        → 上下文满，强制压缩
  4. transcript 追加         记录本轮
  5. 继续
```

---

## 三、单轮执行器（harness，14 个符号）

| 函数 | 作用 |
|---|---|
| **`Query`** | 跑一轮：组消息 → 调 LLM → 拿 tool_use → 执行 → 回填结果 |
| `Event` | 事件流（流式输出） |
| **`filterToolSchemas`** | **按场景裁剪工具集**（不是所有工具都给模型） |
| `capOutput` | 工具输出截断 |
| `newStreamExec` | 流式执行 |
| `messageHasToolUse` | 判断这轮要不要调工具（决定是否继续循环） |
| `countBoundaries` | 边界计数（压缩分界用） |
| `usageDelta` | token 用量差（成本核算） |
| `acceptsRawInput` / `jsonValid` | 输入校验 |

**`filterToolSchemas` 是关键**：ARTEX 不让模型看到全部 60 个工具，而是按当前角色/阶段裁剪。这直接降低误用率。

---

## 四、长期记忆（memory，22 个）★ 这个之前没发现

**它不是"压缩上下文"，是"跨会话的长期记忆"**，用 Markdown 文件存：

```
RecallTool      ← agent 主动调用的"回忆"工具
RecordTool      ← agent 主动调用的"记录"工具
RenderForInjection   把检索到的记忆渲染进上下文
score / tokenize     检索打分（关键词 + 词频）
parseFrontmatter / renderFrontmatter   Markdown + YAML frontmatter 格式
Age / stalenessNote  记忆老化（旧记忆标记为"可能过时"）
slug                  文件名生成
```

**工作方式：**
1. agent 遇到值得记的事 → 调 `RecordTool` → 写一个 `.md` 文件（带 frontmatter：时间、类型、标签）
2. agent 需要历史 → 调 `RecallTool` → 按关键词检索 → `score` 排序 → 取 top-N
3. `RenderForInjection` 把结果渲染成带"这是历史记忆，可能过时"提示的文本注入

**和 noa 的区别：**
- `noa` = 同一次会话内的上下文压缩（短期）
- `memory` = 跨会话的知识沉淀（长期）

**对我们极有用**：我们的"误判回流"正好需要这个 —— 上次判错的案例写进 memory，下次 recall 出来。

---

## 五、规划模式（plan，13 个）

```
EnterTool / ExitTool     进入/退出规划模式
NewController            规划控制器
```

**plan 是一个"模式"**：进入后 agent 只产出计划，不执行工具；退出后才开始干活。

这比"planner 角色"更轻 —— 不是另一个 agent，是同一个 agent 的模式切换。

---

## 六、模型抽象（llm，59 个）

### 多协议适配

```
Provider / NewProvider
toOpenAIMessages / sanitizeOpenAIMessages
toResponsesInput（OpenAI Responses API）
buildAnthropicSystem / parseAnthropicFrame
parseOpenAIFrame / parseResponsesFrame
```

**一套 Message 抽象，适配 OpenAI / Anthropic / Responses 三种协议。**

### 重试与限流

```
isRetryableStatus      判断可重试（429/5xx）
isEmptyResponseRetryable  空响应也重试
expBackoff             指数退避
retries / emptyRetries 两类重试次数分开配
newRateLimiter / newBucket  令牌桶限流
```

**空响应单独一类重试** —— 这是实战经验（模型偶尔返回空，不是错误但需要重试）。

### 消息处理

```
MessagesForAPI        → 转成 API 需要的格式
MessagesAfterBoundary → 边界之后的消息（压缩分界）
PairToolBlocks        → 工具块配对（防 400）
mergeAdjacentSameRole → 合并相邻同角色消息（省 token）
filterThinkingBlocks  → 过滤 thinking 块
LastBoundaryIndex     → 最后一个边界位置
BoundaryMessage / IsBoundaryMarker  边界标记
```

---

## 七、权限（permission，3 个）★ 对应我们的 G3

```
Evaluate     评估一个工具调用是否允许
matchRule    规则匹配
```

**只有 3 个符号，但这是闸门的核心。** 我们的 `decision` 逻辑就对应这个。

---

## 八、会话记录（transcript，8 个）

```
NewStore / Messages / LastUUID
NewSessionID / SessionIDFrom / WithSessionID / newID
```

**支持 resume**：`LastUUID` 找到最后一条，`cleanResumed` 清理后继续。

---

## 九、Skill 加载（skill，5 个）

```
LoadDir      从目录扫 skill
NewRegistry  注册表
parse / parseList  解析 SKILL.md 的 frontmatter
```

**我们的 7 个 skill 目录结构完全兼容这个设计。**

---

## 十、完整调用链

```
用户输入
  │
  ├─ agentcore.NewSession      建会话
  │
  └─ agentcore.Run             主循环 ★
       │
       ├─ buildSystemReminder  每轮拼系统提醒
       │
       └─ harness.Query        单轮 ★
            ├─ filterToolSchemas   按阶段裁剪工具
            ├─ llm.MessagesForAPI  组消息
            ├─ llm.Provider        调模型（带重试/限流/流式）
            ├─ 有 tool_use?
            │    ├─ permission.Evaluate   闸门
            │    ├─ tool.*                执行
            │    └─ capOutput             截断输出
            └─ 返回本轮结果
       │
       ├─ transcript 追加       会话记录
       ├─ noa 判断是否压缩      超阈值则压
       ├─ hook 触发             钩子（审计）
       └─ 停止条件判断
```

---

## 十一、对我们实现的最小映射

**能跑起来只需要 5 个文件，对应它的 5 个组件：**

| 我们的文件 | 对应 ARTEX 组件 | 必须实现的函数 |
|---|---|---|
| `core/loop.py` | `agentcore` | `run(session)` 主循环 + 停止条件 |
| `core/query.py` | `harness` | `query(messages, tools)` 单轮 |
| `core/llm.py` | `llm` | `complete(messages)` + 重试 + 消息转换 |
| `core/memory.py` | `noa` + `memory` | `compress()` + `recall()` + `record()` |
| `core/permission.py` | `permission` | `evaluate(action, target)` |

**其余组件先不做：**
- `plan`（我们流程固定，不需要模式切换）
- `skill`（直接用目录加载，不需要 registry）
- `noaadapter`（它的适配层是为多协议，我们只用一家）
- `hook`（审计直接写库）

---

## 十二、三个值得直接抄的细节

### 1. `filterToolSchemas` —— 按阶段裁剪工具

不把 31 条规则全给模型，按当前 stage 只给相关的。
**好处**：工具列表短 → token 省 → 选错率低。

### 2. 空响应单独重试

```
retries         正常重试次数
emptyRetries    空响应重试次数（分开配）
isEmptyResponseRetryable
```
模型返回空不是错误，但必须重试。这是实战坑。

### 3. memory 的 recall/record 是"工具"不是"自动"

agent 自己决定什么时候记、什么时候查。
**好处**：记忆写入有选择（不是全量），检索是主动的（不是每轮注入）。

---

## 十三、一句话

**ARTEX 的 agent 骨架是 `agentcore`（主循环 7 个符号）+ `harness`（单轮 14 个）+ `llm`（抽象 59 个）+ `memory`（长期记忆 22 个）+ `permission`（闸门 3 个）。最小可运行版只需这 5 个组件约 1,000 行，其余（plan/skill/hook/noaadapter）都可以后加。**
