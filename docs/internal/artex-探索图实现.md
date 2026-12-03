# ARTEX 探索图实现（代码级）

> 来源：`db/exploration.go`（2,021 行 / 76KB）+ `db/schema.sql`。
> **结论：它的状态机全部用 SQL 的 WHERE 条件实现，不引入任何状态机框架。**
> 比"JSON 状态文件 + 内存状态"可靠得多——DB 给了原子性和行锁。

---

## 一、表设计：7 类节点一张表

```sql
exploration_nodes(
  id, exploration_id,
  kind    TEXT,     -- begin|goal|intent|fact|finding|hint|digest
  payload JSONB,    -- 各类节点自己的字段
  priority INT,
  state   TEXT,
  origin  TEXT,     -- 谁创建的
  owner   TEXT,     -- 谁在跑（intent 用）
  blocked_reason TEXT,   -- 为什么卡住
  delete_reason  TEXT,   -- 为什么删
  created_at, updated_at, completed_at
)
```

### 每类节点有独立状态机（CHECK 约束保证）

```sql
CONSTRAINT ck_node_state CHECK (
  (kind='intent'  AND state IN ('open','running','paused','done','blocked','exhausted','stopped','deleted')) OR
  (kind='goal'    AND state IN ('open','met','abandoned')) OR
  (kind='fact'    AND state IN ('confirmed','dismissed','origin')) OR
  (kind='finding' AND state IN ('confirmed','dismissed')) OR
  (kind='hint'    AND state IN ('active','consumed')) OR
  (kind='digest'  AND state IN ('active','superseded'))
)
```

**三个值得注意的点：**

| 设计 | 为什么 |
|---|---|
| **`hint` 是节点** | 人的提示也是图里的一等公民（active → consumed） |
| **`digest` 是节点** | 压缩摘要也在图里（active → superseded），不是旁路缓存 |
| **`begin` 节点** | 任务起点，让整张图有唯一根 |

### 边只有 5 种关系

```sql
rel IN ('spawns','derived_from','yields','proves','covers')
```

| rel | 含义 |
|---|---|
| `spawns` | 意图派生出子意图（链式） |
| `derived_from` | 派生自哪个上游 |
| `yields` | 意图产出了什么 fact/finding |
| `proves` | 证据证明了哪个 goal |
| `covers` | 覆盖了哪个资产 |

---

## 二、七个核心操作（全是单条 SQL）

### ① 抢任务：靠 `WHERE state='open'` 的原子性

```go
func (s *ExplorationStore) ClaimIntent(id int64, owner string) (bool, error) {
    res, err := s.db.Exec(`UPDATE exploration_nodes SET state='running', owner=$1
        WHERE id=$2 AND exploration_id=$3 AND kind='intent' AND state='open'`, owner, id, s.expID)
    n, _ := res.RowsAffected()
    return n == 1, nil
}
```

**一行 SQL 解决并发抢任务**——不需要分布式锁、不需要队列。多个 worker 同时抢，只有一个 `RowsAffected()==1`。

### ② 重启恢复：把所有 running 打回 open

```go
func (s *ExplorationStore) ResetRunningIntents() (int64, error) {
    res, err := s.db.Exec(`UPDATE exploration_nodes SET state='open', completed_at=NULL, blocked_reason=NULL
        WHERE exploration_id=$1 AND kind='intent' AND state='running'`, s.expID)
    ...
}
```

**进程崩了怎么办？** 不持久化"正在跑"这个状态——启动时全打回 open 重派。

**这比"持久化每个 worker 的进度"简单一百倍，而且没有不一致风险。**

### ③ 重开：只碰"没成功完成"的三态

```go
func (s *ExplorationStore) ReopenIntent(id int64) (bool, error) {
    // SET state='open' WHERE state IN ('blocked','exhausted','stopped')
}
```

`done` / `open` / `running` 不动——只有"卡住 / 预算耗尽 / 被停"才重开。

**关键注释**：

> The worker **resumes from its prior LLM transcript** instead of restarting from scratch.

**重开后不是从零跑，是从之前的 transcript 接着跑。** 这是"接上次进度"的实现。

### ④ CAS 状态转换

```go
CompareAndSetIntentState(id, expected, state string) (bool, error)
```

带 expected 的状态转换——防止"两个地方同时改状态导致覆盖"。

### ⑤ 软删：留痕不删内容

```go
func (s *ExplorationStore) SoftDeleteIntent(id int64, reason string) (string, error)
// state='deleted' + delete_reason=<用户填的原因>，保留意图节点及其全部产出/血缘
```

返回删除前的 summary，供 planner 通知。

### ⑥ 硬删：独占级联 + 回执

