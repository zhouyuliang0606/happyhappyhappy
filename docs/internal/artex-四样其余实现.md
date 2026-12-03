# ARTEX 另四样实现（案例 / 证据 / 重放 / 拦截）

> 来源：`db/schema.sql` 的表定义 + `server/repeater.go`（17KB）。
> 这四样都是"边界"的具体实现，而且**案例系统直接回答了"为什么一个洞没过"**。

---

## 一、案例系统（6 张表）：判重复的完整机制

### 表结构

```sql
finding_cases(                          -- 合并后的漏洞组
  id, task_id, origin_task_id,
  title, reason,                        -- 为什么归为一组
  severity, severity_reason,
  report,                               -- Markdown 详细报告
  version BIGINT,                       -- ★ 防并发覆盖
  report_version BIGINT,
  active BOOLEAN
)

finding_case_members(
  finding_id PRIMARY KEY,               -- ★ 一个 finding 只能属于一个 case
  case_id, joined_at
)

finding_case_events(                    -- 审计轨迹
  case_id, action, actor, reason, finding_ids JSONB
)

finding_case_suggestions(               -- 疑似重复建议
  task_id, left_id, right_id, title, reason, state,
  UNIQUE(left_id, right_id),            -- ★ 防重复建议
  CHECK(left_id < right_id)             -- ★ A-B 和 B-A 只存一条
)

finding_case_blocks(                    -- 明确不合并的黑名单
  left_id, right_id, reason,
  PRIMARY KEY(left_id, right_id), CHECK(left_id < right_id)
)

finding_case_review_runs(               -- AI 审核任务
  conversation_id PRIMARY KEY, task_id, state, error
)
```

### 五个设计点

| # | 设计 | 为什么 |
|---|---|---|
| **1** | `finding_case_members.finding_id` 是 **PK** | 一个 finding 只能属于一个 case，从结构上防止"一个洞进了两个组" |
| **2** | `suggestions` 有 `CHECK(left_id < right_id)` | A-B 和 B-A 只存一条，省一半存储也省一半比较 |
| **3** | **`blocks` 表是黑名单** | 已经判过"这俩不是重复"的，**永不再建议**——防反复骚扰 |
| **4** | `version` + `report_version` | 并发写时检测冲突（读到的 version 变了就重读） |
| **5** | `events` 记录 action/actor/reason | 谁在什么时候、为什么把两个洞合并了 |

### 0.3.32 的关键变化

> 漏洞合并改为由 AI 自动判断并直接完成（#189）：**取消人工勾选与待确认建议步骤**，
> 停用 `suggest_finding_merge` 工具并移除「疑似重复分组 · 待确认」人工确认卡片；
> **Reporter 依据根因证据直接归并或保持独立**，
> `complete_finding_case_review` 验收结论收敛为 `merged` / `independent`。

**它从"人勾选确认"改成"AI 直接判"，但保留了两个东西：**
- `blocks`（黑名单）—— AI 判过的不会被推翻反复
- `events`（审计）—— 判了什么都记下来

### 对我们直接相关

**"一个洞没过"里最常见的判定是 `duplicate`（重复）。** 这个机制告诉我们：

```
判重的三个必要条件：
  ① 同一个端点 + 同一个参数（suggestions 的 left/right）
  ② 同一个根因（reason 字段，不是"看起来像"）
  ③ 不在 blocks 黑名单里（已经判过不重复的不再比）
```

**我们现在完全没有这套东西**——judge 只判 `confirmed/inconclusive/not_vuln`，判不了"这跟上次那条是不是同一个"。

**建议抄最小版（2 张表）：**

```sql
finding_case(id, title, root_cause, severity, version)
finding_case_member(finding_id PK, case_id)     -- 一个洞一个组
-- 可选：finding_case_block(left_id, right_id, reason)
```

---

## 二、证据绑定（3 张表）：报告的证据链

### 表结构

```sql
traffic_evidence_snapshots(             -- 不可变快照
  id TEXT PRIMARY KEY,                  -- 自定义 ID，不是自增
  source_traffic_id, captured_at,
  url, method, status, content_type,
  req_head, resp_head,                  -- ★ 只存头
  req_hash, resp_hash,                  -- ★ 哈希
  req_len, resp_len,
  unreferenced_at                       -- ★ 无引用时标记，用于清理
)

finding_traffic_bindings(               -- 绑定
  finding_id, snapshot_id,
  role TEXT DEFAULT 'supporting',        -- 证据角色
  position INTEGER,                     -- ★ 复现顺序
  note,
  UNIQUE(finding_id, snapshot_id)
)

finding_retests(                        -- 复测
  finding_id, status,                   -- pending/running/completed/failed/stopped
  verdict,                              -- ''/reproduced/fixed/inconclusive
  snapshot JSONB,                       -- ★ 复测时的现场快照
  summary, evidence, error
)
```

### 三个设计点

| # | 设计 | 为什么 |
|---|---|---|
| **1** | 快照**只存 head + hash + len**，body 另存 | 证据表不膨胀；`resp_hash` 可校验完整性 |
| **2** | binding 有 **`position`** | 证据要按**复现顺序**排——"先看 A 再看 B"和反过来是两个故事 |
| **3** | `unreferenced_at` | 没有 finding 引用时标记时间，之后可清理（不立即删，留观察期） |

