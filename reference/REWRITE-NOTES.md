# 重写参考（每个文件：挖到什么 → 重写成什么 → 坑在哪）

> 读这份 + `docs/internal/` 里的规格，就可以关掉 `artex-go/` 自己写了。
> 每行都是"Go 里是什么 → Python/TS 里写成什么"。

---

## 1. `agent_planner.go`（33 KB）—— 规划者

### 挖到什么

| 位置 | 内容 | 值不值抄 |
|---|---|---|
| L300-342 | `plannerDefaultTmpl` prompt 全文 | ★★★ 整份抄 |
| L357-476 | `Plan()` 决策循环 | ★★★ 整份抄 |
| `Plan()` 里 L384-390 | **态势移出 system 放 user** | ★★★ 关键设计 |
| L455-463 | **开场白三态**（有变动/心跳/停摆） | ★★★ |
| L464 | 硬底线指令每轮拼接 | ★★★ |
| L436 | 跨唤醒 `Todos` | ★★ |

### 重写成什么

```python
# core/planner.py
async def plan(task_id, goal, triggers) -> tuple[bool, str]:
    situational = render_triggers(triggers) + render_graph_overview(graph)
    system = planner_system(goal) + constraint_block(graph)   # system 只放静态+约束
    input_ = make_lead(triggers, graph) + situational + HARD_BASELINE + render_todos(todos)
    await capture_run(opts, input_)
    return tsx.goal_met, tsx.reason
```

### 坑

| 坑 | 说明 |
|---|---|
| **态势进 user，不是 system** | 原文：move-out 让 system 每轮稳定，prefix cache 才有效。写进 system 会导致每轮全量计费 |
| **约束进 system** | 约束是"最高优先级红线"，混进态势会被稀释 |
| **停摆要强制产出** | `has_active_intent() == False` 时，本轮必须产 ≥1 个意图 |
| `MaxDuration` 夹逼 | 有 deadline 时单轮时长 = min(配置, 距 deadline 剩余) |
| `permission=bypass` | planner 只产意图，别给它加权限检查 |

---

## 2. `agent_worker.go`（31 KB）—— 执行者

### 挖到什么

| 位置 | 内容 |
|---|---|
| L223-236 | `workerDefaultTmpl`（三条红线 + 三种写回） |
| L243-248 | `workerTrafficBlock`（流量工具说明，条件注入） |
| L253-262 | `artifactSpec`（中间产物写工作目录） |
| L269-276 | `ensureRunDir`（目录约定 `tasks/<id>/i<intent>/`） |

### 重写成什么

```python
# core/worker.py
WORKER_SYSTEM = load_prompt("worker.md")       # 三条红线 + 三种写回
def worker_system(run_dir, has_traffic_tools):
    body = WORKER_SYSTEM
    if has_traffic_tools:
        body += TRAFFIC_BLOCK
    body += f"\n\n中间产物一律写到 {run_dir}，不要写 /tmp"
    return body
```

### 坑

| 坑 | 说明 |
|---|---|
| **三种写回别串图** | `insert_assets`（资产图）/ `record_fact`（探索图）/ `report_finding`（探索图） |
| **只写增量** | 换措辞重记会让图谱膨胀，而且误导自己以为有新进展 |
| **prompt 分段条件注入** | 流量工具没开时不要注入那段（否则模型去找不存在的工具） |
| 目录约定 | `<base>/tasks/<taskID>/i<intentID>/` —— 别和 planner 的 `tasks/<taskID>/` 混 |

---

## 3. `db_exploration.go`（76 KB）—— 探索图

### 挖到什么

| 位置 | 内容 | 值不值抄 |
|---|---|---|
| L312-320 | `ResetRunningIntents`（重启恢复） | ★★★ 三行 SQL |
| L326-336 | `ReopenIntent`（只重开 blocked/exhausted/stopped） | ★★★ |
| L363-388 | `CompareAndSetIntentState`（CAS） | ★★ |
| L389-433 | `SoftDeleteIntent`（软删留痕） | ★★ |
| **L434-597** | **`CancelIntent` + 独占级联** | ★★★ **最复杂，必抄** |
| L1173-1181 | `ClaimIntent`（一行 SQL 抢任务） | ★★★ |
| L1032-1090 | `FindingLineage`（血缘） | ★★ |

### 重写成什么

