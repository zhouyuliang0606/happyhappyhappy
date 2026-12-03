# 压缩与记忆：可抄规格（从 noa / memory 的字符串还原）

> 来源：0.4.8 二进制里 `norma/noa` + `norma/memory` 的提示词与格式字符串。
> **这两块在私有模块里，但规则全写在 prompt 里——已经有完整文本了。**

---

## 一、noa 压缩：六条规则

### 规则 1 · 三级，逐级上升，一次只压最低层

> **MULTI-TIER COMPRESSION**
> Blocks have tiers 1..3. Compressing a range of **BLOCKS** (rather than raw messages) produces a block **one tier higher**, capped at tier 3.
>
> **ONE TIER AT A TIME.** A compression absorbs **only the blocks at the LOWEST tier** present in the range. Higher-tier blocks inside the range **stay active and are NOT** absorbed.
>
> This is deliberate. Re-summarizing an already-distilled tier-2 summary **alongside** raw tier-1 summaries puts the same content through **three lossy passes** and detail disappears fast. If you want to consolidate the tier-2 layer, issue a **separate call** covering only tier-2 blocks.

**翻译成实现约束：**

```python
def compress(blocks_in_range):
    tiers = [b.tier for b in blocks_in_range]
    lowest = min(tiers)                      # ★ 只看最低层
    targets = [b for b in blocks_in_range if b.tier == lowest]
    others  = [b for b in blocks_in_range if b.tier != lowest]   # ★ 高层保持活跃
    new_tier = min(lowest + 1, 3)            # ★ cap 3
    return make_block(targets, new_tier), others
```

**为什么不能混压**：把 tier2（已蒸馏）和 tier1（原始）一起压 = 同一个内容过三遍有损压缩，细节消失很快。

### 规则 2 · Tier 3 是**查找索引**，不是知识库

> **TIER 3 COMPRESSION**
> Drop everything else. **Tier 3 is a lookup index, not a knowledge base.**
> - Multi-sentence context. **If a fact needs >1 sentence, it's too detailed for Tier 3.**
> - Exact values: versions, config keys, thresholds, magic numbers.
>
> Tier 3 is **terminal**. Compressing tier-3 blocks into another tier-3 block reclaims [little].

**Tier 3 的 prompt 要这么写：**

```
把 tier-2 摘要压成极简事实（tier-3）。
tier-2 已经只剩决策和结果，你的任务是把它们压成裸事实陈述。

只保留：
- 精确值（版本号、配置键、阈值、魔数）
- 一句话能说清的决定

丢掉：
- 多句上下文（超过一句话的事实对 tier-3 来说太细）
- 过程描述、中间尝试
```

### 规则 3 · 归档标签格式

```
<noa-archive block="b6" tier="2" range="m00012-m00160" path="/abs/path/b6_....md"/>
Tier-2 and tier-3 archives do not contain raw messages
```

**含义：**
- `block="b6"` —— 块 ID
- `tier="2"` —— 当前层级
- `range="m00012-m00160"` —— 覆盖的原始消息区间
- `path` —— 归档文件绝对路径

**注意最后一句**：Tier2/3 的归档**不含原始消息**，只含上一级的摘要。要回原文得逐级回溯。

### 规则 4 · nudge 是“效率提示”，不是强制

> This is an **efficiency nudge** to compress early and **keep context lean** [before] usage drops back below the threshold.

**所以 nudge 的措辞要“建议”不是“命令”：**

```
上下文用量到 62% 了。现在压一段，比等溢出了被迫截断更好。
建议压缩 m00012-m00060（那批早期探测的完整响应，后面只用到结论）。
```

### 规则 5 · noa 和 compaction 互斥

> **Compaction is IGNORED.** They are mutually exclusive context managers; **set only one.**

**我们只实现一个**（noa 的分块压缩），不要两套并存。

### 规则 6 · distill 的触发 prompt

> Your tier-1 compression summaries have accumulated. **Distill them into a single tier-3 ultra-condensed summary.** Use block IDs as boundaries (startId and endId as bN).

**这是“批量蒸馏”：当 tier1 块积累太多时，一次性合成 tier3。**

---

## 二、memory：跨会话长期记忆（六条规则）

### 规则 1 · 索引进 prompt，全文按需 recall

```
# Memory
You have persistent long-term memory. Index of saved memories [here]
... call RecallMemory to read full content, and RecordMemory to save a durable fact:
```

**关键：system prompt 里只放索引（slug + 一行摘要），不放全文。**

### 规则 2 · 只记“稳定事实”

> Saves a **durable fact** to long-term memory so it persists **across sessions**.
> Record **stable facts** (user preferences, project constraints, decisions)

**存的四类：**
- 用户偏好（“他喜欢先看证据再看结论”）
- 项目约束（“这个目标不允许 POST”）
- 决策（“决定放弃 /api/admin 方向，因为返回的是前端 fallback”）
- 稳定事实（“该站 404 页会回显路径，基线需归一化”）

**不存：** 临时状态、当前进度（那些在探索图里）。

### 规则 3 · 老化提示

```
(This memory is a point-in-time note, not live state)
```

**每次 recall 注入时自动加这句**——防止模型把旧记忆当当前状态。

### 规则 4 · markdown + frontmatter

从符号 `parseFrontmatter` / `renderFrontmatter` 推断格式：

```markdown
---
slug: target-404-normalize
created: 2026-12-03T10:00:00Z
kind: constraint
tags: [baseline, 404]
---

该站所有不存在路径返回 404 + 4581 字节，页面会回显 request path，
所以基线比较必须先归一化（去掉 path），否则每个路径的 sha256 都不同。
```

