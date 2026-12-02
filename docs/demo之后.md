# Demo 之后：真实校准

> 接上文 [Demo 200 行](demo-200行.md)。
> 这一阶段的产物**不是代码，是三个数字**：误报率、超时率、报告可读性。
> 时间：1–2 天。产出约 100 行代码，但改了 5 处设计。

---

## 为什么不能直接加规则

demo 跑通只证明"能跑"，不证明"判得对"。

```
demo 跑通        = 一次成功的请求 + 一次成功的判定
判得对           = 20 次请求里，误报 0 次、漏报 0 次
```

**这两件事之间隔着一整个校准阶段。** 跳过它直接加规则，等于在没调零的秤上称东西。

---

## 第 0 步 · 过验收（5 分钟）

### 反向验证（最重要）

```bash
python demo/preflight.py --url https://github.com
```

github 开着 HSTS，结论必须是 `not_vuln`。

> **如果也报"缺 HSTS"，说明判定写反了。**
> 这个问题比漏报危险得多——漏报只是少发现，误报会毁掉整份报告的可信度。

### 幂等

```bash
python demo/preflight.py --url https://example.com
python demo/preflight.py --url https://example.com
diff <(grep -v 时间 runs/*/report.md) <(...)   # 结论部分应完全一致
```

### 基线生效

```bash
# 找一个返回软 404 的站（很多中小站都是）
python demo/preflight.py --url https://<软404站>/
# 看 report.md 里 exposure.git 是否判了 not_vuln 且理由含"与基线同形"
```

三条都过，才进第 1 步。

---

## 第 1 步 · 批量跑 20 个目标（半小时）

**这一步是整份文档的核心。不要跳过，不要加规则，就跑 20 次。**

### 目标怎么选（四类各 5 个）

| 类 | 例子 | 为什么选 |
|---|---|---|
| **大厂** | github.com / aliyun.com / bytedance.com | 已知配置规范，**应该全部 not_vuln**——这是误报检测器 |
| **中小站** | 随便搜的政企/学校/医院官网 | 配置混乱，**应该有真命中**——这是真阳性检测器 |
| **已知有洞的** | 你自己测过的目标 | 有标准答案，验证判定准确度 |
| **特殊** | http:// 站点、会超时的、有 CDN 的 | 触发边界分支 |

**每类都要有。** 全跑大厂测不出真阳性；全跑中小站测不出误报。

### 跑

```bash
mkdir -p calib
for u in $(cat targets.txt); do
  echo "=== $u" | tee -a calib/run.log
  python demo/preflight.py --url "$u" 2>&1 | tail -5 | tee -a calib/run.log
done
```

### 记这张表（直接复制）

```markdown
| # | 目标 | 类 | HSTS | .git | 耗时 | 备注 |
|---|---|---|---|---|---|---|
| 1 | github.com | 大厂 | not_vuln | 404→not_vuln | 0.8s | 正确 |
| 2 | aliyun.com | 大厂 | not_vuln | ? | 1.2s | |
| 3 | xxx.gov.cn | 中小 | confirmed | 软404→not_vuln | 3.1s | 基线起作用 |
| 4 | http://xxx.cn | 特殊 | not_vuln | ? | 超时 | 见问题 3 |
| 5 | yyy.edu.cn | 中小 | confirmed | **confirmed** | 2.0s | ★需人工验证 |
```

### 三个必然暴露的缺陷

跑 20 次，这三条一定至少中一个：

| # | 缺陷 | 表现 | 根因 |
|---|---|---|---|
| **1** | **UA 被封** | 某站返回 403/503 | 默认 UA 被 WAF 拦；你可能误判成 not_vuln |
| **2** | **重定向没跟** | 拿到 301 而不是最终页 | `httpx` 默认跟，但 `follow_redirects` 要显式开 |
| **3** | **超时设置不对** | 某站 15 秒才响，10 秒判 inconclusive | 慢站被判成"判不了"，看起来像"没问题" |

