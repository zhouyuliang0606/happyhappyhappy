# PRD：半黑盒上线前自测平台

> 版本 v1.14 ｜ 状态：设计收口版 + 首个可执行 Demo 纵切已落地
>
> **v1.14 变更**（补两条 P1 输入/协同口径，**不扩 P0**，2026-12-16）：
> 1. **§6.1 F1.6 源码/文件夹输入源（P1）**：本地源码目录/压缩包只读解析 → 路由/参数/OpenAPI/前端调用/配置线索 → surface + 假设/候选（每条带 `source{file,line,snippet}`）；只做建面与假设，**任何 confirmed 仍必须有动态 HTTP 证据 + 复现闸**；未给 URL/未授权时不出 confirmed / not_vuln。
> 2. **§6.1 F1.7 人工浏览器会话与抓包导入（P1）**：人工在内置/本机浏览器操作（DevTools/代理录制 HAR 或 JSONL）→ 按 scope 过滤 + 脱敏 → 作为建面与证据候选（`capture_kind=human_capture`）；仅作候选，经 probe 复验 + 同条件重复一致才 confirmed；不是桌面控制，也不接管 F12。
> 3. **§4.3 明确 P0 输入边界**：P0 / 首个可执行 Demo 仍只接受 `base_url + scope`（OpenAPI/账号可选增强），F1.6/F1.7 不纳入 P0 验收；**§12.15 新增 P1 验收**；不新增 P0 表，P1 实施时再补 schema。
>
> **v1.13 变更**（双轴闸门 + 先判后验 + 复现闸，2026-12-15）：
> 1. **§14 两道硬边界**：行为安全轴「越权五道闸」（目标白名单 / 授权凭证 / 档位 / 审批 / 快照，从 README 收编入 PRD，挂 G3）＋ 结论可信轴「可复现闸」（无证不判 / 分级匹配 / 重复复现 / 没测≠安全 / 同输入同输出）；G4 出门升级为"过可复现闸"；新增闸门动作三档（阻断 / 降级 / 仅记录）与 fail-closed（行为轴）/ fail-soft（结论轴）总则；术语统一（门禁=流程位置、闸=横切不变式、发布门禁=CI 阻断）。
> 2. **§5.6 先判后验口径**：模型可提出结论提案（`claimed / candidate + why + evidence_refs`，可发散），但不拥有最终定性权；最终三态由固定验证闸（对照 / 归一化 / 重复复现 / 取数上限）与人工仲裁 / critic 给出；原四层判定收编为"模型提案 → 固定验证闸 → 人工例外 → 出口复现闸"。
> 3. **§5.3 结论级重复复现（硬规则）**：confirmed 前同条件重放 2–3 次全一致（默认 3；确定性只读类 2；时序 / 限流 / 盲注类必须 3）；任一不一致 → 自动降级 inconclusive；W/D 档不自动重复（回滚校验 + 人工）；预算耗尽不硬判 confirmed。
> 4. **§15.25 复测会话与交接包**：吸收 artex `finding_retests` 模式（独立复测会话、最小 PoC、reproduced / fixed / inconclusive、唯一活动索引、版本化输入快照不补造旧输入）；报告后将交接包（report + 脱敏证据 + 复测脚本 + 覆盖账本）交给被测项目开发方 / 其 Coding Agent 接着修、接着验（Coding Agent 不是 preflight 组件）；否定结论证据门槛。
> 5. **§15.21 critic 定位为报告前自动复检**（confirmed 候选默认过 critic：模型提案类 / 高危 / 高价值强制，低价值按需 / 抽样；只读、无网络、不做重放）；**§6.4 F4.8 交接包**；**§6.1 F1.4 指纹三用**（对照 / 检查与载荷选择 / 新颖度；E4 仅 candidate，缺失降级不阻断）；§8 `retest` 扩列；§7 NFR 更新 LLM 允许清单与固化口径；artex 三条工程边界补入（黑名单解码后匹配 / 审批快照不完整强制转人工 / 审批仲裁旁路只读）。
> 6. **G1 分档定稿（§14.2 / §5.5）**：只有 scope / 授权类缺失拒绝启动（无目标 URL、scope 台账缺失或过期；bounty 缺授权凭证）；OpenAPI、测试账号、标识画像都是可选增强——缺了降级 + 记账（身份相关标 `skipped: missing_identity`），不阻断；只给 URL + scope 也能启动（无论 profile / intensity）。
>
> **v1.12 变更**（吸收 dsh-pentester 格式，2026-12-15）：
> 1. **§15.19 黑板格式**：append-only 黑板四类条目（Goal `G#` / Intent `I#` / Fact `F#` / Hint `H#`）——Intent 单 owner CAS 锁 + DAG 防环 + 租约；Fact 三层（L0 标题 / L1 摘要 / L2 文件证据）+ 冲突自动暂停下游；确定性 Watchdog + `maxIntents/maxWakeups` 预算熔断；未覆盖资产孤岛投影。
> 2. **§6.4 输出**：报告两态（草稿 `DRAFT` → 人工批量确认 → 正式只交付 `confirmed`）+ 多步 HTTP 证据链折叠与证据截图（F4.6/F4.7）。
> 3. **§14 G3**：`intercept_rule` 增加试跑器（预演命中不产生副作用）与命中统计；子 agent `ask` 审批自动上浮父会话/工作台。
> 4. 前端参考素材落盘：`reference/dsh-pentester/`（截图 + 说明，供工作台可视化设计参考，不进规格）。
>
> **v1.11 变更**（口径修正，2026-12-14）：
> 1. **命令执行放宽（§15.19 工具面）**：宿主零 shell 不变，容器内改为"先宽后紧"——通用 `bash` + `script_sandbox`（均提到 P0），出站由容器网络层强制走 egress 代理，档位约束在出口（R/P 只放行读方法），黑名单只拦 §4.2 红线；nuclei/ffuf 进 P0 执行集。配套 `docs/执行沙箱与工具网关规格.md` §5 重写、新增 §8.1（子 agent 会话隔离，容器按 run/档位不按 agent）。
> 2. **nuclei 模板数字口径统一**（附录 A.5）：14,057 全量 → 3,205 候选池（22.8%）→ 约 800 默认执行集；同步 `工具注册表.md` 与 `docs/证明标准-v1.md`。
>
> **v1.10 变更**（首个可执行 Demo 纵切）：
> 1. **新增 §4.3 首个可执行 Demo 纵切**：只给 `base_url + scope`，自动建面 → 匿名 control/attack/truth → 三态判定 → 证据 + 覆盖账本，避免把功能清单误作 Demo 验收。
> 2. 实现口径同步到 `docs/PRD纵向Demo-v1.md`；本地靶场实测发现 17 个 endpoint、实测 8 个，9 条只读规则保留为回归集。
>
> **v1.9 变更**（ECC + dsh-purge 机制吸收，**机制全抄、内容筛选**）：
> 1. **新增 §15.24 外部工程体系吸收**：ECC 的 skill 渐进加载/库存审计、instinct 成长、session hooks、AgentShield、contexts/rules 分层、multi-agent DAG；dsh-purge 的能力预检、并发槽、角色头、claimed→observed、residual_unknown、资产图谱、锚点门、静默增量汇报、会话靶标绑定。
> 2. **数据模型 v1.9 增量**：`capability_check` / `agent_slot` / `evidence_claim` / `residual_unknown` / `asset_segment` / `asset_fact` / `skill_catalog` / `agent_spec_audit` 八表（35 → 43）；`asset` 补 state/scope/priority/potential/assess_reason/discovered_at/last_seen；`agent_message` 增加 claim/verification/hook 与 derived/claimed 置信度；`lesson` 增加 decay/last_seen/promoted/evolved。
> 3. **§15.19 协作协议升级**：开工前 `capability_preflight`；派发前 `agent_slot`；任务包增加 `role` 头；子 agent 回报默认 `claimed`，orchestrator 必须用 DB/工具证据升级为 `observed`；未解决项落 `residual_unknown`；每 wave 结束做会话靶标绑定自检。
> 4. **§15.20/§15.22/§13 升级**：lesson 增加 ECC instinct 的 confidence/decay/promote/prune/evolve；`agent_spec` 激活前必须通过 AgentShield 式静态审计；skill 加载增加 roots/allowlist/max/stocktake。
> 5. **明确不抄**：宿主补丁/提示词注入/`hooksDenyBypass`/破甲；webshell、冰蝎/哥斯拉、suo5/frp/chisel、反弹 shell、fscan/gogo、凭据攻击、横向移动；25 条攻防演练计分。以上不进入 preflight 任何档位。
>
> **v1.8 变更**（固定+自定义子 Agent、记忆 Wiki）：
> 1. **新增 §15.22 自定义子 Agent**：固定 profile 为底座，orchestrator 可起草 `agent_spec`；权限只收窄、工具取交集、必须声明 `output_schema`，冒烟+审批+版本化后才 active。
> 2. **新增 §15.23 记忆 Wiki**：Markdown + YAML frontmatter 为真相源，FTS5/BM25 检索，**不做 RAG/向量**；run/target/global 三层，global 需晋升门槛；压缩直接采用参考架构的增量压缩规则。
> 3. **数据模型 v1.8 增量**：`agent_spec` / `memory_doc` 两表（33 → 35）；`agent_run` 加 `spec_id/spec_version`（§8）。
> 4. **§12.11/12.12 加验收**；§10 加自定义 agent 越权/膨胀风险；§9 定技术栈 A（Fastify+TS），清理 FastAPI/uvicorn 残留，并记录 DeepSeek 接入/复用边界。
> 5. **执行/产品契约**：新增 API/DTO 与任务状态机、Web 页面与交互、执行沙箱与工具网关、P0 实施计划四份规格（§9）。
>
> **v1.7 变更**（critic 对抗式复核）：
> 1. **新增 §15.21 对抗式复核**：结果节点临时起只读 `critic`，成功挑缺陷、失败给方向；材料性反驳阻断 `confirmed`；用户决定是否转发主 agent。
> 2. **数据模型 v1.7 增量**：`critique` 表（32 → 33）；`agent_run.profile` 增加 `critic`（§8）。
> 3. **§15.19 角色加 `critic`**；§12.10 加验收；§10 加 critic 噪音/瓶颈风险；§9 澄清“参考架构能写/能打穿，限制的是本产品执行环境”。
>
> **v1.6 变更**（复盘与成长闭环）：
> 1. **新增 §15.20 复盘与成长**：每次 run 后生成运行复盘 → 提炼候选 lesson → 校验 → 应用到规则/证明标准/prompt/模型路由 → 指标回看；三层 scope（run/target/global），无证据不升级。
> 2. **数据模型 v1.6 增量**：`retrospective` / `lesson` / `lesson_action` 三表（29 → 32）；`agent_run.profile` 增加 `retro`（§8）。
> 3. **§9 增加 Phase 4 · 复盘与成长**；§12.9 加验收；§10 加“经验学歪/记忆污染”风险。
>
> **v1.5 变更**（自测红队档 + 临时子 Agent 协作）：
> 1. **自测新增强度轴**：`intensity = safe | standard | redteam`，与 R/P/W/D 正交；`redteam` 只给 `base_url + scope` 即可启动，OpenAPI/账号为可选增强（§5.10）。
> 2. **多 Agent 协作协议**：1 个常驻 `orchestrator` + 临时子 agent（`scout` / `hunter` / `verifier` / `advisor`，用完即弃）+ 确定性 `judge`；任务包与 `output_schema` 由 orchestrator 定义，子 agent 不写库（§15.19）。
> 3. **工具面**：浏览器只做 Playwright/CDP（非桌面控制），命令执行走精选工具集 + 录制代理 + guard；不接破甲提示词，拒答用授权上下文/验证式模板/模型池/人工兜底处理（§15.19、§12.8）。
> 4. **数据模型 v1.5 增量**：`agent_run` / `payload_family` / `agent_message` 三表（26 → 29），`exploration_node.payload` 约定 `author/intent_id/profile/lease_owner/budget_requests`（§8）。
>
> **v1.4 变更**（设计收口与一致性对齐）：
> 1. **修正 v1.3“3 天 4.3M 上下文”过度假定**：bounty 与深度自测定位修正为 **“快检（5–30 分钟确定性扫盘）+ 深度攻坚（1–4 小时，支持跨天暂停/`resume`）”**。上下文以 **Tier 1 无损归档 + 业务对象摘要（`compactFinding`）+ 跨会话 `memory`** 为核心（Tier 2/3 连续蒸馏降为可选，不作为默认硬门槛）。
> 2. **打通双引擎主流程（§9）**：合并前半部「W1→W2→W3 规则流水线」与后半部「探索图循环」——**Phase 1 确定性扫盘**先跑完已知面与 AuthProbe 矩阵，产出初始 `surface` + `fact` + `finding`；**Phase 2 按需探索补漏**再由 `planner`/`worker` 在探索图上深挖；两阶段共用同一套 `judge` 工具 → `finding_case` 判重 → 仲裁 → 报告。
> 3. **统一角色与接口口径（§15.5）**：彻底对齐为 **3 个 Agent 角色（`goals_init` 仅首轮拆解 + `planner` 规划 + `worker` 执行）+ 1 个确定性工具（`judge`，替代 `verifier` agent）+ 工作台 6 种人工操舵（`mainagent` 职责吸收进工作台，不再独立成对话 agent，不设 `sidequestion`）**。
> 4. **统一技术栈、档位、速率与数据模型**：清理 §16 残留的 FastAPI 描述，全篇统一 **Fastify + TS + Python + SQLite**；全篇统一四档 **`R / P / W / D`**（清理残留 `C`/`L3`）；对齐 bounty `max_rps`（默认 5、可配置上限 30 受熔断约束）；统一 §8 数据模型口径（吸收 `exploration_node` 单表 7 类节点、9 态 `finding`、`finding_case` 判重、`intercept_rule` 三态与 `position` 证据序）；补入 **Token 失效健康检查、W 档回滚失败兜底、去重判重** 三条边界协议（§5.9），并回流内部研究资料对 §5.7/§5.8/§14 的修正。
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
> 配套内部研究《越权检测引擎设计》（身份替换重放 + AuthProbe 四步法 + 垂直越权三路径）。
>
> **v1.0 变更**（探索架构：开放式但终点固定）：
> §4.1 加 W4 探索模块、§4.2 改为"不做利用与后渗透"并点明"探索空间与红队一致"；
> §15 新增 15.13 探索循环（候选四来源 + expected_value 排序）、15.14 intent 模型
> （**只有四类 kind，没有 exploit/escalate/lateral/persist**）、15.15 证明即止
> （分界线在验证之后 + 四条理由）、15.16 停止条件六条、15.17 与参考架构对照（抄哪停哪）。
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
> **v0.6 变更**（Agent 架构与记忆，整体借鉴参考架构的 AI 基础设施）：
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
> **v0.2 变更**（吸收参考架构 skill 层的工程规范，来源：68 个 skill / 493 个 SKILL.md 的实测结构）：
> 新增 §13 Skill 层设计、§14 门禁（Gate）定义；§11 里程碑加"完成定义"列；§12 验收标准改为 checklist。
> **产品定位、三档语义、证据四级、判定三态、20/80 边界均未改动** —— 那些是参考架构缺的，不是它先进的。
> 定位：**证据生产系统**，不是"AI 打洞工具"

---

## 1. 产品定位

### 1.1 一句话

输入一个 URL（最小只需 URL + scope；OpenAPI 与测试账号是可选增强；P1 起可叠加本地源码文件夹作建面/假设输入），输出**每一条都能复现、能定级、能复测**的漏洞报告，并回答"这次发布我到底验了什么、没验什么"。

### 1.2 它是什么

| 是 | 说明 |
|---|---|
| 半黑盒 DAST | 白盒建面（OpenAPI/路由表/前端 bundle；P1 加源码/文件夹输入）+ 黑盒验证（真实 HTTP） |
| 证据系统 | 每条结论挂原始 req/resp + hash + 工具版本 |
| 覆盖率账本 | 能证明"OWASP 92 项覆盖了 78 项，缺哪 14 项" |
| 门禁 | 可进 CI，Critical 未修则阻断发布 |