### 规则 5 · 检索 = tokenize + score + top-N

符号：`tokenize` / `score` / `Relevant` / `Age` / `stalenessNote`

```python
def recall(query: str, k: int = 5) -> list[Memory]:
    q_tokens = tokenize(query)
    scored = []
    for m in all_memories():
        s = score(q_tokens, tokenize(m.body + " " + " ".join(m.tags)))
        s *= age_decay(m.created)      # 老记忆降权
        scored.append((s, m))
    return [m for _, m in sorted(scored, reverse=True)[:k]]
```

### 规则 6 · 开关

```
ENABLE_MEMORY_MANAGEMENT
```

---

## 三、两者共用的一个抽象（这是最值钱的）

**noa 和 memory 是同一个思路的两种尺度：**

| | noa（会话内） | memory（跨会话） |
|---|---|---|
| 存什么 | 消息块 | 事实笔记 |
| 存哪 | `archives/b6_tier2.md` | `memory/<slug>.md` |
| 上下文里放什么 | `<noa-archive path="..."/>` | `# Memory` 索引行 |
| 怎么取全文 | `read(path)` | `RecallMemory(slug)` |
| 老化 | tier 上升（越来越简） | `point-in-time note` 提示 |

**共同原则：**

```
上下文里只放「指针 + 一行摘要」
全文在磁盘，按需读回
压缩/沉淀只移动位置，不丢内容
```

**这条原则可以统一实现：**

```python
@dataclass
class Pointer:
    kind: str        # "archive" | "memory"
    id: str
    summary: str     # 一行摘要（进上下文）
    path: str        # 全文位置
    meta: dict       # tier/created/tags

def render_pointer(p: Pointer) -> str:
    if p.kind == "archive":
        return f'<noa-archive block="{p.id}" tier="{p.meta["tier"]}" range="{p.meta["range"]}" path="{p.path}"/>'
    return f"- {p.id}: {p.summary}"

def resolve_pointer(p: Pointer) -> str:
    return read_file(p.path)
```

---

## 四、可直接抄的 Python 骨架

### `core/memory.py`（约 120 行，先做这个）

```python
@dataclass
class Memory:
    slug: str
    body: str
    meta: dict          # {created, kind, tags}

MEM_DIR = "runs/memory"

def record(fact: str, kind: str, tags: list[str]) -> Memory:
    slug = slugify(fact[:40])
    m = Memory(slug, fact, {"created": now(), "kind": kind, "tags": tags})
    write(f"{MEM_DIR}/{slug}.md", render_frontmatter(m))
    rebuild_index()
    return m

def index_block() -> str:
    """进 system prompt 的内容——只放索引"""
    lines = [f"- {m.slug}: {first_line(m.body)}" for m in all_memories()]
    return "# Memory\nYou have persistent long-term memory. Index:\n" + "\n".join(lines) \
           + "\n\ncall RecallMemory to read full content, RecordMemory to save a durable fact."

def recall(query: str, k: int = 5) -> list[Memory]:
    ...  # tokenize + score + age_decay + top-k

def staleness_note(m: Memory) -> str:
    return f"(This memory is a point-in-time note from {m.meta['created'][:10]}, not live state)"
```

### `core/noa.py`（约 250 行，后做）

```python
@dataclass
class Block:
    id: str                 # b6
    tier: int               # 1..3
    range: tuple[str,str]   # ("m00012","m00160")
    path: str
    tokens_before: int
    tokens_after: int

def compress(blocks, lo, hi) -> tuple[Block, list[Block]]:
    """只压[lo,hi)范围内最低 tier 的块，高层原样返回。"""
    in_range = blocks[lo:hi]
    lowest = min(b.tier for b in in_range)
    targets = [b for b in in_range if b.tier == lowest]
    keep    = [b for b in in_range if b.tier != lowest]
    new_tier = min(lowest + 1, 3)
    summary = llm_summarize(targets, tier=new_tier)   # prompt 见规则 2
    path = write_archive(targets, summary, new_tier)
    return Block(next_id(), new_tier, span(targets), path, ...), keep

def nudge_or_not(tokens_used, window) -> str | None:
    if tokens_used / window < 0.60: return None       # 未到阈值
    return "上下文用量到 X%。现在压一段比等溢出被迫截断更好。"   # 建议语气
```

---

## 五、抄的顺序与验收

| 顺序 | 做什么 | 时间 | 验收 |
|---|---|---|---|
| **1** | `memory.py` | 1 天 | 存一条 → 下次启动 prompt 里有索引 → `recall` 能读回全文 → 老化提示出现 |
| **2** | `noa.py` 的块模型 + 归档 | 2 天 | 灌 100 条消息 → 生成 tier1 块 → 归档文件能 Read 回原文 |
| **3** | 压缩触发 + nudge | 1 天 | 到 60% 出提示；执行压缩后 tier1 变 tier2 |
| **4** | 逐层不混压 | 半天 | 已有 tier1+tier2 的区间，压一次只动 tier1 |

**先做 memory 的理由**：它开发期就能用——让 agent 记住“这个目标哪些点试过不通”，比压缩更早见效。

---

## 六、一句话

**noa 和 memory 的规则全在 prompt 文本里，已经完整挖到：noa 是“一次只压最低层、Tier3 是索引不是知识库”，memory 是“索引进 prompt、全文按需 recall、老化提示”。** 两者共用一条原则：**上下文只放指针和一行摘要，全文在磁盘按需读**。先做 memory（1 天见效），再做 noa（3 天）。