**这三条在单站点测试里永远发现不了。** 这就是为什么必须跑 20 次。

---

## 第 2 步 · 按结果分三个分支（关键决策点）

跑完看统计，下一步完全不同。**不要照计划走，照数据走。**

### 分支 A · `.git` 报了 5 个以上

**判断**：大概率是软 404 没排除干净。

**动作**：**先修基线逻辑，不要加规则。**

```python
# 现在的判定
if is_baseline_like(r, baseline):       # 只比 status + sha256
    return not_vuln

# 改进：加多重判据
if is_baseline_like(r, baseline):
    return not_vuln
# ① 状态码是 200/403/404 但 body 长度与基线差 < 10% → 疑似同款错误页
if abs(len(r.body) - baseline["bytes"]) / max(baseline["bytes"], 1) < 0.1:
    return inconclusive                  # 不硬判
# ② body 里有 WAF 特征
if any(k in r.body for k in (b"Access Denied", b"Request blocked", b"拦截")):
    return inconclusive
```

**验证**：逐个人工确认那 5 个，有几个是真的。

> 如果 5 个里有 4 个是假的 → 你的基线逻辑有问题
> 如果 5 个里有 3 个是真的 → 恭喜，这是真实战果

### 分支 B · 20 个站 0 个报

**判断**：规则太弱，或目标选得太"正规"。

**动作**：换目标，**别急着加规则**。

```
把"大厂 10 个 + 中小站 10 个"调成"中小站 15 个 + 大厂 5 个"
再跑一遍
```

如果换成中小站还是 0 个命中 → 说明规则本身的判定条件太严（比如 `.git/HEAD` 要求 `ref: refs/` 开头，很多站返回的是压缩后的二进制）。

### 分支 C · 3 个以上超时/被封

**判断**：网络层没处理好。**这是采集问题，不是判定问题。**

**动作**：加最小网络层处理（约 40 行）

```python
UA_POOL = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 ...",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) ...",
]
def fetch(url, retries=2):
    for i in range(retries + 1):
        try:
            return httpx.get(url, headers={"User-Agent": random.choice(UA_POOL)},
                             timeout=15, follow_redirects=True, verify=True)
        except httpx.TimeoutException:
            if i == retries: return None
        except httpx.HTTPError:
            if i == retries: return None
```

**注意 `follow_redirects=True`** —— 默认是 `False`，这是最容易踩的一脚。

> **最危险的误判**：被 WAF 拦了返回 403，程序判 `not_vuln`，你以为测过了。
> 这是静默漏报的源头。**403 应该判 `inconclusive`，不是 `not_vuln`。**

---

## 第 3 步 · 回答三个问题（1 小时）

跑完 20 个，这三个问题才有答案。

| # | 问题 | 怎么验 | 影响什么 |
|---|---|---|---|
| **1** | 基线到底多大用？ | 注释掉 `is_baseline_like` 那行，重跑 20 个，对比误报数 | 采集规范：baseline 从"建议"变"强制" |
| **2** | 报告能不能给人看？ | 把一份 `report.md` 发给同事，问"看得懂吗、信吗" | 报告模板：补什么字段 |
| **3** | 哪些抽象多余？ | 找出从没被调用的函数 | 直接删，别留"以后可能用" |

**第 1 个问题给的是数字**（比如"有基线误报 1 个，没基线误报 7 个"），这个数字会写进 PRD。

**第 2 个问题最重要。** 同事说"看不懂"比跑 100 条规则有价值——那说明证据链不够，不是规则不够。

---

## 第 4 步 · 加第 3–5 条规则（半天）

这时才谈"规则注册表"，因为**有 3 条规则了，重复代码已经很明显**（`fetch` + `judge` + `save_evidence` 三段都在复制）。

### 选规则的标准

| 加什么 | 为什么 | 候选 |
|---|---|---|
| 一条 **R 档**（只读） | 验证零副作用规则批量跑 | `exposure.env`、`hdr.missing.csp` |
| 一条 **P 档**（探测） | 验证"需要构造请求"的路径 | `authz.anonymous.access`（不带凭据请求，看 200/401） |
| **一条负样本规则** | **验证不会误报** | 见下 |

