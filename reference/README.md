# reference/ —— 参考源码（不参与构建）

## 来源

| 项 | 值 |
|---|---|
| 仓库 | `github.com/RuoJi6/ARTEX` |
| 上游 | `github.com/Autumn-27/ARTEX`（原始开发者继续维护的开源版） |
| 版本 | 0.3.32（2026-11-27） |
| 许可 | **AGPL-3.0** |
| 内容 | 19 个文件，668 KB（Go 源码 + SQL schema + CHANGELOG） |

## 许可边界（重要）

**AGPL-3.0 的最强 copyleft 条款：修改后分发（包括作为网络服务提供）必须开源。**

因此：

| 做法 | 是否安全 | 说明 |
|---|---|---|
| 放在 `reference/` 里阅读、比对、学习 | ✅ **安全** | 和"看书学算法"性质相同 |
| 直接 copy 代码进 `core/` | ❌ **违反 AGPL** | 分发时你的整个项目要被 AGPL 覆盖 |
| 逐行翻译（Go → Python）后放 `core/` | ⚠️ **高风险** | 法律上可能构成衍生作品 |
| **理解了逻辑，关掉源码，自己写** | ✅ **安全** | clean room，最稳妥 |
| 只抄"数据结构和枚举值"（如状态机的 8 个状态名） | ✅ 安全 | 事实性内容不受版权保护 |
| 抄"算法思路"（如独占级联的"所有父都在集内"） | ✅ 安全 | 思想不受版权保护，表达才受 |

**建议的工作方式：**

```
① 读 reference/artex-go/ 里的实现
② 在 docs/internal/ 里写下"逻辑规格"（已经有了）
③ 关掉 reference/，只看规格写 Python/TS
④ 写完用规格里的验收标准测试
```

**永远不要把 `reference/` 里的代码 import 或复制到 `core/`、`packages/`。**

## 目录内容

| 文件 | 大小 | 是什么 |
|---|---:|---|
| `agent_planner.go` | 33 KB | **规划者**：`Plan()` 决策循环（最核心） |
| `agent_worker.go` | 31 KB | **执行者**：prompt + 三种写回 |
| `agent_goals.go` | 11 KB | 目标分解 + 约束抽取 |
| `agent_mainagent.go` | 13 KB | 人类接口，六种操舵 |
| `agent_promptcatalog.go` | 20 KB | 7 份 agent prompt 全文 |
| `agent_prompt.go` | 4.6 KB | prompt 渲染与变量替换 |
| `agent_tools.go` | 95 KB | 74 个工具的实现（最大） |
| `agent_toolcatalog.go` | 8.5 KB | 工具 seed 与按 agent 分配 |
| `agent_chat.go` | 9.2 KB | chat 模式 |
| `agent_retester.go` | 2.1 KB | 复测 |
| `agent_finding_cases.go` | 6.3 KB | 案例归并 |
| `agent_intelligence.go` | 4.7 KB | 情报 |
| `db_exploration.go` | 76 KB | **探索图**：状态机 + 独占级联（最核心） |
| `db_assets.go` | 50 KB | 资产模型 |
| `db_constraints.go` | 2.7 KB | 约束注入 |
| `schema.sql` | 96 KB | **63 张表完整定义** |
| `server_orchestration.go` | 59 KB | 跨任务编排工具 |
| `server_repeater.go` | 17 KB | 重放器（SSRF 防护） |
| `CHANGELOG.md` | 88 KB | 22 个版本的踩坑记录 |

## 对应我们的重写规格

每一份源码都有对应的"重写规格"文档（在 `docs/internal/`）：

| 源码 | 重写规格 |
|---|---|
| `agent_planner.go` `agent_worker.go` `agent_goals.go` `agent_mainagent.go` `agent_promptcatalog.go` | `artex-挖洞逻辑全量.md` |
| `db_exploration.go` `schema.sql` | `artex-探索图实现.md` |
| `agent_planner.go:Plan()` `db_exploration.go:CancelIntent()` | `artex-两函数重写规格.md` |
| `server_repeater.go` `schema.sql`（案例/证据/拦截表） | `artex-四样其余实现.md` |
| `CHANGELOG.md` | `artex-边界实现.md` |
| 全部（架构对照） | `三套红队框架对比.md`、`artex-AI架构.md`、`artex-agent骨架.md` |

**详细的重写要点见 [REWRITE-NOTES.md](REWRITE-NOTES.md)。**

## 我们为什么要抄它

| 它有的 | 我们没有 |
|---|---|
| 探索图（7 类节点 + SQL 状态机） | 只有 state.json |
| 规划者的五步决策 | 只有“跑全部规则” |
| 三层 SSRF 防护 | 无 |
| 命令拦截解码后再匹配 | 只有两态 allow/deny |
| `ask` 挂着等审批 + 超时降级 | 无 |
| 独占级联删除 | 无 |
| 案例归并（判重） | 无 |
| 22 个版本的踩坑记录 | 无 |

**但它没有的：**
- 多身份对照（AB 账号越权差分）← 我们的原创，按 AuthProbe 方法论
- tier 四档（R/P/W/D）← 我们按可逆性分，它没有
- intent 四类限制 ← 它的 intent 是开放方向
- judge 工具化 ← 它用 verifier agent（每 finding 一次 LLM 会话）

## payloads-all-the-things/（Payload 知识库）

| 项 | 值 |
|---|---|
| 来源 | `github.com/swisskyrepo/PayloadsAllTheThings` |
| 许可 | **MIT** |
| 保留 | 22 类 / 11 MB（原仓 67 类 / 21 MB） |
| 用途 | LLM 按需 read 的 refs，**不是 system prompt** |

**为什么需要**：ARTEX 的 kb 里没有通用 payload 字典（341 条 `kind=payload` 全是"针对具体目标的尝试记录"）。
我们走"LLM 自由发挥"路线，缺的正是知识——比如"payload 被过滤后换哪些编码"，PAT 给了 19 种。

详细说明见 `payloads-all-the-things/README-PROJECT.md`。