**问题**：删一个 intent，它产出的 fact/finding 要不要一起删？

**解法**（原注释）：

> 从意图向下扩展，一个节点入删除集**当且仅当**它未被保护、且**它的每个父都已在集内**（即除了经过被删节点外再无来路）。**迭代到不动点。**

```
保护节点：
  KindGoal                        （目标永不删）
  KindFact && state=='origin'     （任务根事实永不删）

级联规则：
  fact 只被这个 intent 产出     → 删
  fact 还被别的 intent 引用     → 留（还有用）
  删完一轮要重新检查（下游可能变孤立）→ 迭代到不动点
```

**而且返回清理回执：**

```go
type IntentCleanup struct {
    Intents    int64
    Facts      int64
    Findings   int64
    Activities int64
}
```

**"删除要有回执"这个设计很少见，但很对**——调用方能告诉用户"这次取消了 1 个意图，连带删了 3 条事实、1 个发现"。

### ⑦ 血缘与前沿

```go
FactsYielded(intentID)    → 某意图产出了哪些 fact
FindingLineage(nodeID)    → finding 的完整上游链路
Frontier(limit)           → 前沿：待执行的意图（planner 的输入）
```

**`FindingLineage` 是报告"这个洞是怎么找到的"的数据基础。**

---

## 三、四条设计原则（最该抄的部分）

| # | 原则 | 实现 |
|---|---|---|
| **1** | **状态机用 SQL 的 WHERE 条件，不引框架** | 每次转换都是 `UPDATE ... WHERE state=<expected>` |
| **2** | **不持久化"正在跑"** | 启动时 `UPDATE state='running' → 'open'` 全部重派 |
| **3** | **重开从 transcript 恢复，不是从零** | `ReopenIntent` + worker 用 `ExecuteWithMessage` 接着跑 |
| **4** | **删除分软硬，硬删算级联 + 返回回执** | `SoftDeleteIntent` / `CancelIntent → IntentCleanup` |

**第 1 条是关键**：我原来设计的是"state.json + 内存状态机"，它的做法更可靠——DB 事务和行锁天然给了原子性，不需要自己处理并发。

---

## 四、findings 是 9 态（不是 4 态）

```
pending / in_progress / confirmed / resolved / fixed /
false_positive / ignored / duplicate / risk_accepted
```

| 多出来的 | 什么时候用 |
|---|---|
| **`duplicate`** | 判重复——**白帽最需要的状态** |
| `risk_accepted` | 客户说"我知道但接受风险" |
| `ignored` | 主动忽略 |
| `resolved` vs `fixed` | 已处置 vs 已修复（前者可能是绕过方案） |

**而且不加 CHECK 约束**，理由很实在：

> 旧库靠 ALTER 补列，CHECK 无法回填，统一由 server 侧白名单校验。

---

## 五、对我们的映射

我们原设计 vs 它的实现：

| 项 | 我们 | 它 | 该用哪个 |
|---|---|---|---|
| 节点存储 | `surface_node` + `intent` + `finding` 三张表 | **一张 `exploration_nodes` + kind** | **它** |
| 状态机 | `state.json` + 内存 | **SQL WHERE 条件** | **它** |
| 抢任务 | 单进程顺序，不需要 | `ClaimIntent` 一行 SQL | 单机可省，但**建议保留 SQL 形态**（将来加并发不用改） |
| 重启 | state.json 读回 | **running→open 全重派** | **它**（更简单） |
| 重开 | 无 | transcript 接着跑 | **它** |
| 删除 | 无 | 软删 + 硬删 + 级联 + 回执 | **它** |
| finding 状态 | 4 态 | **9 态** | **它** |

### 我们该建的表（从 21 张压到 14 张）

```sql
-- 合并三张为一张
exploration(id, task_id, ...)                       -- 图
node(id, exploration_id, kind, payload, state, ...)  -- 7 类节点
edge(exploration_id, src, dst, rel)                  -- 5 种关系
anchor(node_id, asset_id)                            -- 节点 ↔ 资产

-- 保留但简化的
finding(id, node_id, vulnclass, severity, status[9态], report, ...)
evidence(id, ...)
intervention / arbitration / message / archive / llm_record / side_question
```

**节点存储从三张表变一张，是这次挖到的最实用的简化。**

---

## 六、一句话

**它的状态机全部是 `UPDATE ... WHERE state=<expected>` 单条 SQL，不引入任何框架。** 四个关键动作——抢任务（靠 WHERE 原子性）、重启恢复（running→open 全重派）、重开（从 transcript 接着跑）、删除（软删留痕 / 硬删算级联还返回回执）——都可以直接搬到我们的 SQLite 上。**比我原来设计的 state.json 方案简单，而且没有不一致风险。**
