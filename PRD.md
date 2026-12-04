# PRD：半黑盒上线前自测平台

> 版本 v1.4 ｜ 状态：设计收口版
>
> **v1.4 变更**（设计收口与一致性对齐）：
> 1. **修正 v1.3“3 天 4.3M 上下文”过度假定**：bounty 与深度自测定位修正为 **“快检（5–30 分钟确定性扫盘）+ 深度攻坚（1–4 小时，支持跨天暂停/`resume`）”**。上下文以 **Tier 1 无损归档 + 业务对象摘要（`compactFinding`）+ 跨会话 `memory`** 为核心（Tier 2/3 连续蒸馏降为可选，不作为默认硬门槛）。
> 2. **打通双引擎主流程（§9）**：合并前半部「W1→W2→W3 规则流水线」与后半部「探索图循环」——**Phase 1 确定性扫盘**先跑完已知面与 AuthProbe 矩阵，产出初始 `surface` + `fact` + `finding`；**Phase 2 按需探索补漏**再由 `planner`/`worker` 在探索图上深挖；两阶段共用同一套 `judge` 工具 → `finding_case` 判重 → 仲裁 → 报告。
> 3. **统一角色与接口口径（§15.5）**：彻底对齐为 **3 个 Agent 角色（`goals_init` 仅首轮拆解 + `planner` 规划 + `worker` 执行）+ 1 个确定性工具（`judge`，替代 `verifier` agent）+ 工作台 6 种人工操舵（`mainagent` 职责吸收进工作台，不再独立成对话 agent，不设 `sidequestion`）**。
> 4. **统一技术栈、档位、速率与数据模型**：清理 §16 残留的 FastAPI 描述，全篇统一 **Fastify + TS + Python + SQLite**；全篇统一四档 **`R / P / W / D`**（清理残留 `C`/`L3`）；对齐 bounty `max_rps`（默认 5、可配置上限 30 受熔断约束）；统一 §8 数据模型口径（吸收 `exploration_node` 单表 7 类节点、9 态 `finding`、`finding_case` 判重、`intercept_rule` 三态与 `position` 证据序）；补入 **Token 失效健康检查、W 档回滚失败兜底、去重判重** 三条边界协议（§5.9），并回流 `docs/internal/` 对 §5.7/§5.8/§14 的修正。
>
> **v1.3 变更**（心跳唤醒 + 通知）：
> §15.7 侧问改为**不要**；新增 §15.18 唤醒机制（事件驱动为主 + 可选巡检兜底 + 单调水位线防重复）；新增 §16.8 通知（六渠道 + realtime/digest）。（注：原“8 小时 × 3 天”量级假定已在 v1.4 修正为 1–4 小时可断点续跑。）
>
> **v1.2 变更**（身份层数据模型）：
> §8 新增 `account`（账号池，含 profile 标识画像）与 `probe`（探测单元，把 N 个请求绑成一组对照）；
> `evidence` 加 `probe_id` / `session_role` / `step_index` 三列。表数 14 → 16。
> 起因：schema 里零身份相关，导致越权判定拿不到对照组数据，只能退回看状态码（误报源）。
> 补这三样只需 40 行 SQL，但不补 `probe.py` 写出来没地方存。
>
> **v1.1 变更**（越权检测引擎：四档 + 身份替换重放）：
> §5.1 三档改**四档**（R / P / **W 可清理写** / D 破坏性），W 档必须声明回滚协议；
> §5.1.1 新增「约束强度按 profile 放开」（bounty 下 W 免审、替换 30 次、枚举 20 个、rps 30）。
> 起因：20 目标校准误报 6→0 但只产出 8 条 HSTS（submittable 1 分），证明引擎只会匿名测配置。
> 配套 `docs/internal/越权检测引擎设计.md`（身份替换重放 + AuthProbe 四步法 + 垂直越权三路径）。
>
> **v1.0 变更**（探索架构：开放式但终点固定）：
> §4.1 加 W4 探索模块、§4.2 改为"不做利用与后渗透"并点明"探索空间与红队一致"；
> §15 新增 15.13 探索循环（候选四来源 + expected_value 排序）、15.14 intent 模型
> （**只有四类 kind，没有 exploit/escalate/lateral/persist**）、15.15 证明即止
> （分界线在验证之后 + 四条理由）、15.16 停止条件六条、15.17 与 ARTEX 对照（抄哪停哪）。
> §8 加 intent 表。
>
> **v0.9 变更**（新增执行中干预：插话）：
> §5.8 新增——§5.7 是判定后仲裁（裁判），本节是执行中干预（指挥）。
> 含三步机制（暂停→注入→恢复）、两级中断（软插话/硬叫停）、
> 七条状态检查、消息四约束、intervention 审计表（含 effect 回填）。
> §8 加 intervention 表。
>
> **v0.8 变更**（TS + Python 双栈，端口改 5090）：
> §9 技术选型改为双栈——Node 管状态（Fastify + TS：队列/状态/DB/报告/UI），
> Python 管计算（无状态 CLI，JSONL 输出：采集/规则/判定）。
> 加三条架构红线：Python 不碰 DB / core 可独立跑 / 删掉 api+web 仍能完成扫描。
> 服务端口 8000 → **5090**。配套 deploy/Dockerfile 改双 runtime 多阶段构建。
>
> **v0.7 变更**（定为单机版，明确技术栈）：
> §4.2 明确砍掉用户系统/登录/RBAC/SaaS；§9 技术选型定案（Python 3.11 + FastAPI + Vue 3 +
> **SQLite 默认** + Docker Compose），加"core/api/web 分层红线"；新增 §16 部署形态
> （两容器 / 127.0.0.1 无认证 / 三卷持久化 / 镜像体积预算 / 6 条验收）。
> 配套产出 `docs/部署方案.md` + `deploy/` 三个文件。
>
> **v0.6 变更**（Agent 架构与记忆，整体借鉴 ARTEX AI 基础设施）：
> 新增 §15（12 小节）：三层记忆 + 归档可回读、5 节点压缩管线、成对保护、
> 触发阈值配置、**角色从 11 个砍到 3 个**（planner/worker/verifier）、
> run→stage→step 状态机、sidequestion 独立预算、llmrec、llmpool、上下文面板。
> §8 加 4 张表（message/archive/llm_record/side_question）。
>
> **v0.5 变更**（补第四层：人工仲裁）：
> 三层判定漏了最后一道闸——规则和 LLM 都会判错。新增 §5.7 人工仲裁层：
> 五条触发条件 + priority 公式（只有 ≥0.5 才进队列，约 10% 的量）+ 决策包 + 四种裁决回流。
> §8 加 `arbitration` 表；§12.7 加仲裁验收（召回 100% / 收敛 90% / 回流 80%）；
> §10 加两条风险（队列积压、仲裁缺位）。
>
> **v0.4 变更**（判定管线分层，核心假设修正）：
> v0.3 假设"判定全交规则"，实测证明不成立（YAML 无法覆盖语义判断）。改为**三层判定管线**：
> 规则做硬排除 → 代码做证据包 → LLM 做语义分级。新增 §5.6；§9 的 20/80 改为三层分工；
> §12 加"分层正确率"验收。**原则不变：LLM 仍不判"漏洞是否存在"，只判"证据说明什么"。**
>
> **v0.3 变更**（引入双 profile：自测 + 面向白帽）：
> 新增 §5.5 Profile、§6.5 可提交性评分、§6.6 提交稿生成；§3 北极星改为双 profile 双指标；
> §4 范围按 profile 拆分；§8 加 3 个字段；§10 加 2 条风险。**内核（面/规则/证据/去重/图）不变。**
>
> **v0.2 变更**（吸收 ARTEX skill 层的工程规范，来源：68 个 skill / 493 个 SKILL.md 的实测结构）：
> 新增 §13 Skill 层设计、§14 门禁（Gate）定义；§11 里程碑加"完成定义"列；§12 验收标准改为 checklist。
> **产品定位、三档语义、证据四级、判定三态、20/80 边界均未改动** —— 那些是 ARTEX 缺的，不是它先进的。
> 定位：**证据生产系统**，不是"AI 打洞工具"

---

## 1. 产品定位

### 1.1 一句话

输入一个 URL、一份 OpenAPI、两个测试账号，输出**每一条都能复现、能定级、能复测**的漏洞报告，并回答"这次发布我到底验了什么、没验什么"。

### 1.2 它是什么

| 是 | 说明 |
|---|---|
| 半黑盒 DAST | 白盒建面（OpenAPI/路由表/前端 bundle）+ 黑盒验证（真实 HTTP） |
| 证据系统 | 每条结论挂原始 req/resp + hash + 工具版本 |
| 覆盖率账本 | 能证明"OWASP 92 项覆盖了 78 项，缺哪 14 项" |
| 门禁 | 可进 CI，Critical 未修则阻断发布 |

### 1.3 它不是什么

| 不是 | 理由 |
|---|---|
| 红队/打穿工具 | 不做 getshell、不做横向、不做持久化 |
| AI 自由探索 | LLM 只占 20%，且只出"候选"不出"确认" |
| 通用扫描器平台 | 只服务自己的 Web 应用，不做内网/AD/云 |
| 越狱/破甲应用 | 不需要，且是产品化负资产 |

---

## 2. 目标用户与场景

| 角色 | 场景 | 关注点 |
|---|---|---|
| 研发负责人 | 发版前跑一次，看有没有阻断项 | 报告能看懂，修复建议具体 |
| 安全工程师 | 维护规则库、复核 inconclusive | 误报率低，规则可调 |
| 测试/QA | 预发环境回归 | 能复测，能对比上一轮 |

**不做的事**：不给外部客户自助扫描（第一版）。

---

## 3. 北极星指标

| 指标 | 目标 | 测量方式 |
|---|---|---|
| **历史漏洞复现率** | ≥ 70% | 用过去 12 个月修过的 bug 做回归集 |
| 误报率（进报告的） | < 5% | 人工复核抽样 |
| 覆盖率（OWASP WSTG） | 首版 ≥ 60%，6 个月 ≥ 80% | 覆盖率账本 |
| 单次全量耗时 | ≤ 10 分钟（200 接口） | 压测 |
| inconclusive 占比 | < 25% | 报告统计 |

### 3.1 双 profile 双指标

| profile | 用户 | 北极星 | 测量 |
|---|---|---|---|
| **selfcheck**（自测） | 研发 | **历史漏洞复现率 ≥ 70%** | 用过去 12 个月的 bug 做回归集 |
| **bounty**（面向白帽） | 白帽 | **提交通过率 ≥ 60%** | 已提交报告中未被判误报/重复的比例 |

> **selfcheck 追"覆盖"**：证明某类洞不存在 → 指标是复现率、覆盖率。
> **bounty 追"可提交"**：找到能换赏金的洞 → 指标是提交通过率、误报率。
>
> **共性：两者都不以"发现数"为北极星。** 发现数可以靠噪音堆，复现率和通过率只能靠规则质量和降噪。

---

## 4. 范围

### 4.1 MVP 包含

| 模块 | 内容 |
|---|---|
| W1 建面 | OpenAPI 解析、路由表 vs 前端调用差集（**影子接口**）、bundle 提取、指纹 |
| W2 验证 | 权限矩阵（4 身份）、敏感信息（配置/泄露/密钥）、参数注入（SQLi/SSTI/命令/XXE）、IDOR 双账号差分、上传探针、CORS/JWT |
| W3 推演 | finding 关系图、链枚举、链式定级、锚点抽样验证 |
| **W4 探索** | **主 agent 开放式探索循环**（§15.13）：候选生成 → 排序 → 派 intent → judge → 更新。**单目标、多角度、开放式**，与 bounty 是同一个引擎 |
| 输出 | 报告（MD + JSON）、覆盖率账本、finding 复测脚本 |
| 基建 | scope 闸门、限速、证据落盘、任务状态机、intent 图 |
| **Profile** | **selfcheck（自测）与 bounty（面向白帽）两套默认参数，共用同一内核**（见 §5.5） |

**探索是开放式的，但终点固定在“证明”——分界线见 §15.15。**

### 4.2 MVP 不包含

