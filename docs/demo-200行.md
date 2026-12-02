# Demo：200 行跑通一条规则

> 目的：**在写任何架构之前，先证明判定逻辑能跑。**
> 产物：输入一个 URL，输出一份能给人看的 `report.md`，里面有真实的证据链。
> 时间：1 天。

---

## 一、目标

```bash
python demo/preflight.py --url https://example.com
```

```
runs/20261203-023000/
├── evidence/
│   ├── ev-001.json       # 请求 + 响应 + sha256
│   └── base-001.json     # 随机路径基线
└── report.md             # 报告
```

**做到这一步，你就能回答三个问题**（见 §七）。

---

## 二、这 200 行不做什么

| 不做 | 为什么 | 什么时候加 |
|---|---|---|
| 不读 YAML 规则 | 规则写死在代码里，省掉解析和 schema 校验 | 有 3 条规则且开始重复时 |
| 不建数据库 | 写 JSON 文件，省掉 18 张表 | 需要跨 run 查询时 |
| 不调 LLM | 纯规则判定，省掉所有不确定性 | 规则判不了的时候 |
| 不做状态机 | 一次跑完，不做断点续跑 | 任务超过 5 分钟 |
| 不做去重 | 只跑 2 条规则不会重复 | 规则超过 10 条 |
| 不做并发 | 串行跑，速度够 | 接口超过 100 个 |
| 不做配置校验 | 命令行参数就两个 | 配置超过 5 个字段 |

**每加一样，失败点翻倍。** 200 行能跑通，比 2000 行跑不通强得多。

---

## 三、六个增量步骤（每步都能跑）

**不要一次写完 200 行。** 每步都跑一次，出错立刻知道在哪。

| 步 | 加什么 | 累计行数 | 跑起来看到什么 |
|---|---|---|---|
| **1** | `main()` + 一次 GET + `print(status)` | ~25 | 打印 `200` |
| **2** | 证据落盘（写 `evidence/ev-001.json`） | ~45 | 磁盘上有文件，含 raw resp |
| **3** | 基线采样（3 次随机路径，取 sha256） | ~70 | 打印基线的 status/bytes/sha256 |
| **4** | 判定函数 `judge_hsts()` | ~95 | 打印 `confirmed` 或 `not_vuln` |
| **5** | 报告渲染 `render_report()` | ~130 | 打开 `report.md` 能看到一段话 |
| **6** | 第二条规则 `judge_git()` | ~200 | 报告里有两条结论 |

**每步跑通再进下一步。** 到第 4 步时你已经能验证"判定对不对"，第 6 步才谈"多规则"。

---

## 四、文件骨架（函数级）

单文件 `demo/preflight.py`，内部按职责分区。**一个文件，不分模块**——demo 阶段分文件会引入 import 和路径问题，增加失败点。