**`position` 这个字段很关键，我原来的设计漏了**。报告里"复现步骤 1/2/3"对应的证据必须有序。

---

## 三、Repeater（17KB）：本身是个 SSRF 入口

### 关键函数

```go
repeaterHopByHop        // 逐跳头过滤（Connection/Keep-Alive/Proxy-*）
parseRepeaterURL        // 保留原始 request-target，不重新规范化
repeaterTransport(useRecordingProxy, insecure)
repeaterAllowLocal()    // 是否允许访问内网
repeaterCheckURL(u)     // URL 层检查
repeaterIsBlockedDialIP(ip)     // IP 层检查
repeaterBlockSensitiveDial()    // dial 时阻断
repeaterRedactError(err)        // 错误脱敏
```

### 三层 SSRF 防护（这是核心）

```
① URL 层：repeaterCheckURL
   检查 scheme、host 是否为敏感地址

② dial 层：repeaterIsBlockedDialIP + repeaterBlockSensitiveDial
   在真正建立连接时再检查 IP
   ★ 防 DNS rebinding —— 解析时是公网 IP，连接时变成 127.0.0.1

③ 错误脱敏：repeaterRedactError
   错误信息里不泄露内部地址
```

**DNS rebinding 防护必须做在 dial 层**，只在 URL 解析时检查是无效的——这是经典坑。

### 逐跳头过滤

```go
var repeaterHopByHop = map[string]struct{}{
    // Connection, Keep-Alive, Proxy-Authenticate, Proxy-Authorization,
    // TE, Trailer, Transfer-Encoding, Upgrade ...
}
```

**重放时这些头必须去掉**，否则会污染目标连接。

### 0.3.31 的修复（很重要）

> 修复请求重发器将原始请求目标重新解析并规范化 URL 的问题（#163）：
> 前后端**拆分 scheme/authority 与原始 request-target**，
> 避免查询串特殊字符被自动百分号编码或 `../` 路径段被折叠。

**它踩的坑**：把用户发的原始报文重新 parse 再拼 URL，导致：
- `?a=%2Fb` 被二次编码成 `?a=%252Fb`
- `/api/../admin` 被折叠成 `/admin`

**两个都是误测**（你测的不是目标真正收到的请求）。

**对我们的启发**：重放/探测必须**保留原始 request-target 字符串**，不能重新构造 URL。

---

## 四、intercept_rules：规则引擎 + 超时降级

### 表结构

```sql
intercept_rules(
  name, enabled, priority,
  match_target TEXT CHECK (IN ('tool_name','tool_input')),   -- 匹配什么
  match_type   TEXT CHECK (IN ('string','regex')),           -- 怎么匹配
  pattern      TEXT,
  action       TEXT CHECK (IN ('allow','deny','ask')),       -- ★ 三态
  message      TEXT,
  timeout_enabled BOOLEAN DEFAULT true,                      -- ★
  timeout_seconds INTEGER DEFAULT 60,                        -- ★
  timeout_action  TEXT DEFAULT 'deny'                        -- ★ 超时降级
)
```

### 三个设计点

**① `action` 是三态，不是两态**

| action | 含义 |
|---|---|
| `allow` | 直接放行 |
| `deny` | 直接拒 |
| **`ask`** | **挂起，等人批** |

**我之前从二进制只挖到"13 条规则默认 allow"，没挖到 ask 这一态。** 有 ask 才能做"高危操作挂起等审批"。

**② 超时降级：`timeout_action` 默认 `deny`**

```
规则命中 ask → 挂起等人 → 等 60 秒没人批 → 自动 deny
```

**"超时默认拒绝"是正确的默认值**——比"超时放行"安全一个数量级。

**③ `match_target` 区分工具名和工具输入**

```
tool_name  匹配：Bash / Write / Edit
tool_input 匹配：命令内容、文件路径
```

**这条我之前的"禁写清单"漏了**——只匹配输入不匹配工具名，就拦不住"用 Write 工具写文件"这类。

**④ 0.3.30 的修复（安全漏洞）**

> 命令拦截除匹配原始工具输入 JSON 外，也匹配**解码后的嵌套字符串值**，
> 修复换行、制表符和转义引号导致危险命令漏拦的问题。

**这就是"被绕过"的具体案例**：agent 把 `; rm -rf` 写成 `";\nrm\t-rf"`。

---

## 五、四样东西的取舍

| 项 | 抄什么 | 成本 | 优先级 |
|---|---|---|---|
| **案例系统** | 最小版 2 表（case + member）+ blocks 黑名单 | 低 | **P0**（判重复必需） |
| **证据绑定** | `position` 字段 + 快照只存 head/hash | 极低 | **P0**（一个字段的事） |
| **Repeater** | 三层 SSRF 防护 + 保留原始 request-target | 中 | P1 |
| **拦截规则** | `ask` 三态 + `timeout_action=deny` + `match_target` | 低 | **P0**（我们现在的禁写清单只有两态） |

---

## 六、一句话

**这四样里，`position` 一个字段、`ask` 一个枚举值、`timeout_action=deny` 一个默认值，都是"知道就能加、不知道就漏"的东西；而案例系统的 6 张表回答了你最关心的问题——`duplicate` 判定需要"成员的唯一性 + 根因比对 + 黑名单"三件套，我们现在一条都没有。**