| 不做 | 原因 |
|---|---|
| C2 / 隧道 / webshell / 载荷托管 | 超出"验证"定位 |
| 子域枚举 / 内网扫描 / AD 横向 | 目标是自己已知的 Web 应用 |
| **利用与后渗透**（exploit / 提权 / 横向 / 持久化） | **终点在证明，不在拿下**。证据齐全即停，见 §15.15 |
| 破甲提示词 | 判定交给规则，不需要模型自由发挥 |
| 自更新 / 卡密 / 设备绑定 | 内部产品 |
| 多租户 / 计费 | 单机版，一人一实例 |
| **用户系统 / 登录 / RBAC**（v0.7） | 单机部署，监听 127.0.0.1；自己写登录反而是攻击面 |
| **SaaS 化 / 云托管**（v0.7） | 分发形态是"拿到代码自己 docker run" |

> **注意区分：不做“利用”，但做“开放式探索”。**
> 探索空间与红队一致（一个目标、多角度、开放式），只是**终点不同**：
> 红队打到拿到权限，我们打到证据齐全。

---

## 5. 核心概念

### 5.1 四档：按"可逆性"划分（v1.1 修正）

> **v1.0 的三档把"可清理写"和"破坏性"混在一起**，导致真实挖洞跑不动——
> 白帽的活大部分是 W 档（建了能删），不是 D 档（删真实数据）。
> 混成"变更确认需审批+快照"，等于每次试一下都要走一遍流程。

| 档 | 定义 | 例子 | 副作用 | selfcheck | bounty |
|---|---|---|---|---|---|
| **R 只读** | GET/HEAD/OPTIONS | 读接口、看响应头 | 零 | 免审 | 免审 |
| **P 探测** | 构造请求验缺陷 | ID 替换、参数篡改、角色字段注入 | 无持久副作用 | 免审 | 免审 |
| **W 可清理写** | 创建/修改，**有明确回滚** | 建测试订单、上传测试文件、改自己资料 | 有，但能还原 | **需审批** | **免审**（授权范围内） |
| **D 破坏性** | 删除/批量/不可逆 | 删真实用户、清空表、全量导出 | 不可逆 | 禁止 | 需审批 |

**判断 W 和 D 的唯一标准：跑完之后能不能还原到"没发生过"？**

- 建了测试订单 → 能删 → **W**
- 删真实用户 → 不能恢复 → **D**

**W 档必须声明回滚协议：**

```yaml
write_op:
  action: create | update | upload
  rollback:
    create: {method: DELETE, path: "/api/order/{new_id}"}
    update: {method: PUT, path: "/api/order/{id}", body: "{before_snapshot}"}
    upload: {method: DELETE, path: "/api/file/{new_id}"}
  verify_cleanup: true      # 跑完必须验证已清理
```

**"能写但不留痕"才是正确约束，不是"不许写"。**

### 5.1.1 约束强度按 profile 放开（v1.1 新增）

| 项 | selfcheck | bounty | 理由 |
|---|---|---|---|
| 参数替换次数 | 3 | **30** | 真实挖洞要反复试 |
| ID 枚举数量 | 3 | **20** | 枚举是发现 IDOR 的主要手段 |
| 单接口请求数 | 10 | **50** | 要试不同 payload |
| max_rps | 10 | **30** | 配合风控检测 |
| 链深度 | 2 | **4** | 多跳链才值钱 |
| `no_write` | true | **false**（W 档允许） | 核心区别 |

### 5.2 判定四级证据

| 级别 | 形态 | 效力 |
|---|---|---|
| **E1 回显** | 响应含命令输出（`uid=33`） | confirmed |
| **E2 带外** | 自建 OAST 收到回连 | confirmed |
| **E3 时间** | 3/3 次一致延迟 | probable（不进 Critical） |
| **E4 指纹** | 版本/配置特征匹配 | candidate（需人工） |

**只有 E1/E2 进 Critical 门禁。**

### 5.3 判定结果三态

```
confirmed     → 进报告、进门禁
inconclusive  → 进人工队列，不计数、不门禁
not_vuln      → 不记录（或仅统计用）
```

**规则判不了的一律 inconclusive，禁止硬判。**

### 5.4 finding 状态机

```
candidate → verified → (fixed | risk_accepted | false_positive)
                ↑                ↓
                └──── retest ────┘
```

`risk_accepted` 必带到期日，到期自动重开。

### 5.5 Profile（v0.3 新增）

一套内核，两个 profile。**差异只在三处**：默认参数、评分口径、报告格式。

```
                    ┌─────────────────────────┐
  profile=selfcheck ─┤                         ├─→ 修复清单（给研发）
  profile=bounty    ─┤   共用内核（80%）        ├─→ 提交稿（给白帽/H1）
                    └─────────────────────────┘
```

**共用**：surface 图 / 规则引擎 / 证据层 / finding 模型 / 去重 / 攻击图 / 闸门 / 证伪。

| 参数 | selfcheck | bounty |
|---|---|---|
| 默认档位 | R + P（W 需审批） | R + P + W（**D 需审批，禁止无授权写入**） |
| 速率上限 | 默认 10 rps | 默认 5 rps（按目标风控可放开至 30 rps，受熔断约束） |
| 需要测试账号 | **必须**（否则越权类全废） | 可选（没有就跳过 IDOR） |
| 规则执行策略 | **全跑**（覆盖率账本要对账） | 按 ROI 排序，跑 Top 30 |
| 噪音阈值 | confirmed 即出 | confirmed **且** submittable ≥ 60 |
| 去重粒度 | 同轮合并 | **跨轮 + 跨目标**归一 |
| 复核策略 | inconclusive 进人工队列 | **verifier 强制全跑**（误报毁信誉） |
| 输出主文件 | `findings.json`（给 CI） | `submission.md`（直接贴 H1/补天） |
| 分组方式 | 按接口（研发按模块修） | 按漏洞类型 + 价值（分批交） |
| 覆盖率账本 | **核心产出** | 参考项，不展示 |

> **关键约束：bounty profile 下必须校验授权凭证**（授权书编号 / 范围 / 有效期），无凭证拒绝启动。这不是合规姿态，是功能需求——平台被用于未授权目标时，平台方担责。

### 5.6 判定三层管线（v0.4 新增）

> **v0.3 的错误假设**：判定全交规则。实测证明 YAML 无法覆盖语义判断（回放验证：A1/A2 误判 5/81）。
> **修正**：判定是三件事，难度不同，不该用同一个执行者。

```
第一层 · 硬排除（规则 YAML，零成本，100% 可复现）
  排除明显不成立的：404/403、与 baseline 同字节、字段不存在、证据为空
  → 实测砍掉 55%（81 条矩阵里 X 类 38 条 + 明确拒绝的 7 条）
  ↓ 剩下 ~45%
第二层 · 证据包（代码，零成本）
  把候选整理成结构化判定包：
    {endpoint, method, params, resp_body, baseline_diff, field_list, count, context}
  → 把 LLM 的输入从"自由文本"变成"结构化证据"
  ↓
第三层 · 语义分级（LLM，按需，必须给理由）
  只判"这条证据说明什么"，不判"有没有洞"
  → 实测只碰 28% 的量（19/81）
```

### 三层各判什么（以匿名接口分类为例）

| 判定 | 谁判 | 依据 |
|---|---|---|
| 是不是未部署（X） | **规则** | `status+bytes+body_sha256` 与 baseline 全等 |
| 是不是空列表（A0） | **规则** | `success && count==0` |
| 是不是被挡（C0） | **规则** | `success==false && errorMessage 非空` |
| **业务数据还是展示数据（A1/A2）** | **LLM** | 字段列表 + 样本值 → "被爬走有没有害" |
| **被挡还是机制有缺陷（C0/C2）** | **LLM** | 5 次连发结果 → "这算不算频控缺陷" |

### 规则的定位重定义

| v0.3 以为 | v0.4 实际 |
|---|---|
| 规则 = 判定全部 | 规则 = **硬排除器 + LLM 输入契约** |
| 规则要覆盖所有情况 | 规则只覆盖**可枚举的否定条件** |
| 规则库越全越好 | 规则库只需把 70% 的量判死，剩下的**结构化后交给 LLM** |

### LLM 判定的三条硬约束

1. **只判语义，不判事实**：可以判"这是业务数据"，不可以判"这里存在越权"
2. **必须给 `why` + `evidence_fields`**：没有理由的分级直接丢弃
3. **判定结果落库后固化**：同一 finding 不再重复判（可复现性靠固化，不靠模型稳定）

### 规则库的进化机制（不追求一次写全）

```
每轮跑完 → 收集 LLM 与人工不一致的案例
  ├ 同类误判 ≥3 次 → 沉淀成新硬门槛（写进 YAML）
  └ 个案 → 记进 regression/cases.yaml，不动规则
```

**稳态预期：规则覆盖 70%，LLM 处理 30%。不追求 100% 规则化。**

### 5.7 第四层：人工仲裁（v0.5 新增）

> 规则和 LLM 都会判错，但错在不同地方。**判不了的、判得没把握的、两个判得不一样的，交人。**

```
第一层 硬排除（规则）    ~55%
第二层 证据包（代码）    结构化
第三层 语义分级（LLM）   ~28%
第四层 人工仲裁（人）    只接"高代价 × 高不确定"的那一小撮
```

### 什么情况交人（五条触发，按代价排序）

| # | 触发条件 | 理由 |
|---|---|---|
| 1 | **高危 + 证据弱**：`severity=critical` 但证据只有 E3/E4 | 高危误报代价最大 |
| 2 | **规则与 LLM 冲突**：规则判 C0、LLM 判 C2（或反之） | 分歧点往往就是规则盲区 |
| 3 | **LLM 置信度低**：`confidence=low` 且 `need_more` 非空 | 模型自己说没把握 |
| 4 | **LLM 越界**：无 `why` / 无 `evidence_fields` / 越界定性 | 契约不通过不重试，直接给人 |
| 5 | **链的最后一跳**：攻击链锚点验证結果 | 决定整条链定级 |

**不交人的**：PENDING 但属低价值信号（A0 候选、普通展示数据）→ LLM 判 + 人工**抽查 10%**。
**这就是"部分开放"的可操作定义：不是所有不确定都交人。**

> **v1.4 粒度修正**（回流自 `artex-人工干预.md`）：单条 `finding` 进入 `pending_arbitration` **不阻塞整个 `run` 继续执行**，其余接口与检查照常推进；**仅在 G4（出报告门禁）** 时检查是否存在高优先级未决仲裁（存在则阻断出最终报告）。同时记录 `paused_by`（`rule_conflict | llm_low_confidence | human_review | auto_threshold`），以区分“自动阈值触发”与“人工主动暂停”的恢复策略。

### 仲裁优先级（决定人先看哪条）

```
priority = 若成立时的 severity × 不确定性 × 证据弱度

severity:   critical=1.0  high=0.8  medium=0.5  low=0.2
不确定性:   规则/LLM 冲突=1.0  仅 LLM 低置信=0.7  仅规则判不了=0.4
证据弱度:   E4=1.0  E3=0.8  E2=0.3  E1=0.1
```

**只有 `priority ≥ 0.5` 才进人工队列。** 实测 81 条里约 8–10 条会触发。

### 给人工的不是结论，是决策包

```yaml
arbitration_pack:
  id: ARB-0042
  question: "这算 C0（正常）还是 C2（无频控缺陷）？"
  rule_says:    { cls: C0, reason: "success=false + errorMessage" }
  llm_says:     { cls: C2, why: "5 次连发全成功，无频控", confidence: low }
  disagreement: "规则看到被挡，LLM 看到连发成功——两者看的是不同请求"
  evidence:     { requests: [...], responses: [...], baseline: {...} }
  similar_cases: [...]      # 从回归集自动带出同类的历史裁决
  options: [C0, C2]
  cost_if_wrong: "判 C0 漏掉短信轰炸；判 C2 可能是 WAF 拦截误判"
```

**`similar_cases` 是关键**——把回归集变成裁决辅助，人不用从零判断。

### 四种裁决与回流

| 裁决 | 含义 | 回流动作 |
|---|---|---|
| `confirm_rule` | 规则对、LLM 错 | 记 LLM 误判样本，**不动规则** |
| `confirm_llm` | LLM 对、规则漏 | 同类 ≥3 次 → **沉淀成新硬门槛** |
| `both_wrong` | 两个都不对 | **最值钱**：说明缺一个判定维度 |
| `need_evidence` | 证据不足 | 记入采集要求，下次自动补 |