```python
#!/usr/bin/env python3
"""preflight demo: 200 行跑通两条规则并出报告。

用法:
    python demo/preflight.py --url https://example.com
"""
# ─── 1. 常量（~8 行）─────────────────────────────────
UA = "Mozilla/5.0 (preflight-demo)"
TIMEOUT = 10
RANDOM_PATHS = 3            # 基线采样次数

# ─── 2. 数据结构（~20 行）────────────────────────────
@dataclass
class Evidence:
    id: str
    kind: str               # "probe" | "baseline"
    method: str
    url: str
    status: int
    bytes: int
    req_headers: dict
    resp_headers: dict
    body_sha256: str
    body_preview: str       # 前 500 字符
    ts: str

@dataclass
class Finding:
    id: str
    rule: str
    title: str
    severity: str           # critical | high | medium | low
    verdict: str            # confirmed | not_vuln | inconclusive
    evidence_id: str
    reason: str

# ─── 3. HTTP（~20 行）────────────────────────────────
def fetch(url, method="GET"):
    """返回 (status, headers, body_bytes)，失败返回 None。"""
    # httpx.get(url, headers={"User-Agent": UA}, timeout=TIMEOUT, verify=True)
    # 捕获异常 → 返回 None（不要抛，让上层判 inconclusive）

def sha256(b: bytes) -> str:
    # hashlib.sha256(b).hexdigest()

# ─── 4. 基线（~25 行）────────────────────────────────
def take_baseline(base_url) -> dict:
    """采 3 个随机路径，返回最常见的 (status, bytes, sha256)。

    为什么需要：很多站的 404 返回 200 + 软 404 页面。
    不采基线，所有"200"都可能是错误页。
    """
    # for i in range(RANDOM_PATHS):
    #     path = "/" + secrets.token_hex(8)      # 随机 16 字符
    #     fetch(base_url + path) → 记录
    # 取 3 次里 status+bytes 都相同的那组作为基线

def is_baseline_like(resp, baseline) -> bool:
    """响应是否与基线同形（= 软404/未部署）。"""
    # return resp.status == baseline["status"] and resp.sha256 == baseline["sha256"]

# ─── 5. 规则（~55 行，两条）──────────────────────────
def check_hsts(ctx) -> Finding:
    """规则 1: 响应头缺 Strict-Transport-Security。

    为什么这条适合 demo：
    - 一次 GET，零副作用（tier=R）
    - 不需要账号
    - 判定纯看 header，无歧义
    """
    # resp = fetch(url)
    # if "strict-transport-security" not in headers:
    #     verdict = "confirmed"
    # else:
    #     verdict = "not_vuln"

def check_git(ctx) -> Finding:
    """规则 2: /.git/HEAD 可访问。

    为什么这条适合 demo：
    - 演示"必须对比基线"（很多站的软404 会让 /.git/HEAD 返回 200）
    - 演示"看内容而不只看状态码"
    """
    # resp = fetch(url + "/.git/HEAD")
    # ① 状态码不是 200 → not_vuln
    # ② 与基线同形 → not_vuln（软404）
    # ③ body 以 "ref: refs/" 开头 → confirmed
    # ④ 其它 → inconclusive

# ─── 6. 证据落盘（~20 行）────────────────────────────
def save_evidence(ev, run_dir) -> str:
    """写 evidence/<id>.json，返回 id。"""
    # 字段：id/kind/method/url/status/bytes/req_headers/resp_headers/
    #       body_sha256/body_preview/ts

# ─── 7. 报告（~30 行）────────────────────────────────
def render_report(url, findings, evidences, baseline) -> str:
    """渲染 markdown。格式见 §五。"""

# ─── 8. 编排（~25 行）────────────────────────────────
def main():
    # argparse → --url
    # run_dir = runs/<YYYYmmdd-HHMMSS>/
    # baseline = take_baseline(url)
    # for check in (check_hsts, check_git):
    #     finding = check(ctx) → save_evidence → 收集
    # 写 report.md
    # print 摘要 + 退出码

if __name__ == "__main__":
    main()
```

---

## 五、报告格式（照这个写）

```markdown
# preflight report

| 项 | 值 |
|---|---|
| 目标 | https://example.com |
| 时间 | 2026-12-03T02:30:00+08:00 |
| 规则数 | 2 |
| 结论 | 1 confirmed / 0 inconclusive / 1 not_vuln |

## 摘要

发现 1 个问题，最高级别 medium。

## 结论

### 1. [medium] 未启用 HSTS

- **规则**：`hdr.missing.hsts`
- **证据**：`ev-001`
- **理由**：响应头不含 `Strict-Transport-Security`，攻击者可在降级链路劫持会话

**未成立**：

- `exposure.git` — `/.git/HEAD` 返回 404（与基线不同，确认为真实 404）

## 证据

### ev-001 · probe

```
GET https://example.com/
→ 200  1256 bytes  sha256:3a7f9c1b...
```

响应头（节选）：

```
content-type: text/html; charset=utf-8
server: nginx/1.24.0
```

### base-001 · baseline

```
GET https://example.com/a3f9c2d1e8b74f60
→ 404  176 bytes  sha256:9b2e4d71...
```

> 基线用途：任何响应与它同 sha256 时判为"软 404"，不计数。
```

**关键：每条结论必须能追到 `evidence_id`。** 这是报告能被人信的唯一理由。

---

## 六、两条规则的判定逻辑（照这个写）

### `hdr.missing.hsts`（最简单，先写这条）

