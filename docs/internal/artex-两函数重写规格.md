# 两个核心函数的重写规格（Go → Python）

> 挖自 `agent/planner.go:Plan()`（120 行）和 `db/exploration.go:CancelIntent()`（165 行）。
> **这份文档给的是可直接照写的伪代码**，不是 Go 源码——我们用 TS + Python，Go 要重写。

---

## 一、`Plan()`：一轮规划

### 完整流程

```python
def plan(task_id, goal, triggers) -> tuple[bool, str]:
    """跑一轮规划。返回 (目标是否达成, 理由)。"""

    # ① 压缩检查（轮次计数 → 可能触发后台压缩，不阻塞本轮）
    compactor.on_planner_round(graph)

    # ② 构造工具集
    tsx = ToolSet(graph, role="planner")
    tsx.set_task_id(task_id)
    tsx.set_coverage_enabled(coverage_on)
    tsx.kill_work = kill_work_fn        # 止损工具
    tsx.steer_work = steer_work_fn      # 实时纠偏工具
    tsx.set_owner_node(origin_fact_id)  # 锚点默认任务根

    # ③ 工具集 = 领域工具（按需裁剪）+ 基础工具（Read/Write/Edit/LS/Glob/Grep/Bash）
    base = tsx.planner_tools(drop_coverage=not coverage_on) + guarded_default_tools()

    # ④ 工作目录
    task_dir = ensure_run_dir(work_dir, task_id, 0)

    # ⑤ ★ 态势拼给 user，system 只留静态正文
    situational = render_triggers(triggers) + render_graph_overview(tsx.graph_overview())

    # ⑥ 终局模式：任务超时那轮，只做目标判定、不产新意图
    if clock.final:
        situational += "\n\n【任务终局收尾】" + wrapup_text("planner")

    # ⑦ system = 静态 prompt + 约束块
    sys_body = planner_system(goal, work_dir, task_dir)
    if want_constraints:
        sys_body += constraint_block(graph)     # ★ 约束注入 system，不是 user
    system, boundary = deferred_system(sys_body, deferred_info)

    # ⑧ Options
    opts = Options(
        provider=prov, system_prompt=system, dynamic_boundary=boundary,
        tools=base + deepseek_tools(),
        permission_mode="bypass",               # planner 有全部权限（它只派意图）
        enable_web_fetch=True, web_fetch_proxy=proxy_addr,
        bash_env=proxy_env(proxy_addr, ca_cert),
        working_dir=task_dir, tool_output_dir=f"{task_dir}/cmd-output",
        max_turns=max_turns, max_duration=clamped_duration,
        compaction=compaction_config(),
        todos=todo_store_for(graph.id),         # ★ 跨唤醒待办
        settlement=settlement_policy(),
    )

    # ⑨ ★ 开场白按"有无具体变动"分三种
    if triggers:
        lead = "刚有具体变动（见下面的【本次触发本轮的实际变动】），据此规划下一步："
    else:
        lead = "本轮是定时巡检/无具体变动信号的唤醒——图不一定有新变动。顺带复查在跑意图：" \
               "长时间无进展或跑偏的用 steer_work 纠偏、方向整个错的用 kill_work 止损；再判定目标、决定是否补方向："
        if not graph.has_active_intent():
            lead = "本轮是定时巡检，且当前已没有任何 open 或 running 的意图——探索已停摆。" \
                   "你必须在轮产出至少一个新意图（不得产 0 意图）；先判定目标，未达成则立即补方向："

    # ⑩ ★ input = 开场白 + 态势 + 硬底线 + 待办
    input = lead + situational + "\n\n据上面的态势，判定目标……" + HARD_BASELINE + render_todos(opts.todos)

    # ⑪ 跑
    capture_run(opts, input, emit)
    return tsx.goal_met, tsx.reason
```

### 七个必须保留的设计