每条裁决写 `arbitration` 表，并自动进 `regression/cases.yaml`。

### 人工通道（决定这套流程能不能用起来）

| 版本 | 形态 | 单条耗时 | 适用 |
|---|---|---|---|
| v1 | CLI `preflight review --queue` | 10 秒 | 第一版 |
| v2 | **Web 队列，支持批量** | 3 秒 | 量上来时**刚需** |
| v3 | 飞书/Slack 卡片 | 5 秒 | 团队协作 |

**必须能批量**——一条条看要一小时，人就不看了。

### 裁决权分级

| 对象 | 谁 |
|---|---|
| L1/L2 判定分歧 | 安全工程师 |
| L3 写操作 / Critical | 负责人 + 授权人 |
| `both_wrong` 新增判定维度 | 规则维护者 |

### 5.8 执行中干预：插话（v0.9 新增）

> §5.7 是**判定后**的仲裁（这个结论成不成立）。
> 本节是**执行中**的干预（要不要继续这么跑）。
> **两者不能合并成一个队列**：一个是裁判，一个是指挥。

#### 为什么需要

跑一次 30 分钟的扫描，中途会出现三种情况：

| 情况 | 例子 | 不干预的后果 |
|---|---|---|
| **跑偏** | 在测 `/api/user` 的参数，但真正有价值的是 `/api/admin` | 30 分钟后发现方向错了，白跑 |
| **有新信息** | 你刚拿到账号 B 的 token，能验证越权了 | 只能等这轮跑完再开一轮 |
| **紧急叫停** | 发现某接口是写操作，会改生产数据 | 已经打出去了 |

#### 三个干预时机（对照）

| 时机 | 动作 | 状态 |
|---|---|---|
| **执行中** | 插话（本节） | `running` → `paused` → 注入 → `running` |
| **判定后** | 仲裁（§5.7） | `pending_arbitration` → 人裁决 → 落库 |
| **报告前** | 出报告门禁 | 存在未决仲裁则阻塞 |

#### 插话机制（三步）

```
① 暂停：run 到达检查点，状态转 paused
② 注入：人类消息作为 user turn 追加到消息序列
③ 恢复：从检查点继续，模型看到新消息
```

**检查点选在哪**：每个 check 开始前。

```python
for check in checks:
    # ── 检查点：这里可以插话 ──
    if msg := queue.pop():
        messages.append({"role": "user", "content": msg.text})
        state.paused = False

    # 硬中断检查
    if state.abort_requested:
        break

    result = run_check(check)
```

**不在 check 中间插话**——一个 check 是一次 HTTP 往返，只有几百毫秒，拆开代价大于收益。

#### 两级中断

| 级别 | 语义 | 生效时机 | 实现 |
|---|---|---|---|
| **软插话** | 追加要求 / 提供信息 / 纠偏 | 下一个 check 前 | 消息入队，检查点消费 |
| **硬叫停** | 立即停，别再发任何请求 | 当前 check 完成后立刻退出 | 标志位 + 批内循环检查 |

```python
class Interrupt:
    mode: Literal["soft", "hard"]
    reason: str
    text: str = ""          # soft 必填，hard 可空
```

**hard 模式也要等当前请求结束**——不能中途掐断 TCP，那会留下半开的连接和不确定的目标状态。

#### 状态检查（七条，拒绝时要给人明确原因）

| 状态 | 允许插话 | 理由 |
|---|---|---|
| `running` | ✅ | 正常路径 |
| `paused` | ✅（直接注入） | 已经在等你了 |
| `queued` | ❌ | 还没开始，改配置就行 |
| `settling`（收尾中） | ❌ | 结果正在落库 |
| `deleting` | ❌ | 正在删 |
| `done` / `failed` / `timeout` | ❌ | 终态，走"重开"路径不是"插话" |
| **只读继承的 run** | ❌ | 通过继承来的上下文不允许反向影响源 |

**每条拒绝都要带中文原因**，例如"任务正在收尾，无法插话"，而不是笼统的 409。

#### 消息约束

| 约束 | 值 | 理由 |
|---|---|---|
| 单条长度 | ≤ 4000 字符 | 防止把整段报告粘进去占满上下文 |
| 单轮最多插话 | 3 条 | 防止把 agent 变成聊天机器人 |
| 总插话次数 | ≤ 10 次/run | 防止人把整个流程手动跑完 |
| `request_id` | 1-128 位，`[A-Za-z0-9._:-]` | 幂等去重 |

#### 插话内容写进审计

每次插话落 `intervention` 表（结构见 §8），除常规字段外有两条关键字段：

| 字段 | 作用 |
|---|---|
| `at_step` | 在哪个 step 前插入的——复现时能还原"当时它正要做什么" |
| **`effect`** | 后续行为是否改变（人工回填） |

**`effect` 是最重要的字段**：插话之后结果有没有变好？

```
10 次插话，8 次没影响 → agent 本来就对，你该少插手
10 次插话，8 次纠了偏 → 说明检查点选得准，或者 agent 的规划有问题
```

**没有这个字段，插话就是"感觉有用"**——说不清是帮了忙还是添了乱。

#### 与 ARTEX 的差异

| 项 | ARTEX（RuoJi6 版） | 本项目 |
|---|---|---|
| 架构 | web 服务 + worker 池 | 单机单进程 + 顺序执行 |
| 插话实现 | 独立 goroutine（池满也能插） | 检查点轮询（无池竞争问题） |
| 持久化 | 内存态，重启即丢 | 落 `intervention` 表（可回溯） |
| 粒度 | 单个 intent | 单个 step |
| 只读继承 | 拒绝插话 | 同 |

**我们比它简单**（没有并发池），但多两样：**持久化**和**效果回填**。

#### 验收（v0.9 新增）

- [ ] 跑一个 5 分钟的 run，在第 2 分钟插话"跳过 /api/pay"，第 3 分钟起生效
- [ ] hard 模式下，插话后不再发出任何新请求（当前请求允许完成）
- [ ] 七种状态的拒绝都返回明确中文原因，不是笼统 409
- [ ] 单轮插话超过 3 条时拒绝，并说明原因
- [ ] 每次插话写入 `intervention` 表，含 `at_step`
- [ ] 插话不破坏幂等：同一 `request_id` 重复提交只生效一次
- [ ] 终态 run 插话被拒，但可以通过"重开"路径（`resume_or_reopen`）处理

### 5.9 工程运行边界三条（v1.4 补齐）

| 边界 | 要解决的失真 | 机制 |
|---|---|---|
| **Token 健康检查（`AuthHealthCheck`）** | 账号 Token 过期返回 401，会被误判成“越权防御已生效” | 每轮/每 5 分钟用已知必定合法的基准请求（如“A 读自己的用户信息”）校验各角色登录态；一旦基准返回 401/跳登录页，立即熔断该账号相关测试并置为 `inconclusive` 提示续期 |
| **W 档回滚失败兜底** | 创建测试对象成功（200），但提取不到 `new_id` 或 `DELETE` 清理失败 | 立即暂停后续所有 W 档动作，写入 `cleanup_pending` 人工清理清单，并在报告顶部标红提示，避免向测试/授权环境写入脏数据；同账号的 `update` 型 W 操作加串行锁，防止并发覆盖快照 |
| **去重与复测判重（`finding_case`）** | 同一个根因在多个路径/参数上反复刷屏，或判不出 `duplicate` | 引入 `dup_key`（确定性规则去重）+ `finding_case` / `finding_case_member` / `finding_case_block`（根因归并 + 已否决黑名单）；`finding` 状态统一采用 **9 态**（`pending / in_progress / confirmed / resolved / fixed / false_positive / ignored / duplicate / risk_accepted`），由服务端白名单校验不写死 CHECK |

---

## 6. 功能需求

### 6.1 W1 建面

| ID | 需求 | 验收 |
|---|---|---|
| F1.1 | 解析 OpenAPI 3.x / Swagger 2.0，产出 endpoint + 参数 + 类型 | 覆盖率与规范一致 |
| F1.2 | 解析路由表，与前端调用集合求差集 → **影子接口** | 能列出"后端有、前端没调"的接口 |
| F1.3 | 从 minified bundle 提取 URL/参数，**每条必须带 source{file,line,snippet}** | 无 source 的标 `inferred`，不进主图 |
| F1.4 | 指纹：框架/中间件/版本 | 输出到 surface |
| F1.5 | 与上一版 surface 求 diff → 变更面 | 供 W2 增量选择 |

**约束**：LLM 只参与 F1.3（语义抽取），其余确定性实现。

### 6.2 W2 验证

| ID | 检查 | 档 | 说明 |
|---|---|---|---|
| F2.1 | 权限矩阵（匿名/用户A/用户B/管理员） | R | 每个接口 4 身份，产出矩阵表 |
| F2.2 | 未授权访问判定 | R | 匿名 200 且响应含业务数据 → Critical |
| F2.3 | 暴露面（`.git/.env/备份/Swagger/Actuator`） | R | 命中即 High |
| F2.4 | 密钥扫描（JS/响应/错误页） | R | 规则参考 Gitleaks：regex + entropy + allowlist |
| F2.5 | 安全配置（HSTS/CSP/Cookie 属性/CORS） | R | 默认低优先级 |
| F2.6 | 参数注入：SQLi / SSTI / 命令 / XXE | P | 位置×方法×编码矩阵，零破坏 payload |
| F2.7 | IDOR 双账号差分 | P | 必须用**标识画像**判归属，不能只看状态码 |
| F2.8 | 上传探针 | P | 上传只做算术的探针文件，验证解析后立即删除 |
| F2.9 | JWT 校验缺陷（alg=none/弱密钥/未验签） | P | 不发破坏性请求 |
| F2.10 | 业务逻辑基础项（金额/状态机/ID 可预测） | P/C | 默认 P，需 C 的单独申请 |

**每个检查的产出统一**：`{check_id, endpoint, verdict, evidence_ref[], severity}`

### 6.3 W3 推演

| ID | 需求 | 说明 |
|---|---|---|
| F3.1 | finding 关系边：`provides_access / provides_data / elevates_priv / bypasses_protection` | LLM 出候选边，人审后入库 |
| F3.2 | 图枚举所有可达路径 → 候选链 | 规则引擎，非 LLM |
| F3.3 | 链式定级：`severity = f(证据强度, 影响面, 可达性)` | 三系数相乘，可解释 |
| F3.4 | 锚点抽样：top 5 每条验 1 个锚点（1–2 请求） | 抽样，非单链 |
| F3.5 | 假设推翻记录 | "推了但不成立"要留痕，避免重复推 |

### 6.4 输出

| ID | 产物 | 形态 |
|---|---|---|
| F4.1 | 面向研发报告 | Markdown，每条含 PoC 请求 + 修复建议 |
| F4.2 | 面向 CI | JSON，`{severity, count, blocking}` |
| F4.3 | 覆盖率账本 | "应测 N 项 / 已测 M 项 / 缺 K 项（列名）" |
| F4.4 | 复测脚本 | 每条 finding 一个可重放脚本 |
| F4.5 | run 目录 | `runs/<run_id>/`，git 可管理 |

### 6.5 可提交性评分（v0.3 新增，仅 bounty）

白帽真正需要的判断是"**这条值不值得今天交**"，不是"这是什么 CVE"。

```
submittable = 证据强度 × 影响面 × 可达性 × 新颖度 × 100

证据强度  E1=1.0 | E2=0.9 | E3=0.4 | E4=0.1
影响面    PII/资金=1.0 | 业务数据=0.6 | 公开数据=0.2
可达性    匿名=1.0 | 普通用户=0.8 | 管理员=0.3
新颖度    不在公开模板/CVE 库=1.0 | 在=0.4
```

| 分数 | 处理 |
|---|---|
| ≥ 80 | 立即出提交稿，排最前 |
| 60–79 | 出提交稿 |
| 40–59 | 进待验证队列，不直接出 |
| < 40 | 只进内部记录，不出提交稿 |

**新颖度这一项是 bounty 特有**——能搜到公开 POC 的洞，赏金低、常被判重复。判定方法：拿 `(vuln_class, product, version)` 去 nuclei 模板库 + CVE 索引里查。

### 6.6 提交稿生成（v0.3 新增，仅 bounty）