```python
def check_hsts(ctx):
    r = fetch(ctx.url)
    if r is None:
        return Finding(verdict="inconclusive", reason="目标不可达")
    if ctx.url.startswith("http://"):
        return Finding(verdict="not_vuln", reason="非 https，HSTS 不适用")
    if "strict-transport-security" not in r.headers:
        return Finding(verdict="confirmed", reason="响应头缺 HSTS")
    return Finding(verdict="not_vuln", reason="已启用")
```

**注意第二行**：`http://` 站点判 HSTS 是错的。这就是"规则要写前置条件"的例子。

### `exposure.git`（演示基线为什么必要）

```python
def check_git(ctx):
    r = fetch(ctx.url + "/.git/HEAD")
    if r is None:
        return Finding(verdict="inconclusive", reason="不可达")

    # ① 与基线同形 → 软 404
    if is_baseline_like(r, ctx.baseline):
        return Finding(verdict="not_vuln", reason="响应与基线同形（软 404）")

    # ② 状态码不对 → 不是 200
    if r.status != 200:
        return Finding(verdict="not_vuln", reason=f"返回 {r.status}")

    # ③ 内容特征
    head = r.body[:100]
    if head.startswith(b"ref: refs/"):
        return Finding(verdict="confirmed", reason="返回 git HEAD 引用")

    # ④ 200 但不是 git 内容 → 判不了
    return Finding(verdict="inconclusive", reason="200 但内容不匹配 git HEAD 格式")
```

**第 ① 步是关键**：没有基线，任何返回 200 的站都会被误报。这就是你 81 条矩阵里那 10 条误判的成因。

---

## 七、跑通后你要回答的三个问题

这三个问题的答案，会直接改 PRD：

| # | 问题 | 怎么验 | 会影响什么 |
|---|---|---|---|
| **1** | 基线到底有多大用？ | 把 `is_baseline_like` 那行注释掉，重跑，看结论变了没 | 决定采集阶段要不要强制存 baseline |
| **2** | 报告能不能给人看？ | 发给一个同事，问"你看得懂吗、信吗" | 决定报告模板要不要改 |
| **3** | 哪些抽象是多余的？ | 写完发现某段代码从没被调用 | 直接删，别留着"以后可能用" |

**第 2 个最重要。** 如果同事说"看不懂"，说明证据链不够——这比跑 100 条规则有价值。

---

## 八、验收标准（五条）

- [ ] `python demo/preflight.py --url https://example.com` 能跑完不报错
- [ ] `runs/<ts>/report.md` 存在，含至少一条结论
- [ ] 每条结论都能通过 `evidence_id` 找到对应 JSON
- [ ] **连跑两次，结论完全一致**（幂等）
- [ ] 拿一个**已知开着 HSTS** 的站跑（如 `https://github.com`），结论应为 `not_vuln`

第五条是防"只会报有洞"的开关：**如果对 github 也报 HSTS 缺失，说明你的判定写错了。**

---

## 九、跑通之后的演进路径

每一步都因为"上一版暴露了问题"才做，不是因为"架构应该是这样"：

```
200 行（2 条规则，写死）
  ↓ 发现问题：两条规则已经有大段重复代码
规则抽成函数 + 注册表（+50 行）
  ↓ 发现问题：改阈值要改代码
规则外置到 YAML（+100 行）
  ↓ 发现问题：跑 20 条规则时有 3 条重复报同一漏洞
加 dup_key 去重（+40 行）
  ↓ 发现问题：跑 5 分钟断网了要重来
加 state.json 断点续跑（+80 行）
  ↓ 发现问题：接口 200 个，串行跑 20 分钟
加并发 + 限速（+60 行）
  ↓ 到这一步，才轮到 PRD 里的四层判定、仲裁队列、Web UI
```

**到"规则外置到 YAML"这一版，你已经有了 `core/` 的雏形。** 后面接 Fastify / Vue 才有意义。

---

## 十、一句话

**这 200 行不是为了"有个 demo 能演示"，是为了让 PRD 里的假设挨一次现实的打。** 跑完之后你会发现：基线比想象的重要、报告比想象的难写、而有几个精心设计的抽象（四层判定、18 张表、三级压缩）在第一版里根本用不上——那正是它们的价值被验证的时刻。