```python
# core/graph.py
def claim_intent(graph_id, intent_id, owner) -> bool:
    return db.execute("""
        UPDATE node SET state='running', owner=?
        WHERE id=? AND graph_id=? AND kind='intent' AND state='open'
    """, owner, intent_id, graph_id).rowcount == 1

def reset_running_intents(graph_id) -> int:
    return db.execute("""
        UPDATE node SET state='open', completed_at=NULL, blocked_reason=NULL
        WHERE graph_id=? AND kind='intent' AND state='running'
    """, graph_id).rowcount

def exclusive_cascade(start, parents_of, down_of, protected) -> set[int]:
    dels, changed = {start}, True
    while changed:
        changed = False
        for src in list(dels):
            for dst in down_of.get(src, []):
                if dst in dels or dst in protected:
                    continue
                if all(p in dels for p in parents_of.get(dst, [])):
                    dels.add(dst); changed = True
    return dels
```

### 坑

| 坑 | 说明 |
|---|---|
| **状态机不用框架** | 全部 `UPDATE ... WHERE state=<expected>`，靠 DB 原子性 |
| **不持久化"正在跑"** | 启动全打回 open 重派，比存进度简单且无一致性问题 |
| **独占级联的判据** | `all(p in dels)` —— 不是"有父在集内"也不是"删所有下游" |
| **保护节点** | goal + fact(origin) 永不删 |
| **token 先 rollup** | 删 activity 前把用量聚成 `node_id=NULL` 的 ledger 行，否则账丢了 |
| **删 node 前先删业务表行** | 否则 `findings.node_id` 变孤儿 |
| **删完核对行数** | `removed != expected` → 并发改了 → 回滚 |

---

## 4. `schema.sql`（96 KB）—— 63 张表

### 挖到什么

| 表组 | 张数 | 值不值抄 |
|---|---:|---|
| `explorations` / `exploration_nodes` / `exploration_edges` / `exploration_anchors` | 4 | ★★★ 探索图 |
| `findings`（9 态） | 1 | ★★★ |
| `finding_cases` 系列 | 6 | ★★☆ 判重 |
| `traffic_evidence_snapshots` / `finding_traffic_bindings` | 2 | ★★☆ 证据链 |
| `intercept_rules` | 1 | ★★★ `ask` 三态 + 超时降级 |
| `task_constraints` | 1 | ★★ |
| 其余（MCP / 通知 / 调度 / 会话…） | 48 | ★ 我们不需要 |

### 重写成什么

```sql
-- schema.sql（SQLite 版）
CREATE TABLE node (
  id INTEGER PRIMARY KEY,
  graph_id INTEGER NOT NULL,
  kind TEXT NOT NULL CHECK (kind IN ('begin','goal','intent','fact','finding','hint','digest')),
  payload TEXT NOT NULL DEFAULT '{}',      -- JSON
  priority INTEGER NOT NULL DEFAULT 0,
  state TEXT NOT NULL DEFAULT 'open',
  origin TEXT, owner TEXT,
  blocked_reason TEXT, delete_reason TEXT,
  created_at TEXT DEFAULT CURRENT_TIMESTAMP,
  completed_at TEXT
);

CREATE TABLE edge (
  graph_id INTEGER NOT NULL, src_id INTEGER NOT NULL, dst_id INTEGER NOT NULL,
  rel TEXT NOT NULL CHECK (rel IN ('spawns','derived_from','yields','proves','covers')),
  PRIMARY KEY (graph_id, src_id, rel, dst_id),
  CHECK (src_id <> dst_id)
);
```

### 坑

| 坑 | 说明 |
|---|---|
| **SQLite 没有 CHECK 之外的枚举** | `kind IN (...)` 的 CHECK 要写全，否则插入非法 kind 不报错 |
| **SQLite 的 JSON 用 TEXT** | `payload TEXT` + `json_extract()`，不是 JSONB |
| **findings 9 态不要加 CHECK** | 原文理由：旧库 ALTER 补列时 CHECK 无法回填。我们用白名单校验 |
| **SQLite 没有部分索引的部分** | `WHERE status='pending'` 的部分索引 SQLite 支持（3.8+） |

---

## 5. `server_repeater.go`（17 KB）—— 重放器

### 挖到什么

| 函数 | 内容 |
|---|---|
| `repeaterHopByHop` | 逐跳头黑名单 |
| `parseRepeaterURL` | **保留原始 request-target** |
| `repeaterCheckURL` / `repeaterIsBlockedDialIP` / `repeaterBlockSensitiveDial` | 三层 SSRF 防护 |
| `repeaterRedactError` | 错误脱敏 |

### 重写成什么