| 目标平台 | 格式要求 | 产物 |
|---|---|---|
| HackerOne | Title / Severity(CVSS 3.1) / Weakness(CWE) / Steps to Reproduce / Impact / Remediation | `submission-h1.md` |
| 补天 / 漏洞盒子 | 漏洞名称 / 等级 / 复现步骤 / 影响 / 修复建议 | `submission-butian.md` |
| 内部 SRC | 按自家模板 | 可配模板 |

**每条提交稿必须含：**

- [ ] 完整可复现步骤（含请求/响应原文，脱敏）
- [ ] CVSS 3.1 向量串 + 分数
- [ ] CWE 编号
- [ ] 影响面描述（一句话，不带"可能"）
- [ ] 修复建议（具体到代码层）
- [ ] 去重声明（"未在公开库检索到同类"）

---

## 7. 非功能需求

| 类别 | 要求 |
|---|---|
| **可复现** | 同输入同输出（允许 LLM 参与的仅 F1.3 与 F3.1，且产出落库后固化） |
| **可审计** | 每次工具调用写 decision 记录（谁、对什么、做了啥、为什么允许） |
| **证据完整** | 请求/响应 100% 落盘 + sha256 + 工具名/版本/二进制 hash |
| **限速** | 全局 / 单目标 / 单 endpoint 三级令牌桶 |
| **熔断** | 5xx 突增、WAF 429、封禁文案、响应时间劣化 3× → 立即停并冷却 |
| **性能** | 200 接口全量 ≤ 10 分钟；变更面 ≤ 2 分钟 |
| **安全** | 密钥加密存储；报告脱敏（Cookie/Token/手机号） |
| **可中断** | 任一 stage 完成写 state，断点续跑 |

---

## 8. 数据模型（SQLite 统一收敛版）

> **v1.4 收敛说明**：整合原 `PRD §8`（14 表）、v1.2 身份层（`account`/`probe`）与 ARTEX 探索图/判重设计——将原分散的 `surface_node`/`intent`/`finding` 节点状态合并入单表 `exploration_node` + `exploration_edge`，并补全 `finding_case` 判重与 `intercept_rule` 三态，全库以 **SQLite（Node `better-sqlite3`）** 为唯一落地目标。
>
> - **Phase 1 必建（12 张）**：`project`、`asset`、`scope_rule`、`action_catalog`、`run`、`decision`、`account`、`probe`、`evidence`（含 `probe_id` / `session_role` / `step_index` / `position`）、`finding`（9 态）、`coverage`、`retest`
> - **Phase 2 & 治理扩展（按需启用，14 张）**：`exploration_node`（7 类节点：`begin|goal|intent|fact|finding|hint|digest`）、`exploration_edge`（5 种边：`spawns|derived_from|yields|proves|covers`）、`finding_case` / `finding_case_member` / `finding_case_block`（根因归并 + 黑名单）、`finding_relation`、`chain`、`arbitration`、`intervention`、`intercept_rule`、`cleanup_pending`、`archive`、`llm_record`、`notification_channel`

```sql
project(id, name, env, created_at)

asset(id, project_id, kind[host|url|regex|cidr], value, allow_methods,
      deny_paths, authorized_by, expires_at, note)

scope_rule(id, asset_id, effect[allow|deny], pattern, priority)  -- deny 优先

action_catalog(id, name, tier[R|P|W|D], effect[read|probe|write|destructive], timeout_s,
               rate_limit, tool, version_pin)

run(id, project_id, tier[R|P|W|D], status[pending|running|paused|settling|done|failed|aborted],
    paused_by, baseline_run_id, snapshot_id, approval_by, started_at, finished_at,
    state_path, profile)                  -- v0.3: 'selfcheck' | 'bounty'

decision(id, run_id, action, target, verdict[allow|ask|deny], reason, ts)  -- 闸门裁决日志

evidence(id, run_id, probe_id, session_role, step_index, position,
         req_raw, resp_raw, req_sha256, resp_sha256,
         tool, tool_version, tool_sha256, ts)

finding(id, run_id, check_id, endpoint, param, verdict, severity,
        evidence_ids[], dup_key,
        status,                           -- 9 态（服务端白名单校验）：pending|in_progress|confirmed|resolved|fixed|false_positive|ignored|duplicate|risk_accepted
        risk_accepted_until, owner,
        submittable, dup_risk, cvss)

finding_case(id, run_id, title, root_cause, severity, version, report_md)
finding_case_member(finding_id PK, case_id)                  -- 一个洞只进一个组
finding_case_block(left_id, right_id, reason, PK(left,right)) -- 已判非重复黑名单

-- 统一探索图（v1.4 合并 surface_node / intent / finding 节点态）
exploration_node(id, run_id, kind[begin|goal|intent|fact|finding|hint|digest],
                 payload, priority, state, origin, owner,
                 blocked_reason, delete_reason, created_at, completed_at)
exploration_edge(run_id, src_id, dst_id, rel[spawns|derived_from|yields|proves|covers])

finding_relation(id, from_finding, to_finding, relation,
                 source[llm|human], confirmed_by, ts)

chain(id, finding_ids[], severity_before, severity_after,
      anchor_check, status[confirmed|rejected|pending])

coverage(id, run_id, item_id, category, status[tested|skipped|missing], reason)

retest(id, finding_id, ts, result[reproduced|fixed|inconclusive], evidence_id)

-- v1.2 身份层：账号池 + 探测单元
account(id, project_id, role, auth_type, secret_ref, profile, enabled, created_at)
probe(id, run_id, check_id, kind[idor|priv|anon], endpoint, param,
      hypothesis, expected_evidence, verdict, reason, created_at, finished_at)

-- 协同治理与运行时扩展
arbitration(id, run_id, finding_id, rule_says, llm_says, disagreement,
            priority, trigger, human_verdict, verdict_by, verdict_why, resolved_at, fed_back)
intervention(id, run_id, mode[soft|hard], text, reason, at_step, by, ts, effect, request_id)
intercept_rule(id, name, enabled, priority, match_target[tool_name|tool_input],
               match_type, pattern, action[allow|deny|ask], timeout_seconds, timeout_action)
cleanup_pending(id, run_id, action_name, target_url, created_ref, rollback_err, status, created_at)
archive(id, run_id, block_id, tier, range_start, range_end, path, tokens_before, tokens_after, created_at)
llm_record(id, run_id, task_id, worker, model, input_tokens, output_tokens, cached_tokens,
           input_summary, output_summary, duration_ms, ts)
notification_channel(id, name, kind, enabled, config, mode[realtime|digest], filter)
```

**约束**：`decision` 与 `evidence` 是地基，先定这两张，其余可按 Phase 1 → Phase 2 演进。`side_question` 已在 v1.3 取消，不再建表。

---

## 9. 架构

### 双引擎拼接主流程（v1.4 统一版）

```
  输入（URL / OpenAPI / 账号池 / Scope）
         │
         ▼
┌────────────────────────────────────────────────────────┐
│ Phase 1 · 确定性扫盘（所有模式必跑，5–30 分钟）          │
│   W1 建面（OpenAPI / Bundle / 运行时抓包）→ surface    │
│   W2 规则与 AuthProbe 矩阵（R/P/W 档 + 身份替换重放）  │
│   → 产出初始 surface + fact + finding 候选             │
└────────────────────────┬───────────────────────────────┘
                         │ 仅深度探索 / bounty 模式开启 Phase 2
                         ▼
┌────────────────────────────────────────────────────────┐
│ Phase 2 · 探索图按需补漏（1–4 小时，可断点跨天续跑）     │
│   把 Phase 1 的 surface/fact 装入 exploration_node     │
│   planner 读图与态势 → 派发 4 类 intent（verify/explore │
│   /chain/retest）→ worker 采集新候选与攻击链           │
└────────────────────────┬───────────────────────────────┘
                         │ 统一收口通道（两阶段共用）
                         ▼
┌────────────────────────────────────────────────────────┐
│ 统一裁决与报告出口                                     │
│   judge 工具（硬排除→证据包→LLM 语义）                 │
│   → finding_case 判重归并                              │
│   → inconclusive 进仲裁队列（不阻塞 run，仅阻塞 G4）   │
│   → report.md / report.html / CI json / 复测脚本       │
└────────────────────────────────────────────────────────┘
```

### 技术选型（v0.8：TS + Python 双栈）

**分工原则：Node 管状态，Python 管计算。**

| 层 | 技术 | 职责 | 理由 |
|---|---|---|---|
| **前端** | Vue 3 + TypeScript + Vite | 四个页面（配置/任务/报告/仲裁） | 类型安全 + 组件生态 |
| **API + 编排** | **Fastify + TypeScript** | 任务队列、run 状态机、DB、报告渲染、DTO | **有状态的东西集中在 Node** |
| **采集** | **Python 3.11** | playwright、httpx、bundle 解析 | 爬虫生态最强 |
| **判定** | **Python 3.11** | 规则引擎、YAML、LLM 调用 | PyYAML + LLM SDK 首选 |
| **共享类型** | `packages/shared/src/dto.ts` | Finding / Evidence / Run / Surface | 一份定义，前端后端同时校验 |
| **通信** | Node `spawn` Python，stdout 走 **JSONL** | 事件流 | 崩溃隔离 + core 可独立跑 |
| **存储** | SQLite（better-sqlite3，**Node 侧**） | 统一收敛 Schema（Phase 1 12 表 + 扩展 14 表） | 零配置，同步 API |
| **认证** | **无**（监听 `127.0.0.1:5090`） | — | 网络层隔离零漏洞 |
| **工具** | httpx / nuclei / trivy / playwright / ffuf / 自建 OAST | Python 侧 spawn | 6 个封顶 |
| **分发** | Docker 双 runtime 镜像 | — | `docker compose up` 一行启动 |

**架构红线（三条，违反任一条就重构）：**

```
① Python 不碰数据库
   只吃 task.json，只吐 JSONL；DB 读写全在 Node

② core 必须能独立跑
   python -m core.run --task x.json   ← 不起 Node 也能验证判定

③ 删掉 packages/api 和 packages/web，core/ 仍能完成一次完整扫描
```

```
packages/
  shared/   DTO 类型（唯一真相源）
  api/      Fastify：队列 / 状态 / DB / 报告
  web/      Vue 3
core/       Python：无状态 CLI，JSONL 输出
```

**JSONL 通信示例：**

```jsonl
{"type":"stage","stage":"surface","status":"done","count":148}
{"type":"finding","id":"f-001","check":"idor.read","verdict":"confirmed","evidence":"ev-042"}
{"type":"progress","stage":"checks","done":12,"total":23}
{"type":"done","exit":0}
```

**为什么不用 HTTP 连接 Python**：子进程天然隔离崩溃，流式进度不需要 SSE，且 `core` 能在命令行单独调试。

### 判定分工（v0.5：四层）

| 层 | 执行者 | 做什么 | 占比 |
|---|---|---|---|
| 硬排除 | **规则 YAML** | 状态码/字节/字段存在性/证据为空 | ~55% 的量 |
| 证据包 | **代码** | 结构化提取→判定包 | 全部候选 |
| 语义分级 | **LLM** | A1/A2、C0/C2、"这是不是伪装" | ~28% 的量 |
| **人工仲裁** | **人** | 高代价 × 高不确定的那一小撮 | **~10% 的量**（81 条里 8–10） |
| 事实定性 | **规则 + 证据** | 漏洞存在/不存在、severity | 全部 finding |

| 位置 | 用 LLM | 输出 |
|---|---|---|
| F1.3 bundle 抽接口 | ✓ | 候选 + source（必须） |
| F3.1 finding 关系边 | ✓ | 候选边 + reason |
| **数据价值分级（A1/A2）** | ✓ | `{class, why, evidence_fields}` |
| **机制缺陷判定（C0/C2）** | ✓ | `{primary, secondary_vuln, why}` |
| 报告措辞 | ✓ | 自然语言段落 |
| **漏洞存在性 / severity** | ✗ | 规则 + 证据 |
| 其余全部 | ✗ | 确定性代码 |

> **v0.4 关键区分：LLM 可以判"证据说明什么"（语义），不可以判"漏洞是否存在"（事实）。**
> 后者必须由规则 + 证据链给出，否则回到 ARTEX 的不可复现。

---

## 10. 风险与对策