| # | 设计 | 为什么 |
|---|---|---|
| **1** | **态势放 user，system 只留静态** | 原文："move-out 让 system 每轮稳定、更利于缓存"。system 每轮变会导致 prefix cache 全失效 |
| **2** | **约束注入 system** | 约束是"最高优先级红线"，必须在 system 层，不能混进 user 的态势里 |
| **3** | **开场白三态** | 有变动 / 心跳无变动 / **停摆（无 active intent）**——第三种要强制产出 |
| **4** | **硬底线指令每轮都拼** | 不能只写在 system 里（会被长上下文稀释） |
| **5** | **跨唤醒 Todos** | 串行链①→②→③ 要跨多轮保留。注释："session 是新的，store 不是" |
| **6** | **Settlement 收尾策略** | 步数耗尽 → 把已想清楚的落地（派意图/证目标/记待办），不是简单停止 |
| **7** | **PermissionMode=bypass** | planner 不直接执行危险操作，权限全给；worker 才需要限 |

### 重写时的四个坑

| 坑 | 说明 |
|---|---|
| `permission.ModeBypass` | 不要给 planner 加权限检查——它只产意图和标记目标，所有危险动作都在 worker |
| `MaxDuration` 夹逼 | 任务有 deadline 时，单轮时长要夹到"距 deadline 剩余"，否则一轮跑超了任务就超时了 |
| `DynamicBoundary` | system prompt 分段后要标缓存边界，否则每段都重新计费 |
| `Todos` 要按图 ID 隔离 | 多任务并存时待办不能串 |

---

## 二、`CancelIntent()`：删除一个意图（连带清理）

### 核心算法：独占级联

**问题**：删一个 intent，它产出的 fact 要不要删？

**答案**：只删"**除了经过被删节点之外再无来路**"的节点。

```python
def exclusive_cascade(start_id, parents_of, down_of, protected):
    """独占级联：从 start 向下扩展，一个节点入删除集
       当且仅当它未被保护、且它的【每个父】都已在集内。迭代到不动点。"""
    dels = {start_id}
    changed = True
    while changed:
        changed = False
        for src in list(dels):
            for dst in down_of.get(src, []):
                if dst in dels or dst in protected:
                    continue
                # ★ 关键：所有父都在删除集内 → 这个节点没有别的来路了
                if all(p in dels for p in parents_of.get(dst, [])):
                    dels.add(dst)
                    changed = True
    return dels
```

**保护节点**（永不删）：

```python
protected = {
    nid for nid, n in nodes.items()
    if n.kind == "goal" or (n.kind == "fact" and n.state == "origin")
}
```

**举例：**

```
intent#1 ──yields──> fact#5 ──yields──> finding#9
intent#2 ──yields──> fact#5                      ← fact#5 有两个父

取消 intent#1：
  fact#5 的父是 {intent#1, intent#2}，只有 intent#1 在集内 → 不删（还有来路）
  finding#9 的父是 {fact#5}，fact#5 不在集内 → 不删
  结果：只删 intent#1

取消 intent#1 和 intent#2：
  fact#5 的父都集内 → 删
  finding#9 的父(fact#5)在集内 → 删
  结果：全删
```

### 完整流程