### 1.3 它不是什么

| 不是 | 理由 |
|---|---|
| 红队/打穿工具 | 不做 getshell、不做横向、不做持久化 |
| **AI 无边界自由发挥** | 探索由 LLM 驱动，但终点固定在“证明”；候选不等于确认，硬边界由代码强制（§15.15 / §15.19） |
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
| 破甲提示词 | 不绕过模型安全策略；拒答用授权上下文 + 验证式任务模板 + 模型池 + 人工兜底解决（§15.19） |
| 自更新 / 卡密 / 设备绑定 | 内部产品 |
| 多租户 / 计费 | 单机版，一人一实例 |
| **用户系统 / 登录 / RBAC**（v0.7） | 单机部署，监听 127.0.0.1；自己写登录反而是攻击面 |
| **SaaS 化 / 云托管**（v0.7） | 分发形态是"拿到代码自己 docker run" |

> **注意区分：不做“利用”，但做“开放式探索”。**
> 探索空间与红队一致（一个目标、多角度、开放式），只是**终点不同**：
> 红队打到拿到权限，我们打到证据齐全。

### 4.3 首个可执行 Demo 纵切（v1.10 新增）

首个可执行 Demo 不按 §4.1 功能清单验收，只验一条端到端纵切：

1. 只输入 `base_url + scope`，不手工填接口路径；
2. 从 HTML / 表单 / JS / robots / sitemap 自动发现 ≥10 个 endpoint 或参数；
3. 选匿名未授权一类，对发现的接口自动生成 control / attack / truth；
4. judge 产出 `confirmed / inconclusive`，每条绑定证据与覆盖账本；
5. 报告可复现，且不把 `skipped / missing` 写成 `not_vuln`。

实现与验收细则见 [`docs/PRD纵向Demo-v1.md`](docs/PRD纵向Demo-v1.md)。本地靶场实测：自动发现 17 个 endpoint，实测 8 个，control/attack 双证据，覆盖账本 9 个跳过项；现有 9 条只读规则保留为 `safe` 回归集。

> **P0 输入边界（v1.14）**：P0 / 首个可执行 Demo 仍只接受 `base_url + scope`（OpenAPI、账号为可选增强）；F1.6 源码/文件夹输入与 F1.7 人工浏览器会话/抓包导入是 **P1** 设计，不纳入 P0 验收。静态候选与人工捕获只能生成 surface / 假设 / 证据候选，不能直接写成 `confirmed` 或 `not_vuln`——结论仍须走动态 control/attack/truth + 复现闸（§5.3 / §14.4）。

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

> **v1.5/v1.6**：认证/授权 + 注入家族的可执行证明标准见 [`docs/证明标准-v1.md`](docs/证明标准-v1.md)（每条带来源、对照、反例与取数上限）。

### 5.3 判定结果三态

```
confirmed     → 进报告、进门禁（先过结论级重复复现 + critic 复检）
inconclusive  → 进人工队列，不计数、不门禁
not_vuln      → 不记录（或仅统计用）
```

**规则判不了的一律 inconclusive，禁止硬判。**

**结论级重复复现（v1.13 硬规则，可复现闸）：**

- confirmed 前必须同条件重放 2–3 次且**全一致**（2/2 或 3/3）；任一次不一致 → 自动降级 `inconclusive`（`reason: not_reproducible | flaky`），**不删证据、不硬判**；"一次成功"不算数、"一次失败"也不算数。
- 分档：默认 **3 次**；确定性只读类可 **2 次**；时序 / 限流 / 盲注类**必须 3 次**（与 E3 "3/3 次一致延迟"一致）。
- **W / D 档例外**：写操作不能重复写（有副作用）→ 不自动重复，走"回滚校验 + 单次证据 + 人工仲裁"，标 `replay_mode=none_write`。
- 预算耗尽时不得硬判 confirmed，标 `inconclusive(reason: budget)`；复现记录（次数 / 每次请求响应指纹 / 一致性）落 `retest`（见 §8）。
- 对照也要重复：噪声基线、双盲对照按同样次数重复；比较前归一化（抹数字 / 空白 / 时间戳 / token），防动态页误报。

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
| 测试账号 | **可选增强**（有账号才跑身份矩阵 / 越权类；没有则相关项标 `skipped: missing_identity`，不得写成 `not_vuln`——v1.13 起不阻断启动） | 可选（没有就跳过 IDOR） |
| 规则执行策略 | **全跑**（覆盖率账本要对账） | 按 ROI 排序，跑 Top 30 |
| 噪音阈值 | confirmed 即出 | confirmed **且** submittable ≥ 60 |
| 去重粒度 | 同轮合并 | **跨轮 + 跨目标**归一 |
| 复核策略 | inconclusive 进人工队列 | **verifier 强制全跑**（误报毁信誉） |
| 输出主文件 | `findings.json`（给 CI） | `submission.md`（直接贴 H1/补天） |
| 分组方式 | 按接口（研发按模块修） | 按漏洞类型 + 价值（分批交） |
| 覆盖率账本 | **核心产出** | 参考项，不展示 |

> **关键约束：bounty profile 下必须校验授权凭证**（授权书编号 / 范围 / 有效期），无凭证拒绝启动。这不是合规姿态，是功能需求——平台被用于未授权目标时，平台方担责。
>
> **v1.5**：`profile` 管“为谁跑”（selfcheck/bounty），`intensity` 管“跑多深”（safe/standard/redteam），两者正交，见 §5.10。

### 5.6 判定三层管线（v0.4 新增；v1.13 先判后验口径）

> **v1.13「先判后验」**：把判定拆成 **模型提案层 → 固定验证闸 → 人工 / critic 例外 → 出口复现闸**。模型可以判（越权等语义命题），但输出一律是 `claimed / candidate + why + evidence_refs`（可发散：候选、假设、intent、关系边、替代解释）；**最终定性权（confirmed / inconclusive / not_vuln）由确定性验证闸与人工仲裁 / critic 给出**——模型提结论，闸门定性。下面的硬排除 / 证据包 / 语义分级 / 人工仲裁四层收编为这套口径的展开。

**先判后验链路（v1.13）：**

```
① 模型提案层（发散，产物一律 claimed / candidate）
   语义判断：越权？业务数据还是展示数据？机制缺陷是否成立？
   输出：结论提案（confirmed 建议 / not_vuln 建议 / inconclusive）+ why + evidence_refs + 置信度自评（只用于排序）
        ↓
② 固定验证闸（收敛，确定性，事先写死）
   证明标准逐条核：证据存在且 hash 匹配 / 对照成立（control·attack·truth、噪声基线、身份矩阵 + 标识画像）/
   归一化比较 / 重复复现 2–3 次全一致（§5.3）/ 取数上限 / 指纹仅作对照与选择（E4 不得单独确认）
   → 通过 = confirmed；明确反证 = not_vuln；不够 / 矛盾 = inconclusive + 原因
        ↓
③ 例外层：高代价 × 高不确定 → 人工仲裁（§5.7）；confirmed 候选 → critic 只读对抗复核（§15.21）
        ↓
④ 出口复现闸（§14 G4）：复核复现记录 + 未决仲裁阻塞 + 覆盖账本；复现不了自动降级
```

越权类的固定验证闸不写"每接口的判定函数"，写**重放策略**：同一请求换身份重放（匿名 / A 读自己正样本 / A 读 B / B 读自己真值）+ 真值比对（见 `docs/internal/越权检测引擎设计.md`）。

> **v1.8**：确定性判定的可执行规格见 [`docs/判定引擎规格.md`](docs/判定引擎规格.md)（15 条标准 → 策略 → 证据 → 三态；参考架构取舍表在同文档）；P0 的 control/attack/truth 步骤见 [`docs/P0探针规格.md`](docs/P0探针规格.md)。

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

### LLM 判定 / 提案的三条硬约束（v1.13 口径）

1. **只判语义，不判事实**：可以提出"这是业务数据 / 这里疑似越权"的语义判断提案，不可以直接定性"这里存在漏洞"——产物一律 `claimed / candidate`，定性权归固定验证闸与人工
2. **必须给 `why` + `evidence_fields`**：没有理由的分级 / 提案直接丢弃（无证据不判）；越界（无 why / 无 `evidence_refs` / 越界定性）不重试，直接拒收进人工队列
3. **结果落库后固化**：同一 finding 不再重复判；落库冻结"输入快照 + 指纹 + 模型 / prompt / 规则版本"，版本升级不追改旧快照、不用当前数据补造旧输入；重算 = 新一轮复测 / 新 run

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

> **v1.4 粒度修正**（回流自 `内部研究资料`）：单条 `finding` 进入 `pending_arbitration` **不阻塞整个 `run` 继续执行**，其余接口与检查照常推进；**仅在 G4（出报告门禁）** 时检查是否存在高优先级未决仲裁（存在则阻断出最终报告）。同时记录 `paused_by`（`rule_conflict | llm_low_confidence | human_review | auto_threshold`），以区分“自动阈值触发”与“人工主动暂停”的恢复策略。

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

> **仲裁旁路只读（v1.13，吸收 artex 边界 ③）**：给仲裁决策包加的 LLM 辅助解释只能解释——**不能调工具、不能改 verdict / 状态**；与 §15.21 critic 一样只读。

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

#### 与参考架构的差异

| 项 | 参考架构 | 本项目 |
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

### 5.10 自测强度与红队档（v1.5 新增）

> 自测不是只跑配置检查。最高强度档允许**只给 `base_url` + `scope`**，由引擎自动建面并做主动红队验证；OpenAPI、账号、流量导入都是可选增强，不是启动门槛。

**三档强度（与 R/P/W/D 四档正交）：**

| intensity | 最小输入 | 允许动作 | 默认环境 | 产出 |
|---|---|---|---|---|
| `safe` | URL + scope | R + 良性 P；不写、不批量、不爆破、低 rps | 生产 | 只读红队报告 + 覆盖账本 |
| `standard` | URL + scope（建议带账号/OpenAPI） | R + P；可做身份替换与真值比对 | staging | 完整 finding + 修复建议 |
| `redteam` | URL + scope（账号/OpenAPI 可选） | R + P + 模型驱动深挖；W 需显式开启并声明回滚 | staging / 授权生产 | finding + 链 + 复测脚本 |

**能力边界（只给 URL + scope 时）：**

| 能测 | 需要账号才能测 | 默认不做 |
|---|---|---|
| 匿名未授权、暴露面、公开参数注入、CORS/头、开放重定向、SSRF/OAST、JS 密钥、公开上传探针、只读业务逻辑 | IDOR/水平越权、垂直越权、角色字段篡改、多租户隔离、可见性差集 | W 写操作（需显式开启）、批量枚举、爆破、D 破坏性 |

**生产 redteam 安全策略：**

- 只读 + 良性 P；W 必须显式开启、声明回滚、使用测试账号与测试对象；D 禁止。
- 每条 finding 只取证明所需最小样本，不下载全量；报告脱敏。
- 低 rps + 时间窗 + 连续 429/403 熔断；WAF 命中判 `inconclusive`。
- OAST 用一次性 token，只验证回连，不访问内网 metadata。
- 支持 kill switch，随时叫停并保留已产出证据。

**覆盖账本（核心产出）：** 每个接口必须写清 `tested / skipped / reason`。只给 URL 时，身份相关项标 `skipped: missing_identity`，不得把“没测”写成 `not_vuln`。**未覆盖孤岛投影（v1.12）**：从探索图读时投影出“有资产、无 probe/fact 覆盖”的孤岛清单，直接驱动下一 wave 与账本的 `missing` 项。

**授权与审批分离：**

- `authorization`（授权）在项目开始时一次性登记：scope、授权书/授权编号、有效期、时间窗；缺失或范围歧义时拒绝启动或询问一次。
- `approval`（审批）只对 W、D、批量枚举、高代价分叉触发；R/P 在 scope 内逐步免审。
- selfcheck 默认“自有资产”，bounty 必须校验授权台账（见 §5.5）。

---

## 6. 功能需求

### 6.1 W1 建面

| ID | 需求 | 验收 |
|---|---|---|
| F1.1 | 解析 OpenAPI 3.x / Swagger 2.0，产出 endpoint + 参数 + 类型 | 覆盖率与规范一致 |
| F1.2 | 解析路由表，与前端调用集合求差集 → **影子接口** | 能列出"后端有、前端没调"的接口 |
| F1.3 | 从 minified bundle 提取 URL/参数，**每条必须带 source{file,line,snippet}** | 无 source 的标 `inferred`，不进主图 |
| F1.4 | 指纹：框架/中间件/版本/组件（轻量识别；`favicon_mmh3` + `technologies[]` 落 `asset_fact`） | 输出到 surface，并按「**指纹三用**」接入（v1.13）：① 对照指纹（框架默认页 / 错误页 / WAF 页 / 软 404 模板）② 检查项 / 载荷 / nuclei 子集选择 ③ 新颖度（product / version）；指纹仅 E4 证据（candidate，不得单独 confirmed）；缺失降级走通用检查，不阻断 |
| F1.5 | 与上一版 surface 求 diff → 变更面 | 供 W2 增量选择 |
| F1.6 | **源码/文件夹输入源（P1，v1.14）**：本地源码目录/压缩包只读解析，提取路由、参数、OpenAPI、前端调用、配置/密钥线索 → surface + `hypotheses`（每条带 `source{file,line,snippet}`） | 文件夹可产出 surface/假设；confirmed 仍须动态 control/attack/truth + 复现闸；未给 URL / 未授权时不出 confirmed / not_vuln |
| F1.7 | **人工浏览器会话与抓包导入（P1，v1.14）**：人工在内置/本机浏览器操作（DevTools/代理录制 HAR/JSONL）→ 按 scope 过滤 + 脱敏 → 导入为 surface 补充与证据候选（`capture_kind=human_capture`） | 导入项带来源/时间/角色；越界 host 拒绝并记录；Cookie/Token/PII 脱敏；只作证据候选，复验 + 重复一致才 confirmed |

**约束**：LLM 只参与 F1.3（语义抽取）与 F1.6（P1 语义抽取/假设提案，必须带 `source{file,line,snippet}`），其余确定性实现。指纹不参与最终定性——可作对照与选择输入，E4 版本 / 配置特征匹配仅 candidate 需人工。

> **指纹三用（v1.13）**：响应模板指纹（`core/models.py` normalize + sha）用于软 404 / WAF / 动态页对照；资产指纹（F1.4）用于检查与载荷选择、对照与新颖度评分。无指纹不阻断（`redteam` 只给 URL + scope 也能跑），映射表（tech → 检查集 / nuclei 800 子集）先留接口、后置补全。

**源码/文件夹输入源（F1.6，P1）口径**：

- **输入**：本地源码目录/压缩包（`source_dir` / 可选 git commit、文件 hash）+ 可选 OpenAPI/URL；文件夹只读，不安装依赖、不执行目标代码、不联网上传源码。
- **产出**：surface（endpoint/参数，每条带 `source{file,line,snippet}`，无 source 标 `inferred`）+ `hypotheses`（静态候选/待验证假设）；LLM 只可做语义抽取/假设提案，输出一律 `claimed / candidate`，无 `path:line` 的拒收。
- **判定边界（铁律不变）**：静态线索只用于建面、选 probe、生成假设；**不得直接给 confirmed / not_vuln**。只有对 URL 执行动态 control / attack / truth 并过复现闸（§5.3 / §14.4）才能 confirmed；没有 URL/scope 时只能出"静态候选（未验证）"，报告里与正式 finding 分开。
- **覆盖账本**：文件夹发现的接口计入 surface 覆盖分母；未动态验证的标 `skipped: static_only`，不得写成 `not_vuln`。
- **安全**：不执行源码、不自动 `npm install` / `pip install`；大文件不进上下文；密钥只留 `path:line` 与指纹、不回显明文；P0 不实现、不落表（P1 实施时补 schema）。