| 风险 | 对策 |
|---|---|
| 规则覆盖不足（测不到未知类别） | 每季度人工/agent 抽检 10 个关键接口，新类别沉淀为规则 |
| LLM 编造接口污染图 | 强制 source，无 source 不进主图 |
| 误报压不住 | inconclusive 兜底 + 一致性复验（3 变体 × 2 次）+ 人工队列 |
| 滑向白盒（变成静态审计） | 铁律：代码只用于建面/生成假设，报告每条结论必须有 HTTP 证据 |
| 触发 WAF 被封 | 限速 + 熔断 + RCE 类只在预发跑 |
| **误报毁信誉**（bounty 特有） | verifier 强制全跑 + submittable ≥60 才出 + 自动查是否已在公开模板库 |
| **越权使用**（拿平台打未授权目标） | scope 台账必须带授权凭证字段（授权书编号/范围/有效期），bounty 模式强制校验，无凭证拒绝启动 |
| 规则库维护成本 | 规则 YAML 化 + 覆盖率账本驱动优先级 |
| **人工队列积压**（v0.5） | 仲裁量超阈值时自动降级：`priority < 0.5` 的改走 LLM + 抽查；每日上限 N 条（默认 20），超出顺延；连续 3 天积压则告警并暂停新 run |
| **仲裁缺位**（v0.5） | 无裁决人时不得出报告（G4 门禁加一条：存在未决仲裁则阻塞） |

---

## 11. 里程碑（3 周）

| 周 | 交付 | 验收 | 完成定义（checklist） |
|---|---|---|---|
| **W1 D1** | 三个薄层：scope / throttle / evidence | 请求走完，磁盘有 req/resp/hash | ☐ scope 拒绝 scope 外目标 ☐ 限速生效（可测） ☐ 每个请求落盘含 sha256 |
| **W1 D2** | F1.1 + F1.2（OpenAPI + 影子接口） | `surface.json` 每条带 source | ☐ 解析成功且条数与规范一致 ☐ 影子接口列表非空 ☐ 无 source 的标 `inferred` 且不进主图 |
| **W1 D3** | F2.1 + F2.2（权限矩阵 + 未授权） | 出矩阵表，标出所有"匿名 200" | ☐ 4 身份全覆盖 ☐ 每条命中带 evidence 引用 ☐ 空对象判 inconclusive |
| **W1 D4** | F2.3 + F2.4（暴露面 + 密钥） | 两个 hits.json | ☐ 5 类暴露面全测 ☐ 密钥命中带文件行号 ☐ 占位符被 allowlist 排除 |
| **W1 D5** | F4.1 + F4.2（报告出口） | 一份 md + 一份 json | ☐ md 每条含可复现请求 ☐ json 含 blocking 字段 ☐ 一份假数据也能渲染 |
| **W2** | F2.6/F2.7/F2.8（注入/IDOR/上传）+ F2.5/F2.9 | 6 类检查跑通 | ☐ 每类有 ≥1 条 confirmed 用例 ☐ 每类有 ≥1 条 inconclusive 用例 ☐ 全部走 gates |
| **W3** | F3.x（推演）+ F4.3（覆盖率账本）+ F4.4（复测） | 出 3 条确认链 + 账本 | ☐ 链可枚举且排序 ☐ 锚点抽样 ≤5 条 ☐ 账本能列出缺失项 |

> **D5 的报告出口不是最后做，是第一周必须做**——先定数据模型，再填检测，否则返工。
>
> **每个里程碑必须过 G1–G4 门禁**（见 §14），过不了不许进下一阶段。

---

## 12. 验收标准（checklist）

### 12.1 可跑通

- [ ] 新人拿到域名 + OpenAPI + 两个账号，**不改代码**能跑完一轮
- [ ] 六个阶段的产出文件全部落盘到 `runs/<id>/`，`state.json` 可续跑
- [ ] 一轮跑完自动生成 md 报告 + CI json + 覆盖率账本

### 12.2 可信

- [ ] 每条 finding 能一键复现；复现不了的自动进 inconclusive
- [ ] 报告里 confirmed 占比 ≥ 75%，inconclusive ≤ 25%
- [ ] 每条 confirmed 都能指到 evidence ID 和原始请求

### 12.3 稳定

- [ ] 同一目标连跑三次，finding 数量差异 < 10%
- [ ] 三次跑出的 confirmed 集合重合度 ≥ 90%
- [ ] 无 LLM 参与的任何判定路径上，输出完全一致

### 12.4 安全

- [ ] scope 外目标被拒绝，并提示去台账加授权
- [ ] D 档动作未审批时被拒绝（W 档在 bounty 下免审，但必须完成回滚与校验）
- [ ] 熔断生效（模拟 429 后自动停止该目标）

### 12.5 有效（最重要，单独一条）

- [ ] 用过去 12 个月修过的 bug 做回归，**复现率 ≥ 70%**（仅计 `accepted: true` 的案例）
- [ ] 若 < 30%，说明规则太浅，重做判定规则而不是加功能

### 12.6 判定分层正确（v0.4 新增，v0.5 扩充）

- [ ] 硬排除层的误判率 < 2%（X 类/A0/C0 这类可枚举判断，用 `body_sha256` 而非 bytes）
- [ ] 语义分级层与人工判定的一致率 ≥ 85%（回放矩阵实测基线 70.4%，目标 85%）
- [ ] LLM 判定的每条都带 `why` + `evidence_fields`，无理由的占比 < 1%
- [ ] 同一 finding 二次判定结果一致（靠落库固化，不靠模型稳定）
- [ ] 规则覆盖率与 LLM 介入率的比例落在 **70/30 ± 10%** 区间

### 12.6b 长任务承载（v1.4 修正量级）

> 深度探索 / bounty 定位为 **「1–4 小时（支持随时暂停与跨天 `resume` 续跑）」**，不再假定“连续 72 小时无人挂机”。

- [ ] 单目标 1–4 小时深度探索（数十至上百回合）不爆上下文（Tier 1 原文归档 + `compactFinding` 生效）
- [ ] 中断重启后从断点继续，已完成 step / intent 不重跑（`running → open` 或 `state.json` 续跑）
- [ ] 跨会话 `memory` 生效（能 recall 出前一次运行“哪些点试过不通”与目标特征）
- [ ] 全程 activity 可审计（含每 intent / step 的 token 成本）
- [ ] 无成果止损默认开启并能触发（时长 + 独立漏洞数 + 最低等级三条件）

### 12.7 人工仲裁（v0.5 新增）

- [ ] **仲裁召回率 100%**：五条触发条件命中的，必须全部进人工队列（不能漏）
- [ ] **仲裁收敛率 ≥ 90%**：进队列的条目，人工在 24 小时内给出裁决
- [ ] **裁决回流率 ≥ 80%**：每条裁决 3 天内回流成规则修改或回归集案例
- [ ] **仲裁量可控**：单轮进入人工队列的条目 ≤ 总量的 15%（超了说明前两层有问题）
- [ ] **`both_wrong` 有产出**：每季度至少产出 1 个新判定维度（这是最有价值的信号）
- [ ] **G4 门禁**：存在未决仲裁时不得出最终报告（阻塞而非降级）

---

## 13. Skill 层设计（v0.2 新增）

> 结构模式来自对 ARTEX 68 个 skill / 493 个 SKILL.md 的实测观察。详见 `Skill编写规范.md`。

### 13.1 三层结构

```
skills/<name>/
  SKILL.md      ← 索引 + 边界 + 完成定义 + 门禁（≤400 行，每次进上下文）
  refs/         ← 决策链，一个场景一个文件（按需读，不进上下文）
  scripts/      ← 参考模板（禁止直接跑，复制到 OUTDIR 改后运行）
```

**核心原则：SKILL.md 不放具体 payload，只放"什么情况读哪个 ref"。** 这是把 4000 行压进 400 行的唯一办法。

### 13.2 七个 skill

| skill | 覆盖 | refs 内容 |
|---|---|---|
| `01-recon-surface` | W1 建面 | 静态提取 / 运行时抓取 / 影子接口 / 参数合并 |
| `02-authz-matrix` | 权限矩阵 | 匿名访问 / 角色越权 / 权限树还原 |
| `03-exposure-scan` | 暴露面 | `.git` / `.env` / 备份 / Actuator / Swagger |
| `04-secret-scan` | 密钥 | JS / 响应 / 错误页 / 配置文件 |
| `05-param-probe` | 参数注入 | SQLi / SSTI / 命令 / XXE / 隐藏参数 |
| `06-idor-diff` | 越权差分 | 归属判定 / 批量性 / 标识画像 |
| `07-chain-report` | 链推演 | 关系边 / 路径枚举 / 定级 / 报告 |

### 13.3 SKILL.md 必备章节

```markdown
# <名字>（一句话定位）
## 边界与禁止（Agent 必读 · 违反即越界）   ← 放最前面
## 两层模型 + 运行模式
## 完成定义                              ← checklist，可逐项打勾
## 脚本与门禁                             ← 何时必须跑什么、跑前改什么
## 工具与输出约束                          ← 上下文/输出量的硬限制
## 执行路线图（Phase 0..N）
## 附加资源（指向 refs/）
```

### 13.4 决策链写法（refs 的灵魂）

**不写成教程式步骤，写成"当 X 情况出现时，接下来怎么判断"：**

```markdown
### 情形：参数疑似可控，先判它到底注不注得动
- 判据：看到什么信号
- 动作：下一步做什么（≤3 步）
- 结论：confirmed / not_vuln / inconclusive
- 证据要求：必须留下什么
```

每个情形必须有**结论**和**证据要求**。没有结论 → agent 无限试探；没有证据要求 → 给出无法复现的判断。

### 13.5 上下文纪律（作为强制 NFR）

| 约束 | 说明 |
|---|---|
| 大文件 | >100KB 的 `index-*.js` **禁止** Read/grep 进上下文，用脚本批处理 |
| grep 输出 | 必须 `\| head -20`，对话只保留 path 摘要 |
| 校验 | 用 `wc -l` / `ls \| wc -l`，禁止 Read 整个目录 |
| 中间产物 | 一律写 `runs/<id>/<stage>/`，不贴进对话 |

**没有这一节，agent 跑一个大 bundle 就把上下文烧穿了。**

---

## 14. 门禁（Gate）定义（v0.2 新增）

门禁是"不满足就不许进下一阶段"的硬检查。四个：

| 门禁 | 触发点 | 检查项 | 不通过时 |
|---|---|---|---|
| **G1 输入门** | 开跑前 | scope 台账存在且未过期 / OpenAPI 可解析 / ≥2 个测试账号 / 标识画像齐全 | 拒绝启动，列出缺哪项 |
| **G2 面门** | W1 结束、进 W2 前 | `surface.json` 非空 / 无 source 的已标 `inferred` / 影子接口已列出 | 退回补面，不许带残缺面进验证 |
| **G3 执行门** | 每次工具调用前 | scope 命中 / 档位允许该 effect / 速率未超 / 未熔断 | 拒绝该次调用并记 `decision` |
| **G4 出门** | 出报告前 | 每条 confirmed 有 evidence ID / inconclusive 已归档 / 覆盖率账本已生成 | 不许出报告 |

### 门禁与档位的配合

```
G3 是唯一逐个请求生效的门禁，它读 decision 表：
  allowed = scope.match(target)
        AND tier >= action.required_tier
        AND rate.ok(target)
        AND not circuit_open(target)
        AND (effect != write OR approval_token != null)
```

**G3 必须默认 deny，且受 `intercept_rule` 三态（`allow | ask | deny`）与 `timeout_action=deny`（挂起超 60s 未批自动拒绝）约束。** 任何一条不满足就走拒绝路径，不允许"警告后放行"（ARTEX 的 `intercept_rules` 默认 `allow`，是反面教材）。同时，Phase 2 探索启动时必须将 `scope.deny_paths` 与 `write_deny` 注入 system prompt 顶部（`constraintBlock`），放在探索启发式之上。

---

## 15. Agent 架构与记忆（v0.6 新增）

> **这一节整体借鉴 ARTEX 的 AI 基础设施**（`norma/noa` 约 140 符号 + `norma/compaction` 20 个）。
> 它这套是实战打磨出来的，比工具集值钱。
> **但角色数量要砍**：它 11 个 agent，我们只要 3 个（见 §15.5）。

### 15.1 记忆与归档：Tier 1 无损归档 + 长期 `memory`（v1.4 收敛）

**核心原则：上下文里只放「指针 + 一行摘要」，原文在磁盘按需读回，不丢内容。**