```python
# core/probe.py
HOP_BY_HOP = {"connection","keep-alive","proxy-authenticate","proxy-authorization",
              "te","trailer","transfer-encoding","upgrade"}

def ssrf_guard(url) -> None:
    u = urlparse(url)
    if u.scheme not in ("http","https"): raise Blocked("scheme")
    if is_private_host(u.hostname): raise Blocked("private host")

# 关键：dial 层再查一次（防 DNS rebinding）
async def safe_connect(host, port):
    ip = await resolve(host)
    if is_blocked_ip(ip): raise Blocked(f"blocked ip {ip}")
    return await connect(ip, port)
```

### 坑

| 坑 | 说明 |
|---|---|
| **DNS rebinding 必须防在 dial 层** | URL 层检查时是公网 IP，连接时可能变 127.0.0.1 |
| **保留原始 request-target** | 重新拼 URL 会把 `?a=%2Fb` 二次编码、`/api/../admin` 折叠 |
| **逐跳头要删** | 不删会污染目标连接 |
| 错误要脱敏 | 报错里不能带内部地址 |

---

## 6. `agent_tools.go`（95 KB）—— 74 个工具

### 挖到什么

**基本没有 payload 生成逻辑**（37 处 `payload` 全是 JSONB 节点字段）。

真正可抄的是**工具分类**：

| 类别 | 工具 |
|---|---|
| 图操作 | `add_intent` / `record_fact` / `report_finding` / `prove_goal` / `set_goals` / `set_constraints` |
| 查询 | `graph_overview` / `node_detail` / `list_facts` / `list_findings` / `list_assets` |
| 控制 | `kill_work` / `steer_work` / `resume_task` |
| 资产 | `insert_assets` / `asset_neighbors` / `add_task_scope` |

### 重写成什么

```python
# core/tools/
graph_tools.py     add_intent / record_fact / report_finding / prove_goal
query_tools.py     graph_overview / node_detail / list_*
control_tools.py   kill_work / steer_work
asset_tools.py     insert_assets / asset_neighbors
```

**payload 从哪来**：nuclei 模板 + POC 库，不是这个文件。

---

## 7. `agent_promptcatalog.go` + `agent_goals.go` + `agent_mainagent.go` —— 三份 prompt

### 重写成什么

```
prompts/
  goals.md        目标分解 + 约束抽取（必须自包含、写死具体值 + 最小范围原则）
  planner.md      五步决策 + 硬底线 + 深度优先 + 2-3 条路线
  worker.md       三条红线 + 三种写回
  mainagent.md    六种操舵
```

**直接用 Markdown 文件，不用嵌在代码里**（它嵌在 Go 常量里是因为要种进 DB，我们用文件更简单）。

---

## 8. `CHANGELOG.md`（88 KB）—— 22 个版本的踩坑记录

### 挖到什么

9 条已生产验证的边界，详见 `docs/internal/artex-边界实现.md`。

**最该直接抄的四条：**

| # | 边界 | 版本 |
|---|---|---|
| 1 | 命令拦截要匹配**解码后**的字符串 | 0.3.30 |
| 2 | 审批快照不完整**强制转人工** | 0.3.18 |
| 3 | **无成果止损**（时长+漏洞数+等级） | 0.3.29 |
| 4 | UA 池，**重定向/重试复用** | 0.3.30 |

---

## 9. `db_assets.go` / `server_orchestration.go` / 其余

| 文件 | 值不值抄 | 说明 |
|---|---|---|
| `db_assets.go`（50 KB） | ★ 参考 | 资产模型（子域/服务/端点/凭据/props），我们的 asset 表可借鉴字段 |
| `server_orchestration.go`（59 KB） | ☆ 基本不抄 | 跨任务编排工具，我们单任务不需要 |
| `agent_toolcatalog.go`（8.5 KB） | ★★ | **工具按 agent 分配 + `goal_met` 默认不给任何 agent** 的克制 |
| `agent_finding_cases.go`（6.3 KB） | ★★ | 案例归并逻辑 |
| `agent_retester.go` / `agent_intelligence.go` / `agent_chat.go` | ★ | 后置 |

---

## 10. 一句话

**八个文件里，真正要照写的是四个：`planner.go`（决策循环）、`worker.go`（红线）、`exploration.go`（状态机+级联）、`schema.sql`（表结构）。** 其余是参考。**关掉这份参考目录，只看 `docs/internal/` 的规格写，是最稳的（法律上和工程上都干净）。**