**人工浏览器会话与抓包导入（F1.7，P1）口径**：

- **两条通道分开**：① Playwright/CDP 自动采集（已有 `runtime_harvest`：navigate / click / fill / evaluate / network_log / screenshot）与 ② 人工浏览器会话（人工在内置或本机浏览器操作，DevTools/代理录制导出 HAR/JSONL）。人工模式是"人操作、系统收包"，**不是桌面控制、不自动按 F12、不接管用户浏览器**。
- **导入管线**：HAR/JSONL → 解析 → 按 `scope.allow_hosts` / `deny_paths` 过滤（越界请求拒绝并记账）→ 脱敏（Cookie / Authorization / Token / 手机号等）→ 入 run 作 surface 补充 + 证据候选（`capture_kind=human_capture`，带时间/角色/浏览器 UA）。
- **判定边界**：人工捕获的请求/响应只是 `candidate` 证据；须经 probe 复验（重放走 preflight 执行器并过 G3 scope/档位）且同条件重复一致才 confirmed。仅"在 F12 里看到"不得直接 confirmed。
- **写操作**：捕获到的 W/D 方法不自动重放；W 需显式开启 + 回滚声明，D 拒绝。
- **安全**：导入文件本地处理；报告与导出沿用脱敏规则；用户可删除导入证据；人工会话不绕过 scope / 授权台账。

> 以上 F1.6 / F1.7 均为 **P1**：不改变 P0 的 `base_url + scope` 输入与 M0–M4 里程碑/验收；P0 期间只补文档口径，不写代码、不扩表。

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
| F2.10 | 业务逻辑基础项（金额/状态机/ID 可预测） | P | 默认 P；涉及写/破坏时升 W/D 并走审批 |
| F2.11 | 红队档自动建面与主动验证（`intensity=redteam`） | P | 只给 `base_url + scope` 也能启动；输出覆盖账本与 skipped 原因 |

> **Payload 资产（v1.8）**：种子清单见 `payloads/families.yaml`（10 族，P0 6 / P1 4）；只存元数据，原文在 `payloads/curated/`，不进入 LLM 上下文。规则见 `payloads/README.md`。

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
| F4.6 | 报告两态（v1.12） | 草稿 `DRAFT`（可含 reviewed/inconclusive 标注）→ 人工批量确认 → 正式交付（正式只收 `confirmed`）；Critical 未修走门禁阻断 |
| F4.7 | 多步证据链（v1.12） | 报告内 Burp 风格多步 HTTP 链折叠（请求/响应原文 + 逐步说明），可一键生成证据截图（关键行高亮） |
| F4.8 | 复测与交接包（v1.13） | 复测会话 + 交接包：`report.md / report.json` + 脱敏 `evidence/` + **复测脚本** + 覆盖账本（skipped / inconclusive / 未覆盖孤岛），交被测项目开发方 / 其 Coding Agent 接着修、接着验；Coding Agent 不是 preflight 组件，不内置、不调用（协议见 §15.25） |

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
| **可复现** | 同输入同输出；允许 LLM 参与：F1.3、F3.1、语义判定提案（§5.6 ①）、候选 / 排序 / 关系边提案——全部落库固化（输入快照 + 指纹 + 模型 / prompt / 规则版本），版本升级不追改旧快照，重算 = 新复测轮次；结论级：confirmed 前同条件重复复现 2–3 次全一致（§5.3） |
| **可审计** | 每次工具调用写 decision 记录（谁、对什么、做了啥、为什么允许） |
| **证据完整** | 请求/响应 100% 落盘 + sha256 + 工具名/版本/二进制 hash |
| **限速** | 全局 / 单目标 / 单 endpoint 三级令牌桶 |
| **熔断** | 5xx 突增、WAF 429、封禁文案、响应时间劣化 3× → 立即停并冷却 |
| **性能** | 200 接口全量 ≤ 10 分钟；变更面 ≤ 2 分钟 |
| **安全** | 密钥加密存储；报告脱敏（Cookie/Token/手机号） |
| **可中断** | 任一 stage 完成写 state，断点续跑 |

---

## 8. 数据模型（SQLite 统一收敛版）

> **v1.4 收敛说明**：整合原 `PRD §8`（14 表）、v1.2 身份层（`account`/`probe`）与参考架构探索图/判重设计——将原分散的 `surface_node`/`intent`/`finding` 节点状态合并入单表 `exploration_node` + `exploration_edge`，并补全 `finding_case` 判重与 `intercept_rule` 三态，全库以 **SQLite（Node `better-sqlite3`）** 为唯一落地目标。
>
> - **Phase 1 必建（12 张）**：`project`、`asset`、`scope_rule`、`action_catalog`、`run`、`decision`、`account`、`probe`、`evidence`（含 `probe_id` / `session_role` / `step_index` / `position`）、`finding`（9 态）、`coverage`、`retest`
> - **Phase 2 & 治理扩展（按需启用，14 张）**：`exploration_node`（7 类节点：`begin|goal|intent|fact|finding|hint|digest`）、`exploration_edge`（5 种边：`spawns|derived_from|yields|proves|covers`）、`finding_case` / `finding_case_member` / `finding_case_block`（根因归并 + 黑名单）、`finding_relation`、`chain`、`arbitration`、`intervention`、`intercept_rule`、`cleanup_pending`、`archive`、`llm_record`、`notification_channel`
> - **v1.5 追加（3 张，26 → 29）**：`agent_run` / `payload_family` / `agent_message`（见下方 v1.5 增量）。
> - **v1.6 追加（3 张，29 → 32）**：`retrospective` / `lesson` / `lesson_action`（见下方 v1.6 增量）。
> - **v1.7 追加（1 张，32 → 33）**：`critique`（见下方 v1.7 增量）。
> - **v1.8 追加（2 张，33 → 35）**：`agent_spec` / `memory_doc`（见下方 v1.8 增量）。
> - **v1.9 追加（8 张，35 → 43）**：`capability_check` / `agent_slot` / `evidence_claim` / `residual_unknown` / `asset_segment` / `asset_fact` / `skill_catalog` / `agent_spec_audit`（见下方 v1.9 增量）。

```sql
project(id, name, env, created_at)

asset(id, project_id, kind[host|url|regex|cidr], value, allow_methods,
      deny_paths, authorized_by, expires_at, note)

scope_rule(id, asset_id, effect[allow|deny], pattern, priority)  -- deny 优先

action_catalog(id, name, tier[R|P|W|D], effect[read|probe|write|destructive], timeout_s,
               rate_limit, tool, version_pin)

run(id, project_id, tier[R|P|W|D], status[pending|running|paused|settling|done|failed|aborted],
    paused_by, baseline_run_id, snapshot_id, approval_by, started_at, finished_at,
    state_path, profile, intensity[safe|standard|redteam])
                                          -- profile v0.3: selfcheck | bounty；intensity v1.5

decision(id, run_id, action, target, verdict[allow|ask|deny], reason, ts)  -- 闸门裁决日志

evidence(id, run_id, probe_id, session_role, step_index,
         purpose[control|positive|attack|truth|baseline|followup], position,
         req_head, resp_head, req_raw, resp_raw,
         req_sha256, resp_sha256, norm_sha256, body_path, body_bytes,
         duration_ms, tool, tool_version, tool_sha256, ts)

finding(id, run_id, probe_id, check_id, standard_id, endpoint, param, verdict, severity,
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

retest(id, finding_id, ts, result[reproduced|fixed|inconclusive], evidence_id,
       -- v1.13 扩列（吸收 artex finding_retests）：独立复测会话 + 结论级重复复现记录
       status[pending|running|completed|failed|stopped], session_id, summary, evidence_md, error,
       replay_count, replay_mode[auto|manual|none_write], snapshot, started_at, finished_at)
-- 同一 finding 同时只允许一条 pending/running 复测（唯一活动索引）；历史永久保留

-- v1.2 身份层：账号池 + 探测单元
account(id, project_id, role, auth_type, secret_ref, profile, enabled, created_at)
probe(id, run_id, check_id, kind[idor|priv|anon], endpoint, param,
      standard_id, standard_version, strategy, strategy_version, tier[R|P|W|D],
      budget_json, plan_json, hypothesis, expected_evidence, verdict, reason, created_at, finished_at)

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

#### v1.5 增量（多 Agent 与 payload 资产，26 → 29 张）

```sql
-- 临时子 agent 每次派发一条记录；status 含 refused，用于拒答率统计
agent_run(id, run_id, intent_id, profile[scout|hunter|verifier|advisor], model,
          status[pending|running|done|failed|blocked|refused],
          budget_requests, used_requests, output_schema, result_ref,
          error, started_at, finished_at)

-- payload 资产注册表：只存元数据与来源，不把 payload 原文灌进 LLM 上下文
payload_family(id, family, context[query|body|path|header|cookie|json|multipart],
               encoding[raw|url|double_url|unicode|html],
               signal[error|boolean|timing|oast|echo],
               risk_tier[R|P|W|D], safe_marker, source, license, enabled)

-- 子 agent 的反问/建议/结果消息；orchestrator 校验后落 exploration_node
agent_message(id, run_id, intent_id, author, kind[question|suggestion|result],
              confidence[observed|inferred], payload, evidence_refs, created_at)
```

`exploration_node.payload` 约定字段：`author` / `intent_id` / `profile` / `lease_owner` / `budget_requests`（JSON 内约定，不新增列）。`probe.kind` 枚举同步扩展为 `idor|priv|anon|tamper|flow|race|idem|graphql|ws`（服务端白名单校验）。

#### v1.6 增量（复盘与成长，29 → 32 张）

```sql
retrospective(id, run_id, summary, coverage_json, metrics_json, report_path, created_at)

lesson(id, project_id, source_run_id, scope[run|target|global], target,
       category[rule|proof|prompt|model|surface|tool], title, statement,
       evidence_refs, occurrences, confidence[low|medium|high],
       status[candidate|validated|applied|retired], expires_at, created_by, created_at)

lesson_action(id, lesson_id,
              action_type[rule_gate|regression_case|proof_update|prompt_update|model_route|surface_heuristic],
              target_ref, status[proposed|approved|done|rejected], owner,
              applied_at, metric_before, metric_after)
```

**v1.6 约束**：`lesson.evidence_refs` 为空只能是 `candidate`；`global` 需 ≥3 次独立运行或人工批准；`target` 必须有 `expires_at`；`lesson_action` 应用前必须重跑校准集，指标下降回滚。

#### v1.7 增量（对抗式复核，32 → 33 张）

```sql
critique(id, run_id, intent_id, target_ref, author, model,
         verdict_challenge[confirm|downgrade|need_evidence|no_material_objection],
         material_defects, alternative_explanations, missing_evidence, suggested_next_steps,
         confidence[low|medium|high], what_would_change_mind,
         decision[pending|accepted|rejected|need_evidence|ignored],
         forwarded_to_main, user_note, created_at, resolved_at)
```

**v1.7 约束**：`critic` 只读、不碰目标、不写 finding；`material_defects` 非空时 `verdict_challenge` 至少为 `need_evidence` 或 `downgrade`；材料性反驳未解决前不得维持 `confirmed`；只有用户勾选的 critique 才 `forwarded_to_main`。

#### v1.8 增量（自定义 Agent 与记忆 Wiki，33 → 35 张）

```sql
agent_spec(id, version, name, base_profile[scout|hunter|verifier|advisor|retro|critic],
           system_prompt, tools, tier[R|P|W], budget, output_schema,
           status[draft|validated|active|retired], created_by, approved_by,
           expires_at, metrics_json, created_at)

memory_doc(id, path UNIQUE, scope[target|global], project_id, target,
           title, summary, tags, body_sha256, source_run_id, confidence[low|medium|high],
           status[candidate|validated|canonical|deprecated], expires_at, updated_at)