- **P0 必需（所有深度任务开启）**：
  1. **Tier 1 无损归档**：早期消息块归档到 `runs/<id>/archives/bN_tier1.md`，上下文保留 `<noa-archive block="bN" tier="1" range="m12-m60" path="..."/>` 指针；
  2. **业务对象摘要（`compactFinding` / `compactIntent`）**：已测接口和 finding 只以压缩摘要形式进 planner 态势；
  3. **跨会话长期记忆（`memory/<slug>.md` + `RecallMemory` / `RecordMemory`）**：沉淀目标特征（如“该站 404 回显路径”）与无效路径，每次注入附带老化提示 `(point-in-time note, not live state)`。
- **可选扩展（仅超长任务按需开启）**：Tier 2（蒸馏摘要）/ Tier 3（裸事实索引）连续压层，默认关闭，避免多层有损压缩洗掉参数细节。

目录结构：

```
runs/<run_id>/
  messages/          L1 原始消息，按 m00012.json 分文件
  archives/          L2/L3 摘要归档
    b1_tier1.md
    b6_tier2.md
  state.json
```

### 15.2 压缩管线（5 个节点，不是 6 个）

| 节点 | 作用 | 我们的适配 |
|---|---|---|
| `sizing` | 计算每条消息/块大小 | 同 ARTEX |
| `sync` | 同步块状态 | 同 |
| **`nudge`** | **注入提示让模型自己压** | 同（核心） |
| `prune` | 修剪已压块 | 同 |
| `truncate` | 大输出截断 + 紧急兜底 | 合并 ARTEX 的 `hideCompressCalls` + `emergencyTruncate` |

**去掉 `hideCompressCalls`**：ARTEX 要隐藏压缩调用是因为它的压缩对用户透明；我们的 run 目录本来就给研发看，不需要隐藏。

### 15.3 触发阈值（配置项）

```yaml
memory:
  window: 200000              # 模型上下文窗口 tokens
  tier1_trigger: 0.60         # 用到 60% 触发 Tier1
  tier2_trigger: 0.80         # 80% 触发 Tier2
  emergency_trigger: 0.92     # 92% 强行截断
  nudge_growth_floor: 20000   # 距上次 nudge 增长 < 20k 不重复提示
  min_pressure_benefit: 0.15  # 压缩收益 < 15% 就不压（避免无意义开销）
  protected: [scope_snapshot, system_prompt, arbitration_pending]
```

### 15.4 成对保护（硬规则，拆了会 400）

```
工具对：tool_call ↔ tool_result   必须同时保留或同时压缩
推理对：reasoning ↔ 后续 action   必须成对
孤立清理：stripOrphanedToolCalls / stripOrphanedToolResults / stripOrphanedReasoning
可见轮次：keepReasoningForVisibleTurns  最近 N 轮的推理保留
```

**这不是优化项，是正确性要求。** LLM API 对 tool_call/tool_result 的配对有硬校验，压缩拆开直接报错。

### 15.5 Agent 角色与组件边界（v1.4 统一版）

> **v1.4 收敛**：统一此前 v0.6（3 角色）、v1.3（引用 `mainagent`）、`artex-挖洞逻辑全量.md`（4 角色）的口径分歧，最终确定为 **3 个轻量化 Agent 角色 + 1 个确定性工具 + 1 个工作台操舵接口**：

| 组件 | 形态 | 职责 | 为什么保留 / 不独立成 Agent |
|---|---|---|---|
| **goals_init** | 单轮 Agent（仅开局） | 将目标/配置拆成可核验 `goal` 与自包含、最小范围的 `constraints` | 避免模糊需求直接进探索；跑完即结束，不驻留 |
| **planner** | 核心 Agent | 读探索图态势 → 排序候选 → 派发 4 类 `intent` → 判定停止 | 深度探索（Phase 2）的唯一决策大脑；态势放 user、约束放 system |
| **worker** | 执行 Agent | 领单一 `intent` → 调工具/发探针 → 增量写回 `asset/fact/finding` | 唯一接触目标发包的执行者，受 G3 门禁与约束红线硬隔离 |
| **judge** | **确定性工具（非 Agent）** | 硬排除 → 证据包 → LLM 语义分级 → 三态出口 | **替代 ARTEX 的 `verifier` agent**，可复现且省去每条 finding 一轮完整对话成本 |
| **工作台操舵** | **人机 API/UI（非 Agent）** | 提供 `add_hint` / `add_intent` / `steer_work` / `set_goals` / `resume_task` / `set_constraints` | 吸收原 `mainagent` 的 6 种操舵能力直接进工作台，避免多对话入口割裂 |

| ARTEX 有但我们砍掉的角色 | 理由 |
|---|---|
| `mainagent`（独立对话） | 六种操舵能力已吸收为工作台 API/UI，不再另设聊天总控 |
| `verifier`（独立 Agent） | 改为工具化的 `judge`（规则 + 按需语义分级），不外包给自由对话 Agent |
| `exploit` / `pentest` / `avevasion` / `kb_curator` / `auto` / `worker.intranet` | 终点在“证明即止”，不做打穿、免杀、内网与外部 KB |

**核心区别：ARTEX 的 11 个角色是“黑盒专家团对话协作”，我们是“确定性工序 + 2 个核心循环角色（planner/worker）+ 工具化裁决”。**

### 15.6 状态机：run → stage → step

```yaml
run:
  id: r-2026-1203-a1b2
  profile: selfcheck
  stages:
    - {name: surface,  status: done,    out: surface.json}
    - {name: checks,   status: running, progress: "12/23"}
    - {name: chain,    status: pending}
    - {name: report,   status: pending}
  steps:                      # 每个 step 是原子动作
    - {id: s1, stage: checks, check: idor.read.cross_tenant, status: done}
    - {id: s2, stage: checks, check: authz.anonymous,       status: running}
```

**断点续跑**：每个 stage 完成写 `state.json`，中断后从断点继续。
**幂等**：`step_id` 是主键，重跑覆盖不追加。

### 15.7 sidequestion：**不做**（v1.4 对齐）

> **判断**：不做独立侧问会话。人机交互统一通过**工作台 6 种操舵接口**（`add_hint` / `add_intent` / `steer_work` / `set_goals` / `resume_task` / `set_constraints`）与**仲裁队列**完成，不另起聊天侧问入口。
>
> 以下为 v0.6 的原始构想，**保留供参考，不实现**：

Agent 卡住时问用户，**用独立 token 预算，不占主上下文配额**：

```
inputBudget / outputBudget     独立预算（默认各 8k）
isContextOverflow              溢出检测
snapshotSummaryMessages        把主上下文的关键消息快照进去
```

答完把结论合并回主会话，不保留整个反问对话。

**使用场景**：判定证据不足（`need_evidence`）、需要确认 scope 边界、遇到歧义配置。

### 15.8 llmrec：全量调用记录

每次 LLM 调用包一层，落库：

```sql
llm_records(
  id, run_id, task_id, worker,
  model, input_tokens, output_tokens, cached_tokens,
  input_summary, output_summary,   -- 摘要，不存全文
  ts, duration_ms
)
```

**用途**：
1. 成本核算（哪类检查最贵）
2. 调试（为什么这条判错了）
3. 审计（客户问"你用了什么模型"）

### 15.9 llmpool：多模型 + fallback

```
llm_profiles(id, name, provider, model, base_url, api_key_ref, max_tokens)
llm_health(profile_id, ok, latency_ms, checked_at)
```

策略：
- 主模型失败（429/5xx/超时）→ 切备用
- 判定类调用优先用便宜模型（语义分级不需要强模型）
- 规划类用强模型（planner）
- 记录每次切换（进 `llm_records`）

### 15.10 上下文面板（给人看的）

```
Context breakdown:
  system        12.4k  ( 6%)
  scope          2.1k  ( 1%)
  messages      98.3k  (49%)
  archives       1.2k  ( 1%)
  tool_results  86.0k  (43%)
  ─────────────────────────
  total        200.0k / 200.0k  ⚠ 已满
```

对应 ARTEX 的 `ComputeContextBreakdown` / `FormatBreakdown` / `FormatPanel`。
**用途**：研发能看懂"为什么它开始压上下文了"。

### 15.11 与 ARTEX 的差异

| 维度 | ARTEX | 本项目 |
|---|---|---|
| 压缩级别 | 3 级 | 默认 Tier 1 无损归档 + `memory` 长期记忆（Tier 2/3 可选） |
| 管线节点 | 6 个 | 5 个（去掉 hide-compress） |
| agent 角色 | 11 个 | **3 个**（`goals_init` / `planner` / `worker`；操舵进工作台，判定用 `judge` 工具） |
| 记忆范围 | 对话 + 业务对象 | 同（finding/intent 压缩 + 跨会话 memory） |
| 反问预算 | 独立 | **不做**（走工作台操舵 + 仲裁队列） |
| 调用记录 | llmrec | 同 |
| 多模型 | llm_profiles | 同 |
| 隐藏压缩调用 | 是 | 否（run 目录本来就公开） |

### 15.12 验收（v0.6 新增）

- [ ] 单次任务跑到上下文 200k 不中断（靠压缩撑住）
- [ ] 归档还原率 100%：任意摘要的 `path` 都能 Read 出原文
- [ ] 压缩后无 400 报错（工具对/推理对成对保护生效）
- [ ] 压缩导致的判定偏差 < 5%（拿压缩前后的判定结果对比）
- [ ] nudge 有效：80% 的触发能被模型响应（不是每次都靠 emergency 截断）
- [ ] 上下文面板可读（人能看出钱花在哪）
- [ ] 每次 LLM 调用都有 `llm_records` 记录（覆盖率 100%）

---

### 15.13 探索循环：开放式，但终点固定（v1.0 新增）

> **探索空间与红队一致**：一个目标、多角度、开放式。
> **差别只在终点**：红队打到拿到权限，我们打到证据齐全就停。
> 所以主 agent 的决策循环不能省——但它的候选池里没有"利用"这类条目。

```
while not should_stop(state):
    cands  = propose(state)          # ① 候选生成（四来源）
    cands  = score(cands)            # ② 排序（expected_value）
    it     = pick_top(cands)         # ③ 取 top-1 生成 intent
    raw    = dispatch(it)            # ④ 派给 worker（并行 3-5）
    verdict= judge(raw.candidates)   # ⑤ 判定（工具，不是 agent）
    apply(it, verdict)               # ⑥ 更新状态 + 生成 next_hints
write_report(state)
```

#### ① 候选生成的四个来源

| 来源 | 具体 | 怎么算 |
|---|---|---|
| **未测面** | `surface` 里 `count>0` 且未测的接口 | 按 count × 数据价值 |
| **next_hints** | 已 confirmed 的 finding 指向的同族接口 | 继承父 finding 的分数 |
| **未覆盖参数** | `surface_node` 里没试过的参数组合 | 按参数敏感度（id/uid/owner 优先） |
| **可串联链** | `finding_relation` 里"A + B 影响更大" | 按链增益 |

**注意第四个来源**：链是"两条 finding 组合后影响更严重"，不是"用 A 打 B"。

#### ② 排序公式

```
expected_value = 面价值 × 可达性 × 新颖度 × 历史成功率

面价值      = 该接口能拿到的数据量级（count / 是否含身份字段）
可达性      = 1.0 匿名 / 0.8 单账号 / 0.5 双账号 / 0.2 管理员
新颖度      = 1.0 未测 / 0.5 部分测 / 0.1 测过同类
历史成功率  = action_catalog.hit_count / (hit + false_positive)   ← 有数据后才有，默认 0.5
```

**这个公式同时是 bounty 的 `submittable` 的前身**——探索时用期望值，出报告时用实测值。

### 15.14 intent 模型：四类，没有第五类

```sql
intent(
  id, run_id, parent_id,        -- parent 支持链式派生
  kind,                         -- ★ verify | explore | chain | retest
  target, params,
  hypothesis,                   -- "只校验存在性，不校验归属"
  expected_evidence,            -- "响应含他人 userId"  ← 派任务时就说清什么算成立
  priority,                     -- expected_value
  status,                       -- proposed|running|done|failed|abandoned|blocked
  depth,                        -- 链深度，上限 3
  budget_requests, used_requests,
  finding_id,                   -- 产出
  created_by,                   -- agent | human
  ts
)
```