### 负样本规则（最容易被忽略）

```python
def check_negative_control(ctx):
    """负样本：请求一个必然不存在的路径，必须判 not_vuln。

    如果这条规则报了 confirmed，说明判定逻辑漏了基线对比。
    它是规则库的"体检项"，每次跑都带上。
    """
    r = fetch(ctx.url + "/" + secrets.token_hex(12))
    if is_baseline_like(r, ctx.baseline):
        return Finding(verdict="not_vuln", reason="负样本正常")
    return Finding(verdict="inconclusive", reason="负样本与基线不同，判定可能有误")
```

**规则库要能证明"该报的没报"，不只是"报了"。** 这条规则是这个证明。

---

## 第 5 步 · 规则外置 YAML（一天）

### 触发条件（出现才做，不出现不做）

```
改一个阈值 → 要改代码 → 要重启 → 要重跑 20 个目标才能验证
```

**这个循环跑 3 次，就该外置了。** 没跑到 3 次就外置，是提前优化。

### 外置要做的三件事

1. 规则从 `if/else` 变成 YAML 的 `judge:` 表达式
2. 写一个最小求值器（约 80 行，别引 DSL 库）
3. 加 schema 校验（防写错字段名）

**验收**：`rules/hdr.missing.hsts.yaml` 能完全替代代码里的 `check_hsts()`，且输出一致。

---

## 第 6 步 · 加 state.json（半天）

### 触发条件

```
跑 20 个目标要 10 分钟 + 中途断网要全重来
```

### 最小实现

```json
{
  "run_id": "20261203-023000",
  "url": "https://example.com",
  "steps": [
    {"id": "baseline", "status": "done"},
    {"id": "hdr.missing.hsts", "status": "done"},
    {"id": "exposure.git", "status": "running"}
  ]
}
```

启动时读 state，跳过 `done` 的。

**验收**：跑到一半 `Ctrl-C`，重启后从断点继续，已完成的 step 不重跑。

---

## 什么时候可以接 Fastify / Vue

**判断标准只有一条：**

> 你能不能把 `python demo/preflight.py --url X` 这行命令，**原封不动**包进一个 HTTP 接口，而不需要改 core 的任何一行？

| 结果 | 说明 | 动作 |
|---|---|---|
| 能 | core 和输出已解耦 | 接 UI |
| 不能（要改 core） | core 还和 CLI 耦合 | 先把 CLI 参数改成函数参数，输出改成 JSONL |

这也正是 PRD 那条红线：**删掉 api 和 web，core 还能跑。**

---

## 不要做的事（这一阶段）

| 别做 | 为什么 |
|---|---|
| 别加 LLM 判定 | 规则还没校准好，加 LLM 只会让"判错的责任"说不清 |
| 别加数据库 | 20 个目标的 JSON 文件够用 |
| 别做 UI | core 还没稳定，UI 会跟着改三遍 |
| 别写更多文档 | 这一阶段需要的是数据，不是设计 |
| 别优化性能 | 20 个目标 10 分钟，能忍 |

---

## 阶段验收（六条）

- [ ] 20 个目标跑完，统计表填完整
- [ ] 大厂目标（github 等）**全部 not_vuln**
- [ ] 至少 1 个真阳性，且人工确认过
- [ ] 误报（报了但人工否定）≤ 2 个
- [ ] 超时/被封 ≤ 3 个，且都判 `inconclusive` 不是 `not_vuln`
- [ ] 报告给至少 1 个人看过，并收到"哪里看不懂"的具体反馈

**六条过完，你才有资格说"这套判定能用"。**

---

## 一句话

**这一阶段最反直觉的地方：产出 100 行代码，但改的是 5 处设计。** 20 次真实运行会告诉你：基线比想象的重要、403 比 404 危险、而"报告能不能给人看"这个问题的答案，会推翻你一半的报告模板。