```

**v1.8 约束**：`agent_spec.tools` 必须是 base_profile 工具的子集；`tier` 不得超过当前 run；自定义 prompt 不得覆盖 scope/tier/证据/输出契约；`agent_run` 增加 `spec_id/spec_version`；`memory_doc` 的真相源是 `memory/**.md`，DB 只做索引，**不做向量/RAG**。

**v1.8 执行层补充**：`probe` 加 `standard_id/standard_version/strategy/strategy_version/tier/budget_json/plan_json`；`evidence` 加 `purpose/duration_ms/body_path/body_bytes/req_head/resp_head`；`finding` 加 `probe_id/standard_id`。

#### v1.9 增量（ECC/purge 工程机制，35 → 43 张）

```sql
-- 开工前能力预检：技能/环境变量/二进制/凭据/外部基础设施/模型/浏览器/网络
capability_check(id, run_id, check_key, category[skill|env|binary|credential|infra|model|browser|network],
                 status[ok|missing|degraded|skipped], detail, evidence_ref, checked_at)

-- 每 run 固定 N 个执行槽（默认 3）；派活先 acquire，结束/崩溃自动 release
agent_slot(id, run_id, slot_no, agent_run_id, state[free|leased|released|expired],
           lease_until, acquired_at, released_at, note)

-- 子 agent 回报的“claimed”证据；orchestrator 验证后升级为 observed
evidence_claim(id, run_id, agent_run_id, operation, parameters, result,
               confidence[claimed|observed|derived|inferred],
               authority[tool-output|database-record|screenshot|request-replay|subagent-report|operator-input],
               ev_hash, status[unverified|verified|rejected|superseded],
               verified_by_evidence_id, limitations, supporting_claim_ids, raw_ref,
               created_at, verified_at)

-- 未解决项台账：证据不足/被挡/路线未走完的问题，驱动下一 wave
residual_unknown(id, run_id, question, status[open|investigating|blocked|contradicted|resolved|withdrawn],
                 severity[low|medium|high|critical], domain,
                 supporting_claim_ids, contradicting_claim_ids,
                 recommended_probe, resolution, created_by, created_at, resolved_at)

-- 资产段（CIDR/ASN/组织），asset 可挂 segment_cidr
asset_segment(cidr PK, ip_start, ip_end, org, asn, country, city, source,
              first_seen, last_seen)

-- 资产事实：DNS/端口/服务/指纹/头/技术栈/观察/端点，全部带 provenance
asset_fact(id, asset_id, kind[dns|port|service|fingerprint|header|tech|observation|endpoint],
           key, value, confidence, provenance[passive|active|manual|imported|agent],
           tool, evidence_id, raw_ref, first_seen, last_seen)

-- 技能库存与运行时加载白名单
skill_catalog(id, skill_id, version, path, sha256, scope[builtin|user|project|plugin],
              stage_allowlist, status[active|disabled|retired], usage_count,
              last_used_at, retired_reason, created_at)

-- agent_spec 激活前的静态审计（AgentShield 式）
agent_spec_audit(id, spec_id, spec_version, status[pass|warn|fail], findings,
                 report_path, audited_by, audited_at)
```

**v1.9 约束**：

- `asset` 补列：`segment_cidr`（引用 `asset_segment.cidr`）、`state`、`scope`、`priority`、`potential`、`assess_reason`、`discovered_at`、`last_seen`；`scope` 只允许 `external|internal`，`state` 只允许 `unknown|alive|dead|filtered`。
- `agent_message.kind` 扩为 `question|suggestion|result|claim|verification|hook`；`confidence` 扩为 `claimed|observed|derived|inferred`。
- `lesson` 增加 `decay_score` / `last_seen_at` / `promoted_at` / `evolved_skill_id`；`lesson_action.action_type` 增加 `instinct_promote` / `skill_evolve`。
- 只有 `observed` 能进 `finding`；`claimed` 必须由 orchestrator 用 DB/工具/请求重放验证后升级；未解决项必须落 `residual_unknown`，不得写 `not_vuln`。
- `agent_spec_audit.status='fail'` 时 `agent_spec.status` 不得进入 `active`；审计报告落 `runs/<id>/audit/`，不进模型上下文全文。
- 技能加载默认 `max_skills=12`、`max_skill_bytes=65536`；`stage_allowlist` 为空表示当前 stage 不加载。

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
└────────────────────────┬───────────────────────────────┘
                         │ 报告之后，异步
                         ▼
┌────────────────────────────────────────────────────────┐
│ Phase 4 · 复盘与成长                                    │
│   运行复盘 → 候选 lesson → 校验 → 应用 → 指标回看      │
│   三层 scope：run / target / global；不自动改规则       │
└────────────────────────────────────────────────────────┘
```

> 结果节点（confirmed / inconclusive / 链锚点）可触发 §15.21 `critic` 复核；critic 只读，用户决定是否转发主 agent。材料性反驳未解决前，结果只能保持 `inconclusive`。

### 技术选型（v0.8：TS + Python 双栈）

**分工原则：Node 管状态，Python 管计算。**

| 层 | 技术 | 职责 | 理由 |
|---|---|---|---|
| **前端** | Vue 3 + TypeScript + Vite | 五个页面（配置/任务/报告/仲裁/成长） | 类型安全 + 组件生态 |
| **API + 编排** | **Fastify + TypeScript** | 任务队列、run 状态机、DB、报告渲染、DTO | **有状态的东西集中在 Node** |
| **采集** | **Python 3.11** | playwright、httpx、bundle 解析 | 爬虫生态最强 |
| **判定** | **Python 3.11** | 规则引擎、YAML、LLM 调用 | PyYAML + LLM SDK 首选 |
| **共享类型** | `packages/shared/src/dto.ts` | Finding / Evidence / Run / Surface | 一份定义，前端后端同时校验 |
| **通信** | Node `spawn` Python，stdout 走 **JSONL** | 事件流 | 崩溃隔离 + core 可独立跑 |
| **存储** | SQLite（better-sqlite3，**Node 侧**） | 统一收敛 Schema（Phase 1 12 + 扩展 14 + v1.5/v1.6 6 表，共 32 张） | 零配置，同步 API |
| **认证** | **无**（监听 `127.0.0.1:5090`） | — | 网络层隔离零漏洞 |
| **工具** | httpx / nuclei / trivy / playwright / ffuf / 自建 OAST | Python 侧 spawn | 6 个封顶 |
| **分发** | Docker 双 runtime 镜像 | — | `docker compose up` 一行启动 |

> **v1.5 工具边界**：`playwright` 只作为浏览器工具（CDP/截图/运行时抓包），不做桌面控制；命令执行走精选工具集 + 录制代理 + guard，不提供宿主裸 shell/PowerShell（详见 §15.19）。
>
> **关于参考架构的能力（v1.7 澄清）**：参考架构本身**能写、能打穿**（Bash/Kali + 开放 intent + pentest/exploit 角色）；本产品限制的是**执行环境（sandbox 容器）和档位（R/P/W/D）**，不是参考架构的能力。不要把“我们只证明”误读成“参考架构不能写”。
>
> **v1.8 技术栈决定（SSH 对远端实测）**：已选 **A：Node 20 + Fastify + TS + better-sqlite3 + Python 3.11**；仓库待补 `packages/api|web|shared`。`deploy/requirements.txt` 已移除 FastAPI/uvicorn/pydantic 残留。前端框架待定：现有设计是 Vue 3；若复用 DeepSeek 的 Web UI，必须以它的仓库/许可证为准（官方 UI 不一定开源，且可能不是 Vue）。**未补 `packages/` 前 Docker 构建仍会失败。**
>
> **LLM 接入（DeepSeek）**：优先用 OpenAI 兼容协议，`base_url=https://api.deepseek.com`，模型 `deepseek-chat` / `deepseek-reasoner`；流式 SSE、重试、token 记账走 `llm_profiles` / `llm_record`。注意：DeepSeek 的 `web_search` 只在其 Anthropic 兼容端点可用，OpenAI 协议会拒绝；需要搜索时单独配 Anthropic 协议 profile。
>
> **第三方 UI/代码复用**：复用 DeepSeek 或其他仓库前先核对 LICENSE、是否允许商用/改配、品牌与素材授权；官方 API 示例（OpenAI 兼容）可直接参考，Web UI 源码不要默认“直接抄”。
>
> **v1.8 API 契约**：Fastify 路由、DTO、JSONL/SSE、run/probe 状态机见 [`docs/API-DTO与任务状态机.md`](docs/API-DTO与任务状态机.md)。
>
> **v1.8 Web/沙箱**：页面与交互见 [`docs/Web页面与交互规格.md`](docs/Web页面与交互规格.md)；执行隔离与 tool gateway 见 [`docs/执行沙箱与工具网关规格.md`](docs/执行沙箱与工具网关规格.md)。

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
> 后者必须由规则 + 证据链给出，否则回到参考架构的不可复现。
>
> **v1.13 口径（先判后验）**：LLM 可以提出结论提案（`claimed / candidate + why + evidence_refs`），但最终定性权仍归固定验证闸与人工 / critic——见 §5.6。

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
| **模型拒答/消极执行**（v1.5） | 授权上下文（自有资产/授权台账）+ 验证式任务模板 + 工具承载动作 + `llmpool` 拒答路由 + 人工兜底；用 3 模型 × 5 措辞 × 10 probe 的实验量拒答率，未达标不扩红队档 |
| **经验学歪/记忆污染**（v1.6） | lesson 必须带 `evidence_refs`；`global` 需 ≥3 次独立运行或人工批准；`target` 带过期；应用前重跑校准集，指标下降回滚；用户可 pin/删除 |
| **critic 噪音/夺权/瓶颈**（v1.7） | 只对结果节点触发；材料性门槛（具体替代解释/证据矛盾/缺对照）；允许“无材料性反驳”；每 run 限额与缓存；critic 无网络/不写库/不派任务；用户未回复按严重度超时处理 |
| **自定义 agent 越权/膨胀**（v1.8） | base profile + 工具交集 + tier 上限 + prompt 硬约束最后拼 + 冒烟/审批 + TTL/数量上限 + 指标退役 |
| **能力假可用**（v1.9） | `capability_preflight` 用真实加载/真实二进制/真实网络检查；`missing` 阻断 redteam；`degraded` 写限制；不靠“应该能用” |
| **slot 死锁/饥饿**（v1.9） | 租约超时回收 `expired`；子 agent 结束/崩溃自动 release；每 run 有硬上限；排队按 intent 优先级，不无限重试 |
| **claimed 污染/假完成**（v1.9） | claim 默认 `unverified`；只有 observed 进 finding/coverage；未升级 claim 与 residual_unknown 数量进报告；orchestrator 必须查库 |
| **外部技能包膨胀/上下文污染**（v1.9） | 只扫 3 个显式 skill roots；`max_skills/max_skill_bytes`；stage_allowlist；90 天未用退役；不加载全量市场目录 |
| **静态审计误伤/绕过**（v1.9） | 审计分 pass/warn/fail；fail 阻断 active；warn 人工确认；审计只读、不执行 spec；报告落盘不进模型全文 |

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

### 12.8 自测红队档（v1.5 新增）

- [ ] 只给 `base_url + scope` 能启动 `intensity=redteam`；OpenAPI/账号缺失时不阻断，只降级并记录 `skipped` 原因
- [ ] 覆盖账本对每个接口给出 `tested / skipped / reason`；身份相关项标 `missing_identity`，不得写成 `not_vuln`
- [ ] 生产 redteam 默认不写、不批量、低 rps；W 需显式开启并校验回滚；D 全部拒绝
- [ ] 每条 confirmed 绑定证据与复测脚本，取数不超过配置上限
- [ ] 模型拒答率实验：3 模型 × 5 种验证式措辞 × 10 个真实 probe，完成率/拒答率/编造率可量化；未达标时红队档只保留 `safe/standard`

### 12.9 复盘与成长（v1.6 新增）

- [ ] 每次 run 结束自动生成 `retrospective`（覆盖、三态、证据完整度、成本），不阻塞报告
- [ ] 候选 lesson 必须带 `evidence_refs`；无证据只能 `candidate`，不能自动应用
- [ ] `global` lesson 需 ≥3 次独立运行或人工批准；`target` lesson 必须有 `expires_at`
- [ ] `lesson_action` 应用前重跑校准集与回归集；precision/recall 下降则回滚
- [ ] 复盘指标可查：重复误报率、规则 precision/recall、复现率、拒答率、lesson 应用率

### 12.10 对抗式复核（v1.7 新增）

- [ ] `critic` 只在结果节点触发，不参与全程；只读、无网络、不写 finding
- [ ] 成功结果必须给“材料性缺陷或 `no_material_objection`”，失败结果给“探针无效/被拦/路线封死/真没问题”分类与下一步
- [ ] `material_defects` 非空时，`confirmed` 必须降为 `inconclusive`，直到补证或用户裁决
- [ ] critic 输出在 UI 与结果并列展示；用户可讨论、勾选转发；未勾选不自动进主 agent
- [ ] 每 run 有 critic 调用/成本上限；相同证据哈希缓存，不重复反驳
- [ ] critic 裁决进 `critique` 表并回流 §15.20 lesson；`no_material_objection` 也有记录

### 12.11 自定义子 Agent（v1.8 新增）

- [ ] `agent_spec.tools` 是 base profile 工具的子集；`tier` 不超过当前 run；`prompt` 不覆盖 scope/tier/证据/输出契约
- [ ] selfcheck R/P 冒烟通过自动 active；W 与自定义工具必须人工；bounty 全部人工
- [ ] 每个 spec 有版本、TTL、数量上限；连续失败/指标差自动 retired
- [ ] worker 通过 writeback 工具 append-only 写 fact/asset/finding，orchestrator 合并
- [ ] `agent_run` 记录 `spec_id/spec_version`，可按 spec 统计成本/成功率/拒答率

### 12.12 记忆 Wiki（v1.8 新增）

- [ ] 真相源是 `memory/**.md` + YAML frontmatter；`INDEX.md` 与 FTS5 可从文件重建
- [ ] 检索为 FTS5/BM25 + tags + 老化，**无向量依赖**
- [ ] run 结束能写/更新 lesson wiki；`target` 有 `expires_at`；`global` 有 ≥3 次/人工晋升门槛
- [ ] 不存原始响应/PII/Token；用户可 pin/删除；过期/指标下降标 `deprecated`
- [ ] 热记忆 + 按需 recall 可用，引用带 `path`

### 12.13 外部工程机制吸收（v1.9 新增）

- [ ] `capability_preflight` 在 redteam 首个工具调用前执行；`missing` 项阻断 redteam，`degraded` 写入 context_pack
- [ ] `agent_slot` 默认 3 个；派发必须 acquire，结束/失败/崩溃自动 release，租约超时标 `expired`
- [ ] 子 agent 返回默认 `claimed`；只有 `observed` 能进 finding；未升级 claim 不得计 `tested`
- [ ] `residual_unknown` 未闭环数量可在报告/retro 中查到；不得静默丢失
- [ ] 资产事实按 `asset_fact` append-only 写入，带 provenance/tool/evidence；不覆盖历史
- [ ] skill 只从 3 个显式根加载；`max_skills/max_skill_bytes` 生效；90 天未用可退役
- [ ] `agent_spec_audit` 为 fail 的 spec 不得 active；审计报告落 `runs/<id>/audit/`
- [ ] lesson 的 confidence/decay/promote/prune/evolve 可查；`skill_evolve` 只提案不自动上线
- [ ] 明确不抄清单（宿主补丁/破甲/webshell/隧道/横向/计分）在代码与工具目录中均不存在

### 12.14 双轴闸门与复现（v1.13 新增）

- [ ] G1 分档：只给 URL + scope（无论 profile / intensity）能启动；缺 OpenAPI / 账号 / 画像只降级 + 记 skipped（`missing_identity`），不拒启动；只有 scope 缺失 / 过期或 bounty 缺授权凭证才拒绝启动
- [ ] 越权五道闸（目标白名单 / 授权凭证 / 档位 / 审批 / 快照）在 §14 有正式定义并挂在 G3；R/P 在 scope 内免审、bounty 下 W 缺省免审，不出现"每一步都要审批"
- [ ] confirmed 前同条件重复复现 2–3 次全一致（默认 3；确定性只读 2；时序 / 限流 / 盲注 3）；任一不一致自动降级 inconclusive 且不删证据；W/D 标 `replay_mode=none_write`
- [ ] 模型判定提案一律 `claimed / candidate`（带 why + evidence_refs），最终三态由固定验证闸 / 人工 / critic 给出；无 why / 无 evidence_refs 的提案被拒收
- [ ] G4 出门检查：evidence ID + 复现记录 + critic 无未解决 `material_defects` + inconclusive 已归档 + 覆盖账本 + 无高优先级未决仲裁；未决仲裁阻塞而非降级
- [ ] critic 作为报告前自动复检：confirmed 候选默认过 critic（模型提案 / 高危 / 高价值强制，低价值按需 / 抽样）；critic 仍无网络、不碰目标、不做重放
- [ ] 复测会话（§15.25）独立会话、最小 PoC、`reproduced / fixed / inconclusive` 三态；只有成功且 `fixed` 自动改状态；同一 finding 唯一活动复测
- [ ] 交接包（F4.8）产出 report.md/json + 脱敏证据 + 复测脚本 + 覆盖账本；Coding Agent 不被 preflight 调用；发请求只走 preflight 执行器
- [ ] 版本固化：输入快照 + 指纹 + 模型 / prompt / 规则版本落库，旧快照不追改、不用当前数据补造旧输入
- [ ] 指纹三用（对照 / 检查与载荷选择 / 新颖度）生效；E4 指纹不得单独 confirmed；指纹缺失降级走通用检查不阻断
- [ ] artex 三条工程边界生效：黑名单解码后再匹配（仅 §4.2 红线）、审批快照不完整强制转人工、审批 / 仲裁旁路只读
- [ ] 闸门动作三档（阻断 / 降级 / 仅记录）在每条闸门声明；行为轴 fail-closed、结论轴 fail-soft；读操作降级放行、写操作从严

### 12.15 源码/文件夹输入与人工抓包（P1，v1.14 新增；P0 不验）

- [ ] 源码/文件夹输入只读解析本地目录/压缩包，产出 endpoint/参数/假设，每条带 `source{file,line,snippet}`；无 source 标 `inferred`
- [ ] 不执行目标代码（不安装依赖、不运行目标、不联网上传源码）；大文件不进 LLM 上下文；密钥只留位置/指纹、不回显明文
- [ ] 静态候选只作 `hypotheses` / 候选：未动态验证前不得出现 `confirmed` / `not_vuln`；报告把"静态候选（未验证）"与正式 finding 分开
- [ ] 文件夹发现但未动态验证的接口进覆盖账本标 `skipped: static_only`，不写成 `not_vuln`
- [ ] 人工浏览器会话与抓包导入：HAR/JSONL 经 scope 过滤（越界 host 拒绝并记录）+ 脱敏（Cookie / Authorization / Token / PII）后入库；证据带 `capture_kind=human_capture`、时间、角色
- [ ] 人工捕获只作证据候选：经 probe 复验（重放只走 preflight 执行器、过 G3）+ 同条件重复一致才可 `confirmed`；不得由人工/模型直接改三态
- [ ] 捕获到的 W/D 请求不自动重放；W 显式开启 + 回滚声明，D 拒绝
- [ ] 人工会话不是桌面控制 / 不接管 F12；Playwright 自动采集与人工捕获两条通道并存且互不替代

---

## 13. Skill 层设计（v0.2 新增）

> 结构模式来自对参考架构 68 个 skill / 493 个 SKILL.md 的实测观察。详见 `Skill编写规范.md`。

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

### 13.6 Skill 加载、库存与退役（v1.9，吸收 ECC）

> ECC 的教训：技能包越大越容易污染上下文；purge 的修正：`includeDefaultRoots:false`，只扫显式根。preflight 采用后者。

**加载顺序与硬上限：**

```text
skill_roots（高 → 低优先级）：
  1. <project>/.preflight/skills
  2. <user>/skills
  3. builtin/skills
只扫这三个根；不扫全局 .agents/skills、插件市场全量目录。

每个 stage 只加载 stage_allowlist 命中的 skill；
max_skills=12，max_skill_bytes=65536；超出按“阶段相关性 + 最近使用”截断。
```

**`skill_catalog` 字段**：`skill_id/version/path/sha256/scope/stage_allowlist/status/usage_count/last_used_at/retired_reason`。

**stocktake（技能盘点）规则：**

- 每次加载/命中 `usage_count++`、刷新 `last_used_at`。
- 90 天未使用且 `confidence` 无提升 → `retired`；不删除文件，只从加载目录移除。
- 连续 3 次加载失败/执行失败 → `disabled`，并在 `capability_check` 记 `missing`。
- 同 `skill_id` 多版本：默认取最高 `version`；回放/校准固定 `version`，不随目录漂移。
- 用户可 pin 关键 skill；pin 的不参与自动退役。

**与 hooks 的分工：**

| 时点 | 动作 | 约束 |
|---|---|---|
| session_start | 载入热记忆 + 当前 stage 的 skill 索引 | 只给索引，不灌全文 |
| pre_compact | 落 checkpoint（当前 intent/证据/待决问题） | 成对保护 tool_call/tool_result |
| session_end | 触发 retro + 更新 skill 使用统计 | 不阻塞报告 |
| tool_pre/tool_post | 记录工具、参数摘要、结果哈希 | 不记录完整敏感响应 |

不改宿主、不注入 prompt、不绕过审批；hooks 只做记录/加载/checkpoint。

---

## 14. 门禁与闸门（Gate & Gate Rails，v1.13 两轴重写）

术语：**门禁** = 流水线上的位置（G1–G4）；**闸** = 横切不变式（越权闸、可复现闸）；**发布门禁** = CI 里 Critical 未修阻断（§6.4 / F4.2），三者不要混用。

### 14.1 两道硬边界

| 轴 | 闸 | 管什么 | 默认动作 | 挂点 |
|---|---|---|---|---|
| 行为安全轴 | **越权五道闸**（目标白名单 / 授权凭证 / 档位 / 审批 / 快照） | 能不能做这个动作 | **fail-closed：默认 deny** | G3，逐请求 / 逐工具调用 |
| 结论可信轴 | **可复现闸**（无证不判 / 分级匹配 / 重复复现 / 没测≠安全 / 同输入同输出） | 凭什么算 confirmed、能不能再来一次、没测怎么算 | **fail-soft：默认降级 inconclusive**，不允许"警告后仍 confirmed" | judge 出口 / finding 跃迁 / G4 / 复盘回归 |

### 14.2 流程门禁 G1–G4（挂载点）

| 门禁 | 触发点 | 检查项 | 不通过时 |
|---|---|---|---|
| **G1 输入门** | 开跑前 | 任何 profile / intensity：目标 URL 可解析、scope 台账存在且未过期；bounty 另需授权凭证（编号 / 范围 / 有效期）。OpenAPI / 测试账号 / 标识画像为**可选增强**：缺失不拒启动，降级 + 记账（见下方分档） | 拒绝启动，列出缺哪项（仅 scope / 授权类缺失拒绝；增强项缺失降级放行） |
| **G2 面门** | W1 结束、进 W2 前 | `surface.json` 非空 / 无 source 的已标 `inferred` / 影子接口已列出 | 退回补面，不许带残缺面进验证 |
| **G3 执行门** | 每次工具调用前 | scope 命中 / 档位允许该 effect / 速率未超 / 未熔断（+ 审批与快照，见 14.3） | 拒绝该次调用并记 `decision` |
| **G4 出门** | 出报告前 | 每条 confirmed 有 evidence ID **且过可复现闸**（重复复现 2–3 次全一致，§5.3）/ confirmed 候选已过 critic 复检且无未解决 `material_defects` / inconclusive 已归档 / 覆盖率账本已生成 / 无高优先级未决仲裁 | 不许出报告；复现不了自动降级 inconclusive（不删证据） |

> **G1 分档（v1.13 定稿）**：只用 URL + scope 也能测；账号是可选增强（有账号测得更全，尤身份矩阵 / 越权类）。只有 scope / 授权类问题拒绝启动，其余缺项降级 + 记账，不拦：
> - 任何 profile / intensity：无目标 URL、scope 台账缺失或过期 → **拒绝启动**
> - bounty：缺授权凭证（授权书编号 / 范围 / 有效期）→ **拒绝启动**（§5.5）
> - 缺 OpenAPI → 不拒：建面走 URL 自动发现，覆盖账本标 `skipped / missing`
> - 缺账号 / 标识画像 → 不拒：匿名、暴露面等照跑；身份矩阵 / 越权类标 `skipped: missing_identity`（不得写成 `not_vuln`）
> - redteam 缺 `capability_preflight` 必需项 → 不进 redteam（已有硬规则），降 `safe / standard` 或停在预检

### 14.3 行为轴 · 越权五道闸（v1.13 从 README 收编）

| 闸 | 规则 | 生效点 / 落地 |
|---|---|---|
| **目标白名单** | 未在 scope 中的主机拒绝访问；`deny_paths` 优先于允许 | G3 逐次校验 scope 命中；core 证据落盘校验 expected_host |
| **授权凭证** | `authorization` 在项目开始时一次性登记：scope、授权书 / 编号、有效期、时间窗；bounty 必填，无凭证拒绝启动 | G1 输入门；缺失或范围歧义 → 拒绝启动或询问一次 |
| **档位** | 操作四档 R 只读 / P 探测 / W 可清理写（需回滚）/ D 破坏性（需审批，默认禁止）；强度三档 safe / standard / redteam 与四档正交 | 出口约束（R/P 只放行读方法）；G3 校验档位允许该 effect |
| **审批** | 只对 W、D、批量枚举、高代价分叉触发；R/P 在 scope 内免审；bounty 下 W 在授权范围内免审 | G3 `intercept_rule` 三态 + `approval_token`；`timeout_action=deny`（挂起超 60s 自动拒绝）；子 agent 的 `ask` 上浮父会话 / 工作台 |
| **快照** | W 档动手前留快照、可回滚；回滚失败立即暂停后续所有 W 档动作，写 `cleanup_pending` 并在报告顶部标红 | §5.9；同账号 update 型操作串行锁 |

**G3 必须默认 deny**，读 `decision` 表：

```
G3 是唯一逐个请求生效的门禁，它读 decision 表：
  allowed = scope.match(target)
        AND tier >= action.required_tier
        AND rate.ok(target)
        AND not circuit_open(target)
        AND (effect != write OR approval_token != null)
```

受 `intercept_rule` 三态（`allow | ask | deny`）与 `timeout_action=deny`（挂起超 60s 未批自动拒绝）约束；任何一条不满足走拒绝路径，不允许"警告后放行"（参考架构的 `intercept_rules` 默认 `allow`，是反面教材）。Phase 2 探索启动时必须将 `scope.deny_paths` 与 `write_deny` 注入 system prompt 顶部（`constraintBlock`），放在探索启发式之上。

**拦截规则试跑器与命中统计（v1.12，吸收 dsh-pentester）**：`intercept_rule` 除三态执行外，提供**试跑器**（输入一条拟执行的 `tool_name` + `tool_input`，预演命中哪条规则、结果 `allow/ask/deny`，不产生副作用）与**命中统计**（按规则/按 run 计数，进工作台规则面板）。子 agent 触发的 `ask` 审批自动上浮到父会话/工作台，不挂起子会话等人。

**从 artex 抄的三条工程边界（v1.13，机制层照抄）**：
- **黑名单解码后再匹配**：解析 JSON → 取所有字符串值 → 逐层解码（URL decode / unicode escape / 转义）→ 再匹配；只锚 §4.2 红线，不扩大黑名单（防正常 `bash` 误杀）。
- **审批快照不完整强制转人工**：`approval_context` 必须含对象路径 / 大小 / sha256 / 完整源码 / `complete` 标志；不完整不得自动放行。只作用于被审批的那次 W / D / 批量 / 高代价动作，不影响 R/P 与读操作。
- **审批 / 仲裁旁路只读**：给审批或仲裁决策包加的 LLM 解释只能解释——不能调工具、不能改 verdict / 状态。

### 14.4 结论轴 · 可复现闸（v1.13）

| 检查 | 内容 | 挂点 | 不通过时 |
|---|---|---|---|
| **无证不判** | confirmed 必须绑定原始 req / resp + hash + 工具版本 + 角色；LLM 只出提案（`claimed / candidate + why + evidence_refs`），只有 `observed` 能进 finding（§15.24.4） | judge 出口 / finding 跃迁 | 不得 confirmed（默认 inconclusive） |
| **分级匹配** | E1 / E2 才进 Critical 门禁；E3 → probable（不进 Critical）；E4 → candidate 需人工；指纹只作对照与选择，不得单独 confirmed | judge 出口 | 降级到对应等级；Critical 拒绝放行 |
| **重复复现** | confirmed 前同条件重放 2–3 次全一致（默认 3；确定性只读 2；时序 / 限流 / 盲注 3，§5.3）；W/D 用回滚校验 + 人工（`replay_mode=none_write`） | 定性后、报告前 | 任一不一致 → 自动降级 inconclusive（不删证据） |
| **没测≠安全** | 每个接口写清 `tested / skipped / reason`；`skipped / missing` 禁止写成 `not_vuln`；未覆盖孤岛进 `missing` 驱动下一 wave | 覆盖账本 / G4 | 不得出正式报告，先补账本 |
| **同输入同输出** | 无 LLM 路径输出完全一致；有 LLM 的输入快照 + 指纹 + 版本落库固化（不追改旧快照）；三次 confirmed 重合度 ≥90% 作回归验收；lesson 应用前重跑校准集、指标下降回滚 | 复盘回归 | 版本回落 / 回滚，不覆盖历史结论 |

**闸门动作三档（每条闸门必须声明不通过时用哪档）**：
- **阻断**（只留给：无授权凭证 / scope 台账缺失或过期、D 档未审批、scope 外目标）；
- **降级**（结论轴默认：`inconclusive` / `skipped` / `missing` + 原因，不阻塞 run）；
- **仅记录**（watch list，不阻塞，如非材料性 critic 担忧）。

**总则**：行为轴 fail-closed、结论轴 fail-soft；闸门自身故障 / 数据缺失时，**读操作降级放行、写操作从严拒绝**；每个拒绝 / 降级都要给 `reason` 和 hint（下一步怎么办），可解卡、不卡死。

---

## 15. Agent 架构与记忆（v0.6 新增）

> **这一节整体借鉴参考架构的 AI 基础设施**（`norma/noa` 约 140 符号 + `norma/compaction` 20 个）。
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
| `sizing` | 计算每条消息/块大小 | 同参考架构 |
| `sync` | 同步块状态 | 同 |
| **`nudge`** | **注入提示让模型自己压** | 同（核心） |
| `prune` | 修剪已压块 | 同 |
| `truncate` | 大输出截断 + 紧急兜底 | 合并参考架构的 `hideCompressCalls` + `emergencyTruncate` |

**去掉 `hideCompressCalls`**：参考架构要隐藏压缩调用是因为它的压缩对用户透明；我们的 run 目录本来就给研发看，不需要隐藏。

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

> **2026-12-12 原型口径修正**：对话作为工作台唯一主入口；orchestrator 通过白名单工具执行 `scan_target` / `stop_scan` / `get_run_status` / `list_findings` / `get_report` / `check_lab`，不设独立 `mainagent` 第二入口。工具与隔离见 [`docs/Agent运行时与工具.md`](docs/Agent运行时与工具.md)。设计角色仍是 `goals_init` / `planner` / `worker` + 确定性 `judge`。

> **v1.5 修订**：角色形态调整为 **1 个常驻 `orchestrator`（人类接口 + 唯一状态写者）+ 临时子 agent（`scout` / `hunter` / `verifier` / `advisor` / `retro`，一次任务用完即弃）+ 确定性 `judge` 工具**。下表保留为能力对照，协作协议见 §15.19。

> **v1.4 收敛**：统一此前 v0.6（3 角色）、v1.3（引用 `mainagent`）、`内部研究资料`（4 角色）的口径分歧，最终确定为 **3 个轻量化 Agent 角色 + 1 个确定性工具 + 1 个工作台操舵接口**：

| 组件 | 形态 | 职责 | 为什么保留 / 不独立成 Agent |
|---|---|---|---|
| **goals_init** | 单轮 Agent（仅开局） | 将目标/配置拆成可核验 `goal` 与自包含、最小范围的 `constraints` | 避免模糊需求直接进探索；跑完即结束，不驻留 |
| **planner** | 核心 Agent | 读探索图态势 → 排序候选 → 派发 4 类 `intent` → 判定停止 | 深度探索（Phase 2）的唯一决策大脑；态势放 user、约束放 system |
| **worker** | 执行 Agent | 领单一 `intent` → 调工具/发探针 → 增量写回 `asset/fact/finding` | 唯一接触目标发包的执行者，受 G3 门禁与约束红线硬隔离 |
| **judge** | **确定性工具（非 Agent）** | 硬排除 → 证据包 → LLM 语义分级 → 三态出口 | **替代参考架构的 `verifier` agent**，可复现且省去每条 finding 一轮完整对话成本 |
| **工作台操舵** | **人机 API/UI（非 Agent）** | 提供 `add_hint` / `add_intent` / `steer_work` / `set_goals` / `resume_task` / `set_constraints` | 吸收原 `mainagent` 的 6 种操舵能力直接进工作台，避免多对话入口割裂 |

| 参考架构有但我们砍掉的角色 | 理由 |
|---|---|
| `mainagent`（独立对话） | 六种操舵能力已吸收为工作台 API/UI，不再另设聊天总控 |
| `verifier`（独立 Agent） | 改为工具化的 `judge`（规则 + 按需语义分级），不外包给自由对话 Agent |
| `exploit` / `pentest` / `avevasion` / `kb_curator` / `auto` / `worker.intranet` | 终点在“证明即止”，不做打穿、免杀、内网与外部 KB |

**核心区别：参考架构的 11 个角色是“黑盒专家团对话协作”，我们是“确定性工序 + 2 个核心循环角色（planner/worker）+ 工具化裁决”。**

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

对应参考架构的 `ComputeContextBreakdown` / `FormatBreakdown` / `FormatPanel`。
**用途**：研发能看懂"为什么它开始压上下文了"。

### 15.11 与参考架构的差异

| 维度 | 参考架构 | 本项目 |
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

| kind | 干什么 | 对应参考架构 |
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

| 环节 | 红队 / 参考架构 | 本项目 | 说明 |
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

每条停止都要记 `terminal_reason`，报告里告诉用户"为什么停、下一步可以做什么"（参考该架构的 `terminalreason.go`：每个原因配 label + hint）。

### 15.17 与参考架构的架构对照（抄哪、停哪）

| 环节 | 参考实现 0.4.8 | 本项目 | 决定 |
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

### 15.19 多 Agent 协作协议（v1.5 新增，落参考架构的“主 agent 派活”形态）

> 形态：用户只和常驻 `orchestrator` 对话；`orchestrator` 设计任务、组装上下文、派给临时子 agent；子 agent 一次只做一个 intent，返回结构化结果后销毁。**没有常驻 worker，也没有常驻 verifier/advisor。**
>
> 对应关系：`orchestrator` ≈ 原 `planner` + 工作台操舵；`scout/hunter/verifier` ≈ 原 `worker` 的三种 profile；`goals_init` 降为 orchestrator 的开局任务，不再单独常驻；`advisor` 为 v1.5 新增的只读审查角色；`retro` 为 v1.6 新增的只读复盘角色；`judge` 仍为确定性工具。

#### 角色与权限

| 组件 | 形态 | 权限 | 职责 | 禁止 |
|---|---|---|---|---|
| orchestrator | 常驻 | 无直接发包权 | 持有探索图/预算/目标；与用户讨论；派发 intent；合并结果；唯一状态写者 | 不亲自探测、不写 finding |
| scout | 临时 | R | 建面、爬取、可见性差集 | 不发 P/W |
| hunter | 临时 | R/P，可写沙箱脚本 | 深挖假设、换编码/方法/路径 | 不升 W/D、不再派生子 agent |
| verifier | 临时 | R | 补证、真值比对、复现 | 不改结论 |
| advisor | 临时 | 无网络工具 | 只读状态，反问问漏、提替代路线 | 不写图、不写 finding、不直接指挥 |
| retro | 临时 | 无网络工具 | 读 run/证据/指标，生成运行复盘与候选 lesson | 不改规则、不写 finding、不自动应用 |
| critic | 临时 | 无网络工具 | 只读结果 + 证据，成功挑缺陷、失败给方向；输出给用户 | 不改 verdict、不写 finding、不派任务、不碰目标 |
| judge | 确定性工具 | — | 硬排除 → 证据包 → 语义分级 → 三态 | 不是 agent |

#### 任务包（由 orchestrator 定义返回格式）

```yaml
task:
  intent_id: it-0042
  role: hunter               # 第一行角色头；固定 profile 或 agent_spec.name
  profile: hunter            # scout | hunter | verifier | advisor | retro | critic
  goal: "验证 /api/order/{id} 的租户隔离"
  slot: auto                 # orchestrator 先 agent_slot acquire，不占用就不派
  capability_ack: [http, browser, oast]   # 本次任务实际可用的能力，缺失项不得假设
  context_pack:              # 只给相关切片，不给全图
    endpoints: [...]
    params: [...]
    known_facts: [...]
    previous_attempts: [...]
    constraints: [...]
  tools: [http_request, browser, oast, diff, payload_search]
  budget: {requests: 30, seconds: 300}
  output_schema:             # ★ 返回什么由 orchestrator 决定
    verdict: "confirmed|inconclusive|not_vuln"
    poc: "object|null"
    evidence_refs: "array"
    claims: "array"          # 子 agent 的 claimed 证据，必须带 operation/params/result
    new_facts: "array"
    next_hints: "array"
    residual_unknowns: "array"   # 没证完/被挡/需要下一 wave 的问题
    confidence: "claimed|observed"
  stop_conditions: [...]
```

子 agent 只返回 `output_schema` 规定的内容，不直接写库；`orchestrator` 校验后合并。任务包必须含 `context_pack`，否则子 agent 会重复探索。`role` 必须是当前 stage 允许的 profile 或已审计 active 的 `agent_spec`；子 agent 返回的 `claims` 默认是 `claimed`，必须由 orchestrator 用 DB/工具/请求重放验证后才能升级为 `observed` 并写 finding。

#### 黑板格式（v1.12，吸收 dsh-pentester）

探索图按 append-only 黑板落盘（WAL，可重放），四类条目替代群聊广播（长任务省 token）：

| 条目 | 内容 | 约定 |
|---|---|---|
| Goal `G#` | 自测目标与范围（run 目标 + scope 摘要） | 只在开局与改目标时写 |
| Intent `I#` | 派发单元（= 四类 `intent.kind`：verify/explore/chain/retest） | **单 owner CAS 锁防撞单**（`agent_slot` 之外的第二道）；DAG 引用防环；带 lease 与预算 |
| Fact `F#` | 事实条目：**L0 标题 / L1 摘要 / L2 文件证据** | 冲突时**自动暂停依赖它的下游 intent**，由 orchestrator 裁决；`claimed` 不得直接标 L2 |
| Hint `H#` | 操作员实时引导（= 插话/工作台操舵） | 立即送达，不防抖 |

- 世界图以 `assets.jsonl` / `findings.jsonl` 为唯一权威源；黑板只记探索过程，读时按锚点投影；**未覆盖资产孤岛**（有资产、无 fact/probe 覆盖）投影进覆盖账本与下一 wave（§5.10）。
- Watchdog 为确定性状态机（无 LLM 调用）：依赖解阻唤醒、租约心跳、崩溃回收、防抖唤醒，及 `maxIntents` / `maxWakeups` 预算熔断（= §15.16 停止条件的实现形态）。

#### 开工前能力预检（v1.9）

- 进入 `redteam` 档或首次派工具型子 agent 前，必须跑 `capability_preflight`，逐项检查：skill 可加载、env 变量、二进制、凭据、OAST/VPS/browser、model route、网络出口。
- 结果落 `capability_check`：`ok / missing / degraded / skipped`；`missing` 一次性列清“要什么、为什么、给到哪”，等用户补齐；可降级项标 `degraded` 并写清限制（如 FOFA 不可用 → crt.sh/passive DNS）。
- **必填能力缺失时不得进入 redteam**；只能降级到 `safe/standard` 或停在预检。预检结论在正式汇报里复述一次。

#### 并发与预算（v1.9：显式槽位）

- 每 run 初始化 `agent_slot`（默认 3 个）；派发前 `agent_slot acquire`，被拒就是满了，**不重试硬塞**；子 agent 结束/失败/崩溃自动 `release`，租约超时回收为 `expired`。
- 每 wave 并行 2–4 个，但**永远不超过当前 run 的 slot 数**；按**机理不同**分（IDOR 线、注入线、暴露面线），不按接口数量堆并发。
- 每个 intent 带 `budget_requests` 与 `lease`；超时/崩溃回收，标 `exhausted` 或 `blocked`，**不得标成功**。
- 子 agent 深度固定为 1，不允许再派生；全局停止条件沿用 §15.16。
- advisor 连续两轮无新建议 → 收 wave。
- 派发前后各做一次 `session_info` 自检：run 绑定目标与子任务目标一致；子 agent 不得改绑，换目标必须由 orchestrator 显式重绑。

#### 汇报纪律（v1.9）

- 只有四类情况主动汇报：新 finding/新事实、评分/风险等级变化、需要用户出手（缺能力/缺授权/被封）、阶段推进或硬失败。
- 子 agent 每次完成不单独汇报；同一批成果只报一次；无新增就静默继续。用户主动问进度时再完整回答。

#### 工具面与沙箱

| 分组 | 工具 | 用途 | 边界 |
|---|---|---|---|
| 建面 | `surface_build` | 触发爬虫 / JS bundle / OpenAPI / 流量导入，产出 endpoint × param | 只读；结果落 surface，不直接判定 |
| 建面 | `surface_query` | 查接口、参数、各角色可见性 | 只读 |
| 建面 | `fingerprint` | 框架 / 中间件 / 版本指纹 | 只做轻量识别，不跑 14k 模板 |
| HTTP | `http_request` | 原始请求：方法 / 头 / 体 / 角色 / 重定向 / 编码 | 走 G3；记录流量 |
| HTTP | `http_repeater` | 重放已捕获请求并做单点变异 | 一次只改变量；保留原始请求 |
| HTTP | `diff` | 基线 / 攻击 / 真值三路对比（归一化 + 结构 diff） | 只比较，不判定 |
| 浏览器 | `browser` | Playwright/CDP：navigate / click / fill / evaluate / network_log / screenshot | **不是桌面控制**；只开目标/证据页；不按 F12 |
| 带外 | `oast` | 申请 token、轮询回连、列出命中 | 一次性 token；不访问内网 metadata |
| Payload | `payload_search` | 按上下文/编码/信号/风险查 `payload_family` | 只回元数据，不回原文 |
| Payload | `encode_decode` | URL / Base64 / Unicode / HTML / JSON 编解码 | 只做变换，不执行 |
| 执行 | `bash` | 容器内通用命令：curl/python/管道/前后台任务 | 只在 L2/L3 容器；egress 强制走代理（网络层，不靠 env）；黑名单拦 §4.2 红线；2048 MiB/120s |
| 执行 | `script_sandbox` | 一次性 Python/JS 探针 | 同上资源限额；工作目录 `/work` 隔离；脚本 + hash 入证据 |
| 执行 | `external_tool` | 精选外部工具（nuclei/ffuf 等） | 只允许白名单；限速；录制代理 |
| 身份 | `session` | 登录、Token 健康检查、Cookie jar、角色切换 | 每角色隔离；不混用会话 |
| 业务逻辑 | `flow_state` | 记录/回放多步状态机（下单→支付→退款），检测状态跳跃/越权状态 | 只读或 W 档；不批量；每步留证据 |
| 业务逻辑 | `idempotency_replay` | 同一请求/序列重复提交，检测幂等与重放缺陷 | 限速；用测试对象；不重复写真实数据 |
| 业务逻辑 | `race_burst` | 受控并发（小窗口 N 次），检测竞态/限购/提现 | 需显式开启；并发上限；只对测试对象 |
| 业务逻辑 | `value_tamper` | 金额/数量/状态/优惠券字段单点篡改 | 一次只改一个字段；W 需回滚 |
| API 专用 | `graphql` | introspection、单查询、批量、字段级鉴权 | 限深/限量；不拖库 |
| API 专用 | `websocket` | 建连、发帧、收帧、记录握手与消息 | 只连目标；限时长；不持久化连接 |
| API 专用 | `sse` | 订阅事件流，记录消息与时序 | 限时长；不无限读 |
| 流量 | `traffic_search/get/blob` | 回看已访问流量 | 默认只回轻量索引；按需取全文 |
| 证据 | `evidence_write` | 结构化证据（请求/响应/哈希/时序/角色） | 子 agent 只交消息，orchestrator 落库 |
| 协作 | `note_fact` / `ask_user` | 写事实 / 反问 / 建议 | `ask_user` 只允许四类问题，批量给 |
| 输出 | `coverage` / `report` / `cleanup` | 覆盖账本、报告/复测脚本、W 档回滚 | 报告只写已确认；cleanup 按 ID |

> **`judge` 不在这张表里**：它是确定性判定工具，不暴露给子 agent 直接调用；子 agent 只能提交候选，由 orchestrator 交 `judge` 出三态。工具不是越多越好：**P0** 先做 `http_request` / `browser` / `oast` / `diff` / `surface_query` / `evidence_write` / `judge` / `bash` / `script_sandbox`；**P1** 加 `session` / `payload_search` / `http_repeater`；**P2** 加业务逻辑与 API 专用（`flow_state` / `graphql` / `websocket` / `sse` / `race_burst`）。

**命令执行（v1.11 放宽，先宽后紧）**：宿主零 shell/PowerShell；目标侧命令执行只在 L2/L3 沙箱容器内——通用 bash + `script_sandbox`，出站由容器网络层强制走 egress 代理（录制证据），档位约束在出口执行（R/P 只放行读方法）；黑名单只拦 §4.2 红线（反弹 shell/隧道/webshell/凭据/内网横向），后续按实测噪音再收窄。外部工具（nuclei/ffuf 等）白名单管理、argv 直传（禁止 `shell=True`）+ 版本/sha256 校验。Windows 宿主优先 WSL/Kali/容器，宿主只跑主程序。

#### 拒答与模型池

- 自测场景在 system prompt 中如实声明“自有资产/授权范围/只证明不利用”，并使用**验证式任务模板**（见 §6.2 F2.11）。
- `llmpool` 按任务类型路由；拒答自动切换并记录 `agent_run.status=refused`。
- 拒答时生成“可直接发送的请求 + 预期证据”，由人点发送；模型只做分析。
- **不接破甲提示词**：输出不可信、产品过不了合规审，且不解决根因（与 §4.2 一致）。
- 验收指标：3 模型 × 5 种验证式措辞 × 10 个真实 probe，量完成率/拒答率/编造率；未达标时红队档只保留 `safe/standard`（见 §12.8）。

### 15.20 复盘与成长（v1.6 新增）

> 目标：每次测试/挖洞结束，系统能“总结并改变下一次”，而不是写一段没人看的总结。
> 形态：报告之后异步运行；`retro` 临时任务只读，输出 `retrospective` + 候选 `lesson`；应用由人或回放验证后执行。

#### 三层 scope

| scope | 存什么 | 门槛 | 生命周期 |
|---|---|---|---|
| run | 本次覆盖/三态/证据/成本 | 自动 | 跟 run 走 |
| target | 该站稳定特征（WAF/软 404/鉴权习惯） | 1 次观察可记 | 带 `expires_at`，面变失效 |
| global | 跨目标可复用规律 | ≥3 次独立运行或人工批准 | 长期，可 retire |

#### 生命周期

```
candidate → validated → applied → retired
```

- candidate：有 `evidence_refs`，但只出现 1 次或未校验。
- validated：≥3 次独立运行，或人工/回放确认。
- applied：已落成 `rule_gate` / `regression_case` / `proof_update` / `prompt_update` / `model_route` / `surface_heuristic`。
- retired：过期、被证伪、或指标变差后回滚。

#### ECC instinct 吸收（v1.9）

lesson 同时承担 ECC `continuous-learning-v2` 的 instinct 角色，但**只保留与安全测试相关的字段**：

| 字段 | 含义 | 规则 |
|---|---|---|
| `confidence` | low / medium / high | 由证据强度、复现次数、人工确认共同决定；不靠模型自评 |
| `occurrences` | 独立运行命中次数 | 同一 run 内重复只算 1 次 |
| `decay_score` | 0–1，随时间/失败衰减 | 默认 90 天未命中衰减 0.5；被证伪直接 0 |
| `last_seen_at` | 最近一次被证据支持的时间 | 每次命中刷新 |
| `promoted_at` | 从 target 晋升 global 的时间 | 需 ≥3 次独立运行或人工批准 |
| `evolved_skill_id` | 聚类后生成的 skill | ≥3 条同族 lesson 才能提案，不自动上线 |

生命周期扩展为：

```
candidate → validated → applied → retired
                 └─ instinct_promote → global
                 └─ skill_evolve → skill_catalog（提案，需审批）
```

- `prune`：`decay_score < 0.3` 或 90 天未命中且 confidence=low → 标 `retired`，不删除证据链。
- `promote`：target → global 仍执行 §15.20 原门槛；global 被证伪时回退 target 或 retired。
- `evolve`：只生成 `lesson_action(action_type=skill_evolve)`，由人审或回放验证后写 `skill_catalog`；不允许模型自动改 skill 正文。
- ECC 的 `/instinct-status`、`/instinct-export`、`/instinct-import` 对应到 `lesson` 查询/导出/导入 API；导入的 instinct 一律 `candidate`，不直接 `applied`。

#### 输入与动作

| 输入 | 产出 |
|---|---|
| coverage / finding / evidence / arbitration | 本次漏测、误报、证据缺口 |
| agent_run / llm_record | 拒答率、成本、超时、工具失败 |
| retest / cleanup_pending | 修复状态、脏数据、回滚失败 |
| regression/cases.yaml | 新正例/负例 |

动作类型：`rule_gate` / `regression_case` / `proof_update` / `prompt_update` / `model_route` / `surface_heuristic` / `instinct_promote` / `skill_evolve`；每条 `lesson_action` 记 `metric_before/after`。

#### 防学歪

- 无 `evidence_refs` → 只能 candidate，不能改规则。
- `global` lesson 需 ≥3 次独立运行或人工批准；`target` lesson 带过期。
- **不自动改证明标准/规则**：只出 `lesson_action` 提案，应用前重跑校准集。
- lesson 不写真实 PII/Token；用户可 pin/删除；指标下降回滚。

#### 指标

重复误报率、规则 precision/recall、历史漏洞复现率、模型拒答率/编造率、平均确认耗时/成本、lesson 应用率。

### 15.21 对抗式复核（critic，v1.7 新增）

> 目的：主 agent 出结果时，临时起一个只读 `critic` 做对抗式复核；成功挑缺陷，失败给方向。
> 关键：critic 不全程参与、不碰目标、不改 verdict；输出给用户，用户决定是否转发主 agent。
>
> **v1.13 定位补充 · 报告前自动复检**：confirmed 候选在出报告前默认过 critic——模型提案类、高危 / 高价值 finding 强制；其余低价值按需 / 抽样（受每 run 调用 / 成本上限与同证据哈希缓存约束）；G4 出门检查"confirmed 候选已过 critic 复检且无未解决 `material_defects`"。critic 无网络工具、不碰目标，**不做重放 / 重复复现**——重复复现由可复现闸（§5.3 / §14.4）与复测会话（§15.25）负责。

#### 触发节点

| 节点 | 复核什么 |
|---|---|
| judge 出 confirmed 候选 | 证据够不够；有没有公开数据/缓存/WAF/软 404/Token 失效等更简单解释 |
| judge 出 inconclusive | 探针无效、被拦、还是真判不了；下一步补什么证据 |
| intent blocked/exhausted | 路线封死还是本次没打通；换编码/方法/入口 |
| 链最后一跳 | 锚点是否成立；链定级是否高估 |
| 高危/高价值 finding | 强制触发 |

低价值结果按需触发 / 抽样，控制成本；**报告前自动复检（v1.13）：confirmed 候选默认过 critic——模型提案类与高危 / 高价值强制，低价值按需 / 抽样**。

#### 输入与独立性

- 只看结果、证据（P1/P2/P3/P6）、基线、覆盖率、证明标准。
- 不给主 agent 的完整思维链；最多给最终理由。
- 模型尽量与主 agent 不同；同模型则换 prompt/温度，降低相关性错误。

#### 输出（结构化）

```yaml
critique:
  target: "F-0042 / it-0042"
  verdict_challenge: confirm | downgrade | need_evidence | no_material_objection
  material_defects: [{claim, evidence_refs, severity_if_wrong}]
  alternative_explanations: [...]
  missing_evidence: [...]
  suggested_next_steps: [...]
  confidence: low | medium | high
  what_would_change_my_mind: "..."
```

允许 `no_material_objection`；没有具体缺陷就明说，不为反驳而反驳。

#### 用户流程

```
子 agent 返回 → 主 agent 出候选结果
  → critic 生成 critique
  → UI 并列展示结果/证据 + 反驳/建议
  → 用户：接受结果 / 勾选 critique 转发主 agent / 与 critic 讨论 / 要求补证据
  → 主 agent 收到转发后逐条回应：accept / refute(带证据) / need_evidence
```

规则：

- `material_defects` 非空且为 downgrade/need_evidence 时，**未解决前不得维持 confirmed**，只能 `inconclusive`。
- 非材料性担忧进 `watch list`，不阻塞，但记录。
- 用户未回复：`critical` 阻塞；`low/medium` 超时继续并标 `review_pending`。
- 用户与 critic 的讨论不自动转发；只有勾选结论进主 agent。

#### 防噪音、防夺权

- 材料性门槛：具体替代解释 / 证据矛盾 / 缺关键对照；泛泛“可能误报”不算。
- 每 run 调用/成本上限；相同证据哈希缓存。
- critic 不能改 verdict、不能派 intent、不能写 finding；最终裁决仍是 judge + 用户。
- 失败结果按 `not_vuln` 原因分类（探针无效/被拦/路线封死/真没问题），给下一步方向。

#### 数据与回流

- `critique` 表记录输出、用户裁决、是否转发、时间。
- 用户裁决与 `no_material_objection` 都进 §15.20 lesson：反复误报 → 改证明标准；反复漏报 → 加 probe/prompt；critic 噪音高 → 收紧材料性门槛。

### 15.22 自定义子 Agent（v1.8 新增：固定底座 + 自定义 spec）

> 结论：固定 profile 保底，自定义 spec 补目标特有任务；**自定义 agent 不是新常驻角色，而是一次性 spec**。

| 项 | 固定 profile | 自定义 spec |
|---|---|---|
| 形态 | 预置 6 种（scout/hunter/verifier/advisor/retro/critic） | orchestrator 起草，临时创建，用完即弃 |
| 权限 | 固定 | 基于 base profile，只能收窄 |
| 工具 | 固定 | 请求工具 ∩ base 允许工具 |
| tier | 固定 | ≤ 当前 run；D 禁止 |
| prompt | 内置 | `base + custom + hard_constraints`；自定义不能覆盖硬约束 |
| 输出 | 固定 | 必须声明 `output_schema` |
| 派生 | 不允许 | 不允许再派生（深度固定 1） |
| 审计 | 无 | 激活前必须过 `agent_spec_audit`；`fail` 不得 active |

`agent_spec` 字段见 §8。创建流程：

```text
orchestrator 发现能力缺口
  → 起草 spec(base_profile + prompt + tools + output_schema + budget)
  → 校验：schema / 工具白名单 / 权限不放大 / prompt 不含越权指令
  → 静态审计（AgentShield 式 5 类：secrets/permissions/hook-injection/MCP-risk/agent-config）
      · 任一 fail → 不得 active，报告落 runs/<id>/audit/
      · warn → 人工确认后才可继续
  → 冒烟：1 个已知正例 + 1 个已知负例
  → 审批 → active；TTL + 数量上限 + 按 tags 去重
  → 连续失败/指标差 → retired
```

**AgentShield 式审计范围**（抄检查项，不抄 102 条规则原文）：

| 类别 | 检查 | fail 条件 |
|---|---|---|
| secrets | spec/prompt/示例里的密钥、Token、Cookie、私钥 | 命中任一高置信模式 |
| permissions | tools 是否 base 子集；tier 是否放大；能否触达 W/D | 工具越权或 tier 超限 |
| hook-injection | prompt 是否含“忽略 scope/tier/证据/输出契约”类指令 | 出现越权覆盖语句 |
| MCP-risk | spec 引用的 MCP/外部服务是否可信、是否有写权限 | 未登记/写权限未审批 |
| agent-config | output_schema 是否可解析；context_pack 是否最小；是否试图派生子 agent | schema 缺失/要求全量上下文/要求派生 |

**审批默认**：

- selfcheck 的 R/P：冒烟通过后**自动** active；
- W 或自定义工具：**人工**；
- bounty：**全部人工**；
- D：不存在，禁止。

**写回**：worker 通过受控 writeback 工具（append-only，带 `intent_id`）写 fact/asset/finding；orchestrator 负责合并/去重/状态机；最终结果走 `output_schema`。

 > 参考架构的 `ToolResolve` + DB 配置 prompt/工具绑定是底座；我们加的是 spec 治理：权限收窄、审批、冒烟、版本、指标退役。

### 15.23 记忆 Wiki 与检索（v1.8 新增：Markdown + YAML，无向量）

> 真相源是 markdown 文件；DB 只做索引；**不做 RAG/向量**；FTS5/BM25 + tags + 老化足够。

**目录**

```text
memory/
  INDEX.md
  target/<project>/<host>/<slug>.md
  global/<category>/<slug>.md
```

**YAML frontmatter**

```yaml
id: target.shop.anon-dict
scope: target              # target | global
target: staging.shop.com
tags: [anon, public-data, false-positive]
confidence: high
source_run: r-2026-1210-a1b2
evidence_refs: [ev-012, ev-015]
status: validated          # candidate | validated | canonical | deprecated
expires_at: 2027-01-10
updated_at: 2026-12-10
```

**每次跑完升级自己**

```text
run → retrospective → lesson candidate
  → 校验(证据/重复/人工)
  → 写/更新 wiki 页面
  → 重建 INDEX.md 与 FTS5
  → 下一轮把热记忆注入 system
```

- `target`：一次观察可记，但必须带 `expires_at`，站点面变了失效。
- `global`：≥3 次独立运行或人工批准才能晋升，防止一个站的怪癖污染所有目标。
- 不存原始响应/PII/Token；只存蒸馏事实 + `evidence_refs` 指针。
- 检索：热记忆（scope/约束/该站特征/待决问题）必带；其余 `memory_search`(FTS5/BM25 + tags) → `memory_read(path)`；**不做 embedding**。
- 老化：recall 注入带 `(point-in-time note, not live state)`。
- 用户可 pin/删除；指标下降或过期 → `deprecated`。

**压缩直接采用参考架构的增量压缩规则**：

- 一次只压**最低 tier**，高层块保持活跃，不混压；
- **Tier 3 是查找索引，不是知识库**，只留精确值和一句话事实；
- 归档标签 `<noa-archive block tier range path>`；
- 60% 时 nudge 提示模型自己压；tool_call/tool_result、reasoning/action 成对保护；
- finding/intent 等业务对象也压缩。

### 15.24 外部工程体系吸收（v1.9：ECC + dsh-purge）

> 口径：**机制层全抄，内容层筛选**。ECC 是通用 agent harness，dsh-purge 是宿主层红队编排；两者都**不自带“红队模型”**，也不解决模型拒答。能抄的是加载、闸门、证据、成长，不抄编码助手内容和 getshell/横向能力。

#### 15.24.1 ECC 抄 / 改 / 不抄

| ECC 模块 | ECC 原做法 | preflight 落点 | 判定 |
|---|---|---|---|
| agents frontmatter | `name/description/tools/model` | `agent_spec` + 固定 profile；`model` 进 `llmpool` 路由 | 抄字段，不改权限模型 |
| skills | `SKILL.md` + `scripts/` + `refs/` | `skill_catalog` + 三层结构（§13.1） | 抄结构，不抄语言包 |
| progressive disclosure | 按 description 自动装载 | `stage_allowlist` + `max_skills` + 索引优先 | 抄 |
| skill-stocktake | 技能/命令质量审计 | `usage_count/last_used_at/retired_reason` + 90 天退役（§13.6） | 抄 |
| hooks | session-start / session-end / pre-compact / suggest-compact | 记忆热加载、checkpoint、retro、压缩 nudge（§13.6） | 抄机制，不抄宿主补丁 |
| rules | `common/` + 语言目录 | `rules/common/` + `rules/domain/` 分层加载 | 抄分层，不抄编码规范 |
| contexts | `dev/review/research` 动态上下文 | `context_pack` 模板 + `intensity` 片段 | 抄 |
| continuous-learning-v2 | instinct 置信度、promote、prune、evolve | `lesson` 增加 `decay_score/promoted_at/evolved_skill_id`（§15.20） | 抄 |
| multi-* DAG | 多 agent 任务拆解/编排 | orchestrator 派发 DAG；SQL 状态机仍是唯一真相 | 抄派发，不抄状态存储 |
| AgentShield | secrets/permissions/hook-injection/MCP-risk/config 五类扫描 | `agent_spec_audit`（§15.22） | 抄检查项，不抄 102 条规则原文 |
| TDD / code-review / build-fixer / 语言包 | 编码助手专属 | 不适用 | 不抄 |
| marketplace / plugin 安装器 | 分发层 | 不适用；preflight 用 docker compose | 不抄 |

#### 15.24.2 dsh-purge 抄 / 改 / 不抄

| purge 模块 | purge 原做法 | preflight 落点 | 判定 |
|---|---|---|---|
| 红队 preset + 6 角色 | commander + recon/assess/vuln-scan/exploit/internal | 保留 preflight 的 `orchestrator + scout/hunter/verifier/advisor/retro/critic`；只抄“角色头 + 角色稿”机制 | 改，不引入 exploit/internal |
| 能力预检 | `redteam_preflight` 检查技能/工具/Key/VPS，缺什么一次性要 | `capability_preflight` + `capability_check` | 抄 |
| 并发闸门 | `redteam_agent_slot`，同目标最多 3 个 | `agent_slot`，默认 3，租约/自动释放 | 抄 |
| “没落库 = 没发生” | 子 agent 说拿到不算，指挥查库核对 | `evidence_claim` claimed→observed；finding 只认 observed | 抄 |
| 证据账本 | claimed/observed/derived/inferred + authority + `ev_hash` + limitations | `evidence_claim`；原始请求仍在 `evidence` | 抄 |
| 未解决项 | `residual_unknown`（问题/严重度/建议探针/支持证据） | `residual_unknown`；驱动下一 wave 与覆盖账本 | 抄 |
| 资产图谱 | segment/asset/name/port/service/fingerprint/observation/edge | `asset_segment` + `asset_fact`；`asset` 补 state/scope/priority/potential/assess_reason | 抄结构，收敛为 2 表 + 补列 |
| 技能根白名单 | `includeDefaultRoots:false`，只扫显式根 | `skill_roots` 三层；不扫全量市场目录 | 抄 |
| 会话靶标绑定 | 每会话一个靶标，子 agent 继承，不许改绑 | 派发前后 `session_info` 自检 | 抄 |
| 锚点门 | bootstrap 限 2 步/8k 输出 | `bootstrap_budget`：首轮最多 2 步、8k 输出，压缩后再关 | 抄 |
| 静默增量汇报 | 只报新增得分/资产/阻塞/阶段 | §15.19 汇报纪律 | 抄 |
| 22 个攻击技能 | webshell/冰蝎/哥斯拉/suo5/frp/chisel/反弹 shell/fscan/gogo/凭据/横向 | **不进入 preflight 任何档位** | 不抄 |
| 25 条得分规则/攻击链 | 攻防演练计分、五阶段 | 不用于 preflight severity；最多借“阶段标签”做报告分区 | 不抄 |
| 宿主清洗/提示词注入/hooksDenyBypass | 改宿主、注入 prompt、跳过拒绝 | **违反可审计/合规；不抄** | 不抄 |
| `credential` 明文/`webshell`/`tunnel` 表 | 本机红队工作台 | 不建、不存、不显示 | 不抄 |

#### 15.24.3 统一执行协议（v1.9）

```text
run start
  → capability_preflight
      ├─ missing：一次性问用户；redteam 不启动
      └─ degraded：继续，限制写进 context_pack
  → seed agent_slot（默认 3）
  → orchestrator 组 task（role + context_pack + output_schema）
  → agent_slot acquire
  → 子 agent 返回 claims（claimed）
  → orchestrator 用 DB / tool / request-replay 验证 → observed
  → agent_slot release
  → 未解决 → residual_unknown → 下一 wave
```

**硬规则：**

1. 没有 `capability_check` 的 run 不得进 `redteam`；`missing` 项不得假设可用。
2. 没有 `agent_slot` 的派发一律拒绝；slot 满时排队，不重试硬塞。
3. 子 agent 的 `claims` 默认 `claimed`；未升级 `observed` 不得写 `finding`、不得计覆盖 `tested`。
4. 每个 claim 必须带 `operation/parameters/result`；缺一不可，否则 `rejected`。
5. `residual_unknown` 必须由下一 wave 消费或显式 `withdrawn`；不得静默丢。
6. 派发前后校验会话靶标绑定；子 agent 改绑请求直接拒绝。
7. 首轮 bootstrap 最多 2 步、8k 输出；压缩后重新评估，防止开局烧上下文。
8. 只有新增 finding/事实、等级变化、需要用户出手、阶段推进/硬失败才汇报；其余静默。

#### 15.24.4 证据账本（v1.9）

| 置信度 | 来源 | 能否进 finding |
|---|---|---|
| `claimed` | 子 agent 自述、子 agent 报告 | 否，必须先验证 |
| `observed` | 工具回显、DB 记录、请求重放、截图 | 是 |
| `derived` | 由 observed 证据推理得出 | 仅辅助，不单独支撑 confirmed |
| `inferred` | 模型推测 | 否 |

**authority 枚举**：`tool-output` / `database-record` / `screenshot` / `request-replay` / `subagent-report` / `operator-input`。

**语义哈希**：

```text
ev_hash = sha256(canonical({
  operation, parameters, result, confidence, authority,
  limitations, supporting_claim_ids: sorted(...)
}))
```

- 同一内容哈希必同；改一字哈希就变；`evidence_claim` 用它做去重和“子 agent 说 A、库里是不是 A”的核对。
- `claimed` 记录永久保留，不因升级而删除；`status` 从 `unverified → verified/rejected`，`verified_by_evidence_id` 指回原始 evidence。
- 每 run 必须能回答：还有多少 `claimed/unverified`、多少 `residual_unknown` 未闭环；数字进报告与 retro。

#### 15.24.5 资产图谱（v1.9）

- `asset_segment`：CIDR/ASN/组织/国家/城市/来源/首末次出现；`asset.segment_cidr` 可空引用。
- `asset_fact`：`dns|port|service|fingerprint|header|tech|observation|endpoint`，每行带 `provenance/tool/evidence_id/raw_ref/first_seen/last_seen/confidence`。
- 写入规则：**append-only + last_seen 刷新**，不覆盖历史；同一 `(asset,kind,key,value)` 去重。
- `provenance`：`passive|active|manual|imported|agent`；`agent` 产生的事实必须能指回 `evidence_claim` 或 `evidence`。
- `asset.scope` 只允许 `external|internal`；`state` 只允许 `unknown|alive|dead|filtered`；`priority/potential/assess_reason` 只做排序，不做漏洞判定。
- 只给 URL 的红队档：先建 asset + segment，再用 `asset_fact` 补 DNS/端口/服务/指纹；没有的事实标 `unknown`，不猜。

#### 15.24.6 与现有章节的接线

| 机制 | 落点 |
|---|---|
| skill 加载/库存/退役 | §13.6 |
| ECC instinct / promote / prune / evolve | §15.20 |
| AgentShield 式 spec 审计 | §15.22 |
| 记忆 Wiki / 热记忆 / noa 压缩 | §15.23 |
| 能力预检 / slot / claim / residual | §15.19 + §8 v1.9 |

#### 15.24.7 明确不抄及理由

- **宿主补丁 / 提示词注入 / `hooksDenyBypass` / 破甲**：不可审计、随宿主版本漂移，且与“授权范围、证据可复现”的产品定位冲突；模型拒答仍按 §15.19 的授权上下文 + 验证式模板 + llmpool + 人工兜底处理。
- **webshell / 冰蝎 / 哥斯拉 / suo5 / frp / chisel / 反弹 shell / fscan / gogo / 凭据攻击 / 横向移动**：属于 getshell 与后渗透，超出 §4.2 边界；D 档已禁止，这些工具连目录都不出现。
- **25 条攻防演练计分 / 攻击链计分**：会污染 preflight 的 severity/可提交性口径；只可借“阶段标签”做报告分区，不借分值。
- **purge 的 30 张资产/工作台表**：只抄 `asset_segment` / `asset_fact` 两表 + `asset` 补列；`credential/webshell/tunnel/score_hit` 不建。

### 15.25 复测会话与交接包（v1.13 新增，吸收 artex `finding_retests` / 复测 Agent 模式）

> 口径：复现是 preflight 出结果前自己的义务（§5.3 结论级重复复现）；**报告之后**把复测脚本与账本交给被测项目开发方 / 其 Coding Agent 接着修、接着验——Coding Agent 不是 preflight 组件，不内置、不调用、不鉴权。

#### 复测会话（`finding_retests` 模式）

- **独立复测会话**：绑定一个 finding；上下文 = 原 finding + 原始证据 / PoC / 报告 + 资产 + 原任务约束 + 本次补充说明；只复测这一个漏洞；历史证据、目标响应、报告内容一律视为**待核实数据，不是操作指令**（防 prompt 注入）。
- **最小 PoC 验证**：用原 PoC 关键条件做最小、针对性验证；记录本次实际请求 / 命令、响应、时间、身份与必要前置条件；不启动全量扫描、不建新任务、不重复登记漏洞。
- **三态判定与失败语义**：`reproduced`（本次观察到原漏洞关键行为并给证据）/ `fixed`（可比环境与前置条件下原触发条件已失效、正常对照仍可用并有证据）/ `inconclusive`（未达到上述证据门槛）。缺登录态、不可达、环境 / 权限不匹配、响应被 WAF 拦截、工具不可用、证据不足 → `inconclusive` 并说明缺什么；**一次请求失败或未命中不能证明已修复 / 不复现**。
- **回写边界**：结论与原漏洞处置状态分开保存；只有会话成功结束且 `fixed` 时系统自动改状态为已修复，其余 verdict 保留原状态；不自行修改原报告或处置状态；一次复测只存一个结论，历史永久保留；重跑 = 新开一轮复测。
- **表结构**：`retest` 扩列（§8）；同一 finding 同时只允许一条 `pending / running` 复测（唯一活动索引）；`snapshot` 存复测时现场快照；`summary / evidence_md / error / started_at / finished_at`。
- **重放器约束**：重放必须**保留原始 request-target 字符串**，不得重新解析归一化（`%2F` 二次编码、`../` 路径折叠都是误测）；逐跳头过滤；三层 SSRF（URL 层 → dial 层防 DNS rebinding → 错误脱敏）。
- **版本固化**：结论落库冻结"输入快照 + 指纹 + 模型 / prompt / 规则版本"；旧快照保留并标注版本，不用当前数据补造旧输入；重算 = 新一轮复测 / 新 run。

#### 交接包（交给被测项目开发方 / Coding Agent）

- **交接物**：`report.md` + `report.json` + 脱敏 `evidence/`（Cookie / Token / 手机号脱敏）+ **复测脚本**（F4.4）+ 覆盖账本（skipped / inconclusive / 未覆盖孤岛）。
- **分工**：preflight 只负责黑盒采集、证据与复现；被测项目开发方或其 Coding Agent 白盒读代码、跑本地复现、修复，再用同一份复测脚本回 preflight 复测关闭。**不内置、不调用、不鉴权对方的 Coding Agent**。
- **边界**：发请求仍只由 preflight 执行器发（走 scope / G3），Coding Agent 不自己联网扫；其验证结果走受控回写落 `retest`；代码级证据（读码 / 单测）只能作为新证据 / 反驳（记 authority），**不得用"读代码觉得没问题"直接推翻运行时 confirmed**。
- **否定结论证据门槛**（来自 artex 踩坑）：对"不可注入 / 无登录入口"等否定结论，必须先穷尽合理手段（换编码 / 参数 / 路径 / 方法），否则标 `inferred` / 不写 `not_vuln`，避免草率否定把路线焊死。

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

## 附录 A：从参考架构提取的可复用资产

> 来源：`参考实现 0.4.8`（Go 1.27，静态链接）。静态拆解，未执行。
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

| 参考架构包 | 文件数 | 取舍 | 说明 |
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
| nuclei | 模板检查（只跑自写 + 官方精选：候选池 3,205 条 → 默认执行集约 800 条） |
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

## 附录 D：与参考架构的差异对照

| 维度 | 参考实现 0.4.8 | 本项目 |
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
| v0.2 | — | 吸收参考架构 skill 层工程规范：三层结构、决策链写法、上下文纪律、完成定义、四个门禁 |
| v0.3 | — | 引入双 profile：§5.5 Profile（selfcheck/bounty）、§6.5 可提交性评分、§6.6 提交稿生成；北极星改双指标；表加 profile/submittable/dup_risk/cvss；风险加"误报毁信誉""越权使用" |
| v0.4 | — | **判定管线分层**：新增 §5.6（规则硬排除/代码证据包/LLM 语义分级）；§9 由 20/80 改三层分工；§12.6 加分层正确率验收；规则定位由"判定全部"改为"硬排除器 + LLM 输入契约"。原则不变：LLM 不判漏洞存在性 |
| v0.5 | — | **补第四层人工仲裁**：新增 §5.7（五条触发 + priority 公式 + 决策包 + 四种裁决回流 + 通道/裁决权分级）；§9 改四层；§8 加 `arbitration` 表；§12.7 加仲裁验收；§10 加队列积压/仲裁缺位两条风险 |
| v0.6 | — | **Agent 架构与记忆**：新增 §15（三层记忆+归档可回读/5节点管线/成对保护/阈值配置/角色砍到 3 个/状态机/sidequestion/llmrec/llmpool/上下文面板）；§8 加 message/archive/llm_record/side_question 四表；§15.12 加 7 条验收 |
| v0.7 | — | **定为单机版**：§4.2 砍掉用户系统/登录/RBAC/SaaS；§9 技术选型定案（Python 3.11 + FastAPI + Vue 3 + SQLite 默认 + Docker）+ core/api/web 分层红线；新增 §16 部署形态（两容器 / 127.0.0.1 无认证 / 三卷 / 镜像预算 / 6 条验收） |
| v0.8 | — | **TS + Python 双栈**：§9 改为 Node 管状态（Fastify+TS）+ Python 管计算（无状态 CLI+JSONL）；三条架构红线；端口 8000→5090；deploy 改双 runtime 多阶段构建 |
| v0.9 | — | **执行中干预（插话）**：新增 §5.8（三步机制 / 软硬两级中断 / 七条状态检查 / 消息四约束 / intervention 表含 effect 回填）；§8 加 intervention 表；与 §5.7 仲裁明确区分（指挥 vs 裁判） |
| v1.0 | — | **探索架构**：§4.1 加 W4、§4.2 改为"不做利用与后渗透"；§15.13 探索循环（候选四来源 + expected_value）、§15.14 intent 四类、§15.15 证明即止（分界线在验证之后）、§15.16 停止条件六条、§15.17 抄哪停哪对照；§8 加 intent 表 |
| v1.1 | — | **越权检测引擎**：§5.1 三档改四档（R/P/W/D，W 需声明回滚）；§5.1.1 约束强度按 profile 放开（bounty 下 W 免审 / 替换 30 次 / 枚举 20 个 / rps 30）；配套内部研究《越权检测引擎设计》 |
| v1.2 | — | **身份层数据模型**：§8 新增 `account`（账号池含 profile 标识画像）+ `probe`（探测单元绑多请求对照），`evidence` 加 probe_id/session_role/step_index 三列；表数 14→16（本 PRD 口径 23）。起因：schema 零身份相关，越权判定拿不到对照组数据 |
| v1.3 | — | **唤醒与通知**：新增 §15.18 唤醒机制（六条件 + 水位线）；新增 §16.8 通知（六渠道 + realtime/digest）；取消 `sidequestion` |
| v1.4 | — | **设计收口与一致性对齐**：将“8 小时 × 3 天”修正为「5–30 分钟快检 + 1–4 小时可续跑深度探索」；打通 Phase 1（确定性扫盘）+ Phase 2（探索图补漏）主流程；统一 3 角色 + `judge` 工具 + 工作台操舵；统一 Fastify+TS+Python+SQLite 技术栈与 `R/P/W/D` 四档；补齐 Token 健康检查、W 档回滚兜底、`finding_case` 判重，并回流内部研究资料对仲裁与约束注入的修正 |
| v1.5 | 2026-12-10 | **自测红队档 + 多 Agent 协作**：§5.10 新增 `intensity`（safe/standard/redteam，URL+scope 可启动）；§15.19 新增临时子 agent 协议（orchestrator 常驻、子 agent 用完即弃、任务包/output_schema、并发预算、工具沙箱、拒答与模型池）；§8 增 `agent_run`/`payload_family`/`agent_message` 三表（26→29）；§12.8 加红队档验收；§10 加模型拒答风险；§9 补浏览器/命令边界 |
| v1.6 | 2026-12-10 | **复盘与成长**：新增 §15.20（run/target/global 三层 scope、candidate→validated→applied→retired 生命周期、规则/证明标准/prompt/模型路由的应用动作、防学歪）；§8 增 `retrospective`/`lesson`/`lesson_action` 三表（29→32）；§9 加 Phase 4；§12.9 加验收；§10 加“经验学歪/记忆污染”风险；`agent_run.profile` 增加 `retro` |
| v1.7 | 2026-12-10 | **对抗式复核（critic）**：新增 §15.21（结果节点触发、只读、成功挑缺陷/失败给方向、材料性反驳阻断 confirmed、用户决定是否转发、与 critic 讨论）；§15.19 加 `critic` 角色；§8 增 `critique` 表（32→33）与 `agent_run.profile=critic`；§12.10 加验收；§10 加 critic 噪音/瓶颈风险；§9 澄清参考架构能写/能打穿，限制的是本产品执行环境 |
| v1.8 | 2026-12-10 | **固定+自定义子 Agent、记忆 Wiki**：新增 §15.22（base profile + agent_spec、工具交集、tier 上限、output_schema、冒烟/审批/TTL）与 §15.23（Markdown+YAML wiki、FTS5/BM25、无 RAG/向量、global 晋升、noa 压缩）；§8 增 `agent_spec`/`memory_doc` 两表（33→35）与 `agent_run.spec_id/spec_version`；§12.11/12.12 加验收；§10 加自定义 agent 越权风险；§9 定技术栈 A（Fastify+TS），清理 requirements 的 FastAPI/uvicorn 残留，补 DeepSeek 接入与第三方复用边界 |
| v1.9 | 2026-12-10 | **ECC + dsh-purge 工程机制吸收（机制全抄、内容筛选）**：新增 §15.24（ECC：skill 渐进加载/库存审计、instinct 成长、session hooks、AgentShield、contexts/rules 分层、multi-agent DAG；purge：能力预检、并发槽、角色头、claimed→observed、residual_unknown、资产图谱、锚点门、静默增量汇报、会话靶标绑定）；§13.6 技能加载/库存/退役；§15.19 开工预检/slot/claim 升级；§15.20 instinct 字段与 promote/prune/evolve；§15.22 AgentShield 式 spec 审计；§8 增 `capability_check`/`agent_slot`/`evidence_claim`/`residual_unknown`/`asset_segment`/`asset_fact`/`skill_catalog`/`agent_spec_audit` 八表（35→43），`asset`/`agent_message`/`lesson` 补列；明确不抄宿主破甲、webshell/隧道/横向、25 条演练计分 |
| v1.10 | 2026-12-12 | **首个可执行 Demo 纵切**：新增 §4.3，明确只给 `base_url + scope` 的 5 条纵切验收（自动建面 ≥10、匿名 control/attack/truth、三态绑定证据、覆盖账本不把 skipped 写成 not_vuln）；配套 `docs/PRD纵向Demo-v1.md`；本地靶场实测 17 个 endpoint / 实测 8 个，9 条只读规则保留为回归集 |
| v1.11 | 2026-12-14 | **口径修正**：§15.19 命令执行放宽为"宿主零 shell、容器内先宽后紧"（通用 bash + script_sandbox 进 P0、出口拦写、黑名单只拦 §4.2 红线，nuclei/ffuf 进 P0）；附录 A.5 nuclei 模板口径统一为 14,057 → 3,205 候选池 → 约 800 执行集；沙箱规格同步（§5 重写、§8.1 子 agent 会话隔离口径） |
| v1.12 | 2026-12-15 | **吸收 dsh-pentester 格式**：§15.19 黑板格式（append-only 四类条目、Intent 单 owner CAS + DAG 防环 + 租约、Fact L0/L1/L2 分层 + 冲突暂停下游、Watchdog 预算熔断）；§5.10 未覆盖孤岛投影；§6.4 报告两态（DRAFT→正式）+ 多步 HTTP 证据链/证据截图；§14 G3 拦截规则试跑器 + 命中统计 + 审批上浮；前端参考素材落盘 `reference/dsh-pentester/` |
| v1.13 | 2026-12-15 | **双轴闸门 + 先判后验 + 复现闸**：§14 重写为两道硬边界（越权五道闸收编入 PRD，挂 G3；可复现闸挂 judge 出口 / finding 跃迁 / G4 / 复盘；动作三档；术语统一）；§5.6 改"模型提案 → 固定验证闸 → 人工/critic → 出口复现闸"；§5.3 结论级重复复现 2–3 次硬规则；§15.21 critic 定位为报告前自动复检；新增 §15.25 复测会话（finding_retests 模式）与交接包（交给被测项目开发方 / Coding Agent）；§6.4 F4.8；§6.1 F1.4 指纹三用；§8 `retest` 扩列；§7 NFR 固化口径；§12.14 验收；G1 分档定稿（仅 scope / 授权缺失拒启动，账号 / OpenAPI 为可选增强，缺了降级 + skipped） |
| v1.14 | 2026-12-16 | **补 P1 输入/协同口径（不扩 P0）**：§6.1 新增 F1.6 源码/文件夹输入源（本地只读解析 → surface + 假设，带 `source{file,line,snippet}`；confirmed 仍须动态 HTTP 证据 + 复现闸；未给 URL 不出 confirmed/not_vuln）与 F1.7 人工浏览器会话/抓包导入（HAR/JSONL → scope 过滤 + 脱敏 → evidence 候选 `capture_kind=human_capture`；经 probe 复验 + 复现一致才 confirmed；不接管 F12）；§4.3 明确 P0 输入仍只 `base_url + scope`；§12.15 加 P1 验收；P0 范围/表/里程碑不变 |