**`kind` 只有四类：**

| kind | 干什么 | 对应 ARTEX |
|---|---|---|
| `verify` | 验证一个已有假设 | 同 |
| `explore` | 探索一个未测面 | 同 |
| `chain` | 串联两条 finding 证明影响更大 | 同 |
| `retest` | 复测已修复的 | 同 |
| ~~`exploit`~~ | — | ❌ **不存在** |
| ~~`escalate`~~ | — | ❌ **不存在** |
| ~~`lateral`~~ | — | ❌ **不存在** |
| ~~`persist`~~ | — | ❌ **不存在** |

**后四类不存在，是"抄到哪停"的代码级体现——写不出来，就做不了。**

### 15.15 证明即止：分界线在"验证之后"

```python
def on_confirmed(finding, intent):
    """确认之后只允许两种后续：同族验证 或 补证。永远不生成利用类 intent。"""

    # ① 证据够 → 该方向终止
    if finding.evidence_level in ("E1", "E2"):
        intent.status = "done"
        # 只生成"同族验证"候选
        return [make_verify_intent(sib) for sib in same_family(intent.target)]

    # ② 证据不够 → 生成补证 intent（不是继续打）
    return [make_verify_intent(intent.target,
                               expected_evidence=strengthen(finding))]
```

#### 与红队的环节对照

| 环节 | 红队 / ARTEX | 本项目 | 说明 |
|---|---|---|---|
| 信息收集 | ✅ | ✅ | 抄 |
| 漏洞发现 | ✅ | ✅ | 抄 |
| 验证 | ✅ | ✅ | 抄（但用 judge 工具） |
| **利用** | ✅ | ❌ | **停在这里** |
| 提权 | ✅ | ❌ | — |
| 横向移动 | ✅ | ❌ | — |
| 持久化 | ✅ | ❌ | — |
| 目标达成 | ✅ | ❌ | — |

#### 为什么不往下打（四条理由）

| 理由 | 说明 |
|---|---|
| **定位** | 自测平台不是红队。客户要的是"修什么"，不是"你能拿走什么" |
| **可复现** | 利用步骤依赖环境（版本/配置/权限），证明步骤不依赖 |
| **法务** | 读更多数据、提权、横向都超出"验证"的授权范围 |
| **客户价值** | "你有 IDOR"比"我拿到了 10 万条数据"更容易被接受和修复 |

### 15.16 停止条件（六条，缺一不可）

```python
def should_stop(state):
    return any([
        not state.open_intents(),                       # ① 没候选了
        state.consecutive_no_finding >= 5,              # ② 连续 5 次无新发现 ★
        state.coverage.high_value == 100,                # ③ 高价值面全覆盖
        state.budget.requests_used >= config.budget,     # ④ 预算耗尽
        state.max_depth_reached and not state.open_intents(),
        state.human_abort,                               # ⑥ 人工叫停
    ])
```

**② 是最关键的一条。** 没有它，开放式探索会变成"永远再试一个参数"。

每条停止都要记 `terminal_reason`，报告里告诉用户"为什么停、下一步可以做什么"（参考 ARTEX 的 `terminalreason.go`：每个原因配 label + hint）。

### 15.17 与 ARTEX 的架构对照（抄哪、停哪）

| 环节 | ARTEX 0.4.8 / RuoJi6 | 本项目 | 决定 |
|---|---|---|---|
| 探索图（intent→node→finding） | ✅ 双图 | ✅ 单图 | **抄结构** |
| 候选排序 | ✅ | ✅ | **抄** |
| 停止条件 | ✅ TerminalReason | ✅ 六条 | **抄** |
| 多角度（面×洞型×参数×链） | ✅ | ✅ | **抄** |
| 人工干预 | ✅ 七层 | 插话 + 仲裁 | **抄核心三样** |
| 11 个角色 | ✅ | ❌ 2 个 | **不抄** |
| verifier 作为 agent | ✅ | ❌ judge 工具 | **不抄** |
| exploit / escalate / lateral | ✅ | ❌ intent 里不存在 | **停** |
| 破甲提示词 | ✅ | ❌ | **不抄** |
| 卡密 + 反调试 | ✅ | ❌ | **不抄** |

### 15.18 唤醒机制：事件驱动为主 + 可选巡检兜底（v1.4 收敛）

> **v1.4 定位调整**：Phase 1（确定性扫盘）不需要唤醒机制；Phase 2（深度探索）采用 **“事件驱动（worker 完成 / finding 上报 / 预算或超时到达）为主 + 可选定时巡检（`interval_sec`）兜底”**，配合自增 ID 单调水位线防止重复唤醒。

#### 六个触发条件

```yaml
agent_trigger:
  interval_sec: 600          # ① 可选定时巡检兜底（深度探索模式防止停摆）
  on_finding: true           # ② 有漏洞上报
  on_goal_met: true          # ③ 目标达成
  on_task_timeout: true      # ④ 任务超时
  on_tool_call: false        # ⑤ 调了某工具（可 tool_names 过滤）
  on_task_create: false      # ⑥ 任务创建
  # 每个条件可配独立消息，拼进本轮 prompt
  interval_message: "定时巡检，检查是否有新方向"
  last_fire: null            # 上次触发时间
```

**校验：六个全关直接拒**（配置无意义）。

#### 防重复触发：单调水位线

```sql
-- 用自增 ID 当水位线，不用时间戳
SELECT ... FROM node
WHERE kind='finding' AND id > :last_id
ORDER BY id
```

| 时间戳 | ID 水位线 |
|---|---|
| 同秒两事件可能漏一个 | ✅ 严格递增不漏 |
| 时钟回拨会重复触发 | ✅ 不受影响 |
| 要额外去重表 | ✅ 一个变量足够 |

#### 三态开场白（对应三种触发来源）

| 触发 | 开场白 |
|---|---|
| 有事件（worker 完成 / finding） | 「刚有具体变动，据此规划下一步」 |
| 心跳到点，无事件 | 「定时巡检，图不一定有变动；顺带复查在跑意图，跑偏的用 steer_work 纠偏」 |
| 心跳 + **无 open/running 意图** | 「**探索已停摆，必须产出新意图（不得产 0）**」 |

**第三种是关键**：没有它，深度探索中途所有 worker 停了，planner 还在"巡检"空转。

#### 终止原因 + hint

| reason | label | hint（告诉用户下一步怎么办） |
|---|---|---|
| `max_turns` | 步数耗尽 | 本轮预算用完，已把想清楚的落地；下次唤醒继续 |
| `timeout` | 时间到 | 任务超时已收尾；如需继续请重开 |
| `no_progress` | 无成果止损 | 连续 N 次无新发现，建议换方向或换目标 |
| `context_limit` | 上下文满 | 已压缩归档，可从归档回读 |
| `paused` | 用户暂停 | 恢复后从断点继续，已完成的不重跑 |
| `killed` | 用户叫停 | 已停止，产出保留 |
| `goal_met` | 目标达成 | 所有目标已 prove |
| `aborted_streaming` / `aborted_tools` | 中断 | 网络或工具异常，见日志 |

**每个原因配一句 hint** —— 报告里"为什么停、下一步怎么办"比"停了"有用得多。

---

## 16. 部署形态：单机版（v0.7 新增）

> 分发方式：**拿到代码，`docker compose up`，浏览器打开就用。**
> 不做 SaaS、不做多租户、不做登录。

### 16.1 目标形态

```
用户操作：
  git clone / 下载压缩包
  docker compose up -d
  open http://127.0.0.1:5090

就这三步。没有建库、没有配环境、没有装依赖。
```

### 16.2 容器编排（两个容器）

| 容器 | 镜像 | 作用 | 必需 |
|---|---|---|---|
| `app` | 自建（Node 20 Fastify + TS + Python 3.11 双 runtime + 前端静态文件） | API 编排 + core 计算 + UI | ✅ |
| `browser` | `mcr.microsoft.com/playwright/python` | 运行时采集 | 只在 blackbox 模式需要 |

**没有 db 容器**——SQLite 就在 `app` 的数据卷里。

### 16.3 数据持久化

```yaml
volumes:
  - ./data:/app/data       # SQLite 数据库
  - ./runs:/app/runs       # 证据、归档、报告
  - ./config:/app/config:ro
```

**`runs/` 必须挂**，否则容器重启证据全丢。
**`data/` 必须挂**，否则任务历史全丢。

### 16.4 网络与安全

| 项 | 设定 | 理由 |
|---|---|---|
| 监听地址 | `127.0.0.1:5090` | 外人连不上 = 零漏洞 |
| 认证 | **无** | 单机不需要，自己写登录反而是攻击面 |
| 远程访问 | **SSH 隧道** | `ssh -L 5090:127.0.0.1:5090 user@host` |
| 出口 | 宿主网络或代理环境变量 | bounty 模式要能换 IP |

**不要做登录。** 如果需要多人用，每人一份实例，或者前面加一层 nginx basic auth。

### 16.5 首次启动引导

```
第一次打开 → 一个配置页：
  1. 填项目名 + 目标 URL
  2. 上传 OpenAPI（可选）
  3. 填账号（可选，没有就跳过越权类）
  4. 选 profile（selfcheck / bounty）
  → 点"开始"
```

**不写配置文件也能用**——配置文件是给高级用户的。

### 16.6 升级与备份

| 操作 | 做法 |
|---|---|
| 升级 | `docker compose pull && docker compose up -d`，启动时自动跑 schema 迁移 |
| 备份 | 拷 `data/` + `runs/` 两个目录，就这些 |
| 迁移 | schema 变更写成 `migrations/00X_xxx.sql`，启动时按版本号顺序执行 |

### 16.7 镜像体积预算

| 部分 | 体积 |
|---|---|
| Python 3.11-slim + Node 20 运行时 + Python/TS 依赖 | ~260 MB |
| 前端静态文件（Vue 打包后） | ~500 KB |
| **app 总计** | **~280 MB** |
| browser（playwright + chromium） | ~1.5 GB（独立镜像，不常拉） |

**app 250 MB 是可以接受的**；browser 1.5 GB 只在需要运行时采集时才拉。

### 16.8 通知（v1.3 新增）

```sql
notification_channel(
  id, name, kind, enabled,
  config JSONB,          -- 六渠道字段差异大，统一 JSONB + 按 kind 校验
  mode TEXT DEFAULT 'realtime',   -- realtime 命中即推 / digest 汇总成一条
  filter JSONB           -- severity/task/vulnclass 过滤，缺省不过滤
)
```

| kind | config |
|---|---|
| `dingtalk` / `feishu` | `{webhook, secret}` |
| `wecom` | `{webhook}` |
| `webhook` | `{url, method, headers, body_template}` |
| `telegram` | `{bot_token, chat_id}` |
| `email` | `{host, port, from, to[], tls}` |

**为什么用 JSONB 而不是每渠道一堆列**：六种渠道字段差异极大，统一 JSONB + 按 kind 严格校验，避免为每渠道加 NULL 列。

**两种推送时机：**

| mode | 行为 | 适用 |
|---|---|---|
| `realtime` | 命中即推 | 高危；深度探索盯盘时出洞立刻知道 |
| `digest` | 进批次，按周期汇总成一条 | 低危噪音，否则被自己刷屏 |

**第一版只实现 `webhook + realtime`（约 50 行）**，表按六渠道设计，等被刷屏再加 digest。

### 16.9 验收（v0.7 新增）

- [ ] 全新的机器上，`docker compose up` 后 30 秒内能打开 UI
- [ ] 不填任何配置文件，走引导页能跑通一次 L1 扫描
- [ ] `docker compose restart` 后，任务历史和证据都在
- [ ] 删掉 `browser` 容器，L1/L2 仍能跑（只有运行时采集不可用）
- [ ] app 镜像 < 300 MB
- [ ] 默认监听 `127.0.0.1`，从外部 `curl` 不通

---

## 附录 A：从 ARTEX 提取的可复用资产

> 来源：`ARTEX-0.4.8-linux-x64`（Go 1.27，静态链接）。静态拆解，未执行。
> 以下为**规格级**提取，不含代码。

### A.1 规模基线（用于校准工作量，不作为目标）