```python
def cancel_intent(intent_id) -> Cleanup:
    with transaction() as tx:
        # ① 锁定意图行（幂等：已删则 not found）
        #    ★ 状态不校验——真删除对任何状态成立，running 的 worker 由调用方先停
        if not tx.lock_node(intent_id, kind="intent"):
            raise NotFound("intent not found")

        # ② 载入全图节点和边
        nodes = tx.load_nodes()      # {id: (kind, state)}
        edges = tx.load_edges()      # [(src, rel, dst)]

        kind = {nid: k for nid, (k, _) in nodes.items()}
        protected = {nid for nid, (k, st) in nodes.items()
                     if k == "goal" or (k == "fact" and st == "origin")}

        parents_of, down_of = {}, {}
        for src, rel, dst in edges:
            parents_of.setdefault(dst, []).append(src)      # 任意 rel 都算父
            if rel in ("yields", "derived_from"):
                down_of.setdefault(src, []).append(dst)     # 只有这两种算向下

        # ③ 独占级联
        dels = exclusive_cascade(intent_id, parents_of, down_of, protected)

        # ④ 按 kind 分桶
        out = Cleanup()
        intent_ids, finding_ids, all_ids = [], [], []
        for nid in dels:
            all_ids.append(nid)
            if kind[nid] == "intent":   intent_ids.append(nid);  out.intents += 1
            elif kind[nid] == "fact":   out.facts += 1
            elif kind[nid] == "finding": finding_ids.append(nid); out.findings += 1

        # ⑤ ★ 每个被删 intent：token 计量先 rollup 成一条 ledger（不可逆计量不能丢）
        for iid in intent_ids:
            buckets = token_rollup(tx, iid)      # 按 UTC day 分组聚合
            n = tx.delete("activity", node_id=iid)
            out.activities += n
            for b in buckets:
                tx.insert("activity",
                    worker="token-ledger", kind="result",
                    summary=f"已取消意图 #{iid} 的 Token 计量",
                    metadata={"cancelled_intent_id": iid, "token_rollup": True},
                    input_tokens=b.input, output_tokens=b.output,
                    node_id=None)                # ★ node_id 为 NULL，不被下面按 node 的删除命中
            tx.delete("side_question_sessions", intent_id=iid)

        # ⑥ ★ 删 finding 节点前先删 findings 表行（否则留 node_id=NULL 的孤儿）
        for fid in finding_ids:
            tx.delete("findings", node_id=fid)

        # ⑦ 删节点（边随 CASCADE）
        removed = 0
        for nid in all_ids:
            removed += tx.delete("exploration_nodes", id=nid)

        # ⑧ ★ 核对行数，防并发改动
        if removed != len(all_ids):
            raise Conflict("intent cleanup changed concurrently")

    return out


@dataclass
class Cleanup:
    intents: int = 0
    facts: int = 0
    findings: int = 0
    activities: int = 0
```

### 六个必须保留的设计

| # | 设计 | 为什么 |
|---|---|---|
| **1** | **独占级联而不是"删所有下游"** | 共用节点（两个意图都产出的 fact）不能删 |
| **2** | **保护 goal 和 origin fact** | 目标是根，删了整个图就散了 |
| **3** | **token 计量先 rollup** | 删了 activity 就丢了用量记录；rollup 成 `node_id=NULL` 的 ledger 行保住账 |
| **4** | **删 node 前先删业务表行** | 否则 `findings.node_id` 变成 NULL 孤儿 |
| **5** | **删完核对行数** | `removed != expected` → 并发改了 → 回滚 |
| **6** | **全程一个事务** | 中途失败不能留半删状态 |

---

## 三、Go → Python 映射（四个注意点）

| Go | Python | 注意 |
|---|---|---|
| `context.Context` | `asyncio` 或显式参数 | Go 用 ctx 管取消/超时；Python 用 `asyncio.CancelledError` 或传 deadline 参数 |
| `err` 返回值 | `raise Exception` | Go 每步都 `if err != nil`；Python 用 try/except 包整段 |
| `sql.Tx` | `conn.transaction()` | Python 的 `with` 语法更简洁 |
| `defer tx.Rollback()` | `with` 自动回滚 | — |

**一个要小心的**：Go 的 `for changed := true; changed; {}` 是 do-while 风格，Python 要写成：

```python
changed = True
while changed:
    changed = False
    ...
```

---

## 四、验收标准

| # | 验收 | 怎么测 |
|---|---|---|
| 1 | 独占级联正确 | 构造"两意图产出同一 fact"，取消其中一个，fact 必须留 |
| 2 | 保护节点不删 | 取消任意意图，goal 和 origin fact 必须留 |
| 3 | token 账不丢 | 取消前后总 token 用量相等（rollup 生效） |
| 4 | 无孤儿行 | 取消后 `findings.node_id` 没有指向不存在节点的行 |
| 5 | 并发安全 | 两个线程同时取消同一意图，一个成功一个报 Conflict |
| 6 | 停摆检测 | 清空所有 intent 后跑 plan，必须产出新意图 |

---

## 五、一句话

**`Plan()` 的核心是"system 稳定、态势进 user、停摆要强制产出"三点；`CancelIntent()` 的核心是那个 `all(parent in dels)` 的独占级联——它解决的是"删意图时哪些 fact 该跟着删"这个最容易被写错的地方。** 两个函数翻译成 Python 约 250 行，但六个验收里第 1、3 条（级联正确、token 不丢）自己写几乎必错。