| 指标 | 数值 |
|---|---|
| 二进制 | 45.9 MB，ELF x86-64，stripped |
| 函数总数 | 32,865（`.text` 15.7 MB） |
| 自家模块 | 5,682 函数 / 4.8 MB / 367 个 `.go` |
| 内部包 | 31 个 |
| HTTP 路由 | 214 条（带 method） |
| 数据库表 | ~110（去噪后约 85） |
| struct json tag | 1,421 |
| DTO 类型名 | 591 |

> 换算：整套约 25–35 万行 Go。本项目目标 8–12k 行。

### A.2 包结构与取舍

| ARTEX 包 | 文件数 | 取舍 | 说明 |
|---|---|---|---|
| `server` | 142 | **不抄** | 围绕 agent 编排，80% 不可复用 |
| `db` | 76 | 借 schema 思路 | 表太多，需收敛 |
| `agent` | 43 | 不抄 | 11 角色多 agent，本项目只要 20% LLM |
| `notify` | 15 | 后置 | 多渠道通知，第一版只要 webhook |
| `licensing` | 8 | **不要** | 卡密/反调试/设备绑定 |
| `guard` | 7 | **重点借鉴** | scope/roe/egress/ban/tarpit 语义 |
| `tunnel` / `c2` / `stage` / `session` | 7+4+1+6 | **不要** | 打穿类能力 |
| `intercept` | 6 | 借状态机 | pending/approval 模型 = 审批流 |
| `report` | 4 | 借鉴结构 | 报告组织方式 |
| `evidence` | 1 | **重点借鉴** | 证据落盘思路 |
| `selfupdate` | 3 | **不要** | 无签名校验，高危 |
| `honeydetect` | 1 | 不要 | 打自己靶场不需要 |
| `kb` | 6 | 不要 | 707 MB 真实世界数据，法务风险 |

### A.3 guard 的语义（值得照抄的部分）

| 机制 | 语义 | 落到本项目 |
|---|---|---|
| Scope matcher | host / CIDR / regex 三类规则，deny 优先 | `scope_rule` 表 |
| RoE mode | off / warn / block 三态 | 本项目固定 `block` |
| Egress guard | 内网地址禁拨（`blockInternalDial`） | SSRF 检查必须实现 |
| Ban detection | 识别封禁文案/状态码 | 熔断器输入 |
| Tarpit budget | 触发限速后的延迟预算 | `throttle` 退避策略 |

### A.4 默认配置里的坑（反面教材）

| 坑 | 教训 |
|---|---|
| `roe_enforcement='off'` 默认 | 闸门必须默认 deny，不能默认放行 |
| 13 条拦截规则 action=`allow`（只提醒） | 规则默认值必须是拦截，不是提示 |
| `armor_enabled=false` 但启动脚本等 `true` | 状态标记要与实际值一致，否则每次启动重跑覆盖用户设置 |
| 出厂 `config.json` 带固定 DB 密码 | 严禁出厂固定凭据 |
| 自更新只校验同源 `.sha256` | 任何更新必须签名校验 |
| 破甲 4 套提示词随包落库 | 判定交给规则，不做提示注入 |

### A.5 工具取舍

| 留（6） | 用途 |
|---|---|
| httpx | 批量探测 + 指纹 |
| nuclei | 模板检查（只跑自写 + 精选官方 2–3k） |
| trivy / osv-scanner | 依赖 CVE |
| playwright | 渲染 + 登录态 + 双账号差分 |
| ffuf | 目录/API 路径枚举（小字典） |
| 自建 OAST | 盲注 / SSRF 带外 |

| 砍 | 原因 |
|---|---|
| fscan / gogo / naabu | 内网扫描 |
| subfinder / dnsx / ksubdomain | 子域枚举 |
| katana / gospider | 用 playwright 替代 |
| chisel / frp / ligolo / suo5 | 隧道 |
| 冰蝎 / 哥斯拉 | webshell |
| netexec / impacket / pypykatz | AD 横向 |
| sqlmap（第一版） | 噪音大，先自写报错/布尔探测 |

---

## 附录 B：规则库 v0（20 条）

| # | 规则 ID | 类别 | 档 | 证据级 | 优先级 |
|---|---|---|---|---|---|
| 1 | `hdr.missing.hsts` | 配置 | R | — | P2 |
| 2 | `hdr.missing.csp` | 配置 | R | — | P2 |
| 3 | `cookie.missing.secure` | 配置 | R | — | P2 |
| 4 | `cookie.missing.httponly` | 配置 | R | — | P2 |
| 5 | `cors.wildcard.credentialed` | 配置 | R | — | P1 |
| 6 | `exposure.git` | 泄露 | R | E1 | P0 |
| 7 | `exposure.env` | 泄露 | R | E1 | P0 |
| 8 | `exposure.backup` | 泄露 | R | E1 | P1 |
| 9 | `exposure.swagger` | 泄露 | R | E1 | P1 |
| 10 | `exposure.actuator` | 泄露 | R | E1 | P0 |
| 11 | `secret.js.apikey` | 密钥 | R | E1 | P0 |
| 12 | `secret.error.stacktrace` | 泄露 | R | E1 | P2 |
| 13 | `authz.anonymous.access` | 未授权 | R | E1 | P0 |
| 14 | `authz.role.escalation` | 越权 | P | E1 | P0 |
| 15 | `idor.read.cross_tenant` | 越权 | P | E1 | P0 |
| 16 | `sqli.error.based` | 注入 | P | E1 | P0 |
| 17 | `sqli.boolean.blind` | 注入 | P | E3 | P1 |
| 18 | `ssti.reflected` | 注入 | P | E1 | P0 |
| 19 | `cmdi.reflected` | 注入 | P | E1 | P0 |
| 20 | `xxe.file.read` | 注入 | P | E1 | P1 |

> P0 = 首版必做；P1 = 第二周；P2 = 第三周。

---

## 附录 C：判定规则示例

### C.1 IDOR（最有代表性）

```yaml
id: idor.read.cross_tenant
tier: P
requires: [two_accounts, id_profile]
precondition:
  - endpoint 含 id 类参数
  - 账号 A / B 属于不同租户
execute:
  - A 请求 A 的资源 → resp_a（期望 200）
  - A 请求 B 的资源 → resp_b
variants:
  methods: [GET, PUT, PATCH, DELETE]
judge:
  confirmed: resp_b.status == 200 AND contains(resp_b.body, id_profile_b.phone_tail)
  vulnerable_soft: resp_b.status == 200 AND similarity(resp_a, resp_b) > 0.8
  not_vuln: resp_b.status in (401, 403, 404)
  inconclusive: 其他
note: |
  返回 200 但 body 为空对象 / 错误页时判 inconclusive，不要判 confirmed。
  这是最常见的误报来源。必须用标识画像（手机尾号/租户 ID）判归属，
  不能只看状态码。
```

### C.2 命令注入

```yaml
id: cmdi.reflected
tier: P
execute:
  payloads: [";id", "|id", "$(id)", "`id`", "&&id", "%0aid"]
  positions: [query, body, header, path]
variants: 6 × 4 = 24
judge:
  confirmed: match(resp.body, /uid=\d+\(\w+\)\s+gid=\d+/)
  confirmed_bt: oast.hit(token)          # 盲注走带外
  not_vuln: resp.status in (403,404) AND no_oast_hit
  inconclusive: 其他
constraints:
  allowed_commands: [id, whoami, hostname, "echo <rand>"]
  no_file_write: true
  no_reverse_shell: true
  oast_token: one_time
```

---

## 附录 D：与 ARTEX 的差异对照

| 维度 | ARTEX 0.4.8 | 本项目 |
|---|---|---|
| 目标 | 打穿 | 证明存在 |
| 判定 | LLM 现场判断 | 规则引擎 |
| 可复现 | 否 | 是 |
| Agent 占比 | 80% | 20% |
| 工具数 | 60+ | 6 |
| 破甲 | 4 套提示词 | 不用 |
| 定级 | agent 判断 | 三系数公式 |
| 误报治理 | verifier + retester 双 agent | inconclusive + 一致性复验 + 人工队列 |
| 知识库 | 707 MB（含真实第三方数据） | 自建规则库 |
| 更新 | 无签名自更新 | 正常 CI 部署 |
| 授权 | 卡密 + 设备绑定 + 反调试 | 无 |

---

## 变更记录

| 版本 | 日期 | 变更 |
|---|---|---|
| v0.1 | — | 初版：定位 / 三条流水线 / 三档 / 证据四级 / 14 张表 / 里程碑 / 验收 |
| v0.2 | — | 吸收 ARTEX skill 层工程规范：三层结构、决策链写法、上下文纪律、完成定义、四个门禁 |
| v0.3 | — | 引入双 profile：§5.5 Profile（selfcheck/bounty）、§6.5 可提交性评分、§6.6 提交稿生成；北极星改双指标；表加 profile/submittable/dup_risk/cvss；风险加"误报毁信誉""越权使用" |
| v0.4 | — | **判定管线分层**：新增 §5.6（规则硬排除/代码证据包/LLM 语义分级）；§9 由 20/80 改三层分工；§12.6 加分层正确率验收；规则定位由"判定全部"改为"硬排除器 + LLM 输入契约"。原则不变：LLM 不判漏洞存在性 |
| v0.5 | — | **补第四层人工仲裁**：新增 §5.7（五条触发 + priority 公式 + 决策包 + 四种裁决回流 + 通道/裁决权分级）；§9 改四层；§8 加 `arbitration` 表；§12.7 加仲裁验收；§10 加队列积压/仲裁缺位两条风险 |
| v0.6 | — | **Agent 架构与记忆**：新增 §15（三层记忆+归档可回读/5节点管线/成对保护/阈值配置/角色砍到 3 个/状态机/sidequestion/llmrec/llmpool/上下文面板）；§8 加 message/archive/llm_record/side_question 四表；§15.12 加 7 条验收 |
| v0.7 | — | **定为单机版**：§4.2 砍掉用户系统/登录/RBAC/SaaS；§9 技术选型定案（Python 3.11 + FastAPI + Vue 3 + SQLite 默认 + Docker）+ core/api/web 分层红线；新增 §16 部署形态（两容器 / 127.0.0.1 无认证 / 三卷 / 镜像预算 / 6 条验收） |
| v0.8 | — | **TS + Python 双栈**：§9 改为 Node 管状态（Fastify+TS）+ Python 管计算（无状态 CLI+JSONL）；三条架构红线；端口 8000→5090；deploy 改双 runtime 多阶段构建 |
| v0.9 | — | **执行中干预（插话）**：新增 §5.8（三步机制 / 软硬两级中断 / 七条状态检查 / 消息四约束 / intervention 表含 effect 回填）；§8 加 intervention 表；与 §5.7 仲裁明确区分（指挥 vs 裁判） |
| v1.0 | — | **探索架构**：§4.1 加 W4、§4.2 改为"不做利用与后渗透"；§15.13 探索循环（候选四来源 + expected_value）、§15.14 intent 四类、§15.15 证明即止（分界线在验证之后）、§15.16 停止条件六条、§15.17 抄哪停哪对照；§8 加 intent 表 |
| v1.1 | — | **越权检测引擎**：§5.1 三档改四档（R/P/W/D，W 需声明回滚）；§5.1.1 约束强度按 profile 放开（bounty 下 W 免审 / 替换 30 次 / 枚举 20 个 / rps 30）；配套 `internal/越权检测引擎设计.md` |
| v1.2 | — | **身份层数据模型**：§8 新增 `account`（账号池含 profile 标识画像）+ `probe`（探测单元绑多请求对照），`evidence` 加 probe_id/session_role/step_index 三列；表数 14→16（本 PRD 口径 23）。起因：schema 零身份相关，越权判定拿不到对照组数据 |
| v1.3 | — | **唤醒与通知**：新增 §15.18 唤醒机制（六条件 + 水位线）；新增 §16.8 通知（六渠道 + realtime/digest）；取消 `sidequestion` |
| v1.4 | — | **设计收口与一致性对齐**：将“8 小时 × 3 天”修正为「5–30 分钟快检 + 1–4 小时可续跑深度探索」；打通 Phase 1（确定性扫盘）+ Phase 2（探索图补漏）主流程；统一 3 角色 + `judge` 工具 + 工作台操舵；统一 Fastify+TS+Python+SQLite 技术栈与 `R/P/W/D` 四档；补齐 Token 健康检查、W 档回滚兜底、`finding_case` 判重，并回流 `docs/internal/` 对仲裁与约束注入的修正 |
