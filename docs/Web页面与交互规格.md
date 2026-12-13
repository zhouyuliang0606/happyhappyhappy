# Web 页面与交互规格 v0.1

> 版本：v0.1-draft ｜ 日期：2026-12-10 ｜ 状态：设计稿
>
> 技术栈：Vue 3 + TS（现有设计）；数据来自 Fastify API + SSE。
> 关联：`docs/API-DTO与任务状态机.md`、`docs/判定引擎规格.md`、`docs/P0探针规格.md`。
>
> **2026-12-12 原型变更**：当前实现已改为对话式 Agent 工作台（左侧会话 / 中间对话与执行轨迹 / 右侧运行上下文 + 工作流图）。
> 本文件的“配置 / 任务 / 报告 / 仲裁 / 成长”五页设计保留为旧版 P0 参考，**不再作为前端主入口**。
> 新的对话式主入口与执行图口径见 [`docs/PRD纵向Demo-v1.md`](PRD纵向Demo-v1.md)：对话是唯一主入口，右侧是事件驱动的 Agent 执行图，不是固定 pipeline。

## 0. 原则

- **五个页面**：配置 / 任务 / 报告 / 仲裁（critic）/ 成长与记忆。
- **用户可见文案自然语言**：不出现英文工具名、参数 JSON、内部 ID、payload 原文；需要时用“查看原始请求/响应”展开。
- **状态必须可见**：加载、空、错误、被拦、不确定、跳过原因，不能只显示“完成”。
- **实时但不阻塞**：SSE 推送；断线重连；暂停/恢复/停止永远可点。
- **默认脱敏**：Token/Cookie/手机号不显示；证据原文按需查看。
- **本地单用户**：无登录；不做多租户/权限 UI。

## 1. 信息架构

```text
左侧导航
  配置
  任务
  报告
  仲裁
  成长 / 记忆

顶部
  项目切换 · 运行状态 · 健康检查 · 设置（LLM/通知）
```

路由：

| 路由 | 页面 |
|---|---|
| `/setup` | 配置向导 |
| `/runs` | 任务列表 |
| `/runs/:id` | 任务详情 / 实时事件 |
| `/runs/:id/report` | 报告 |
| `/runs/:id/arbitration` | 仲裁 / critic |
| `/growth` | 复盘与成长 |
| `/memory` | 记忆 Wiki |

## 2. 配置页

### 2.1 向导步骤

| 步 | 内容 | 校验 |
|---|---|---|
| 1 | 项目 / 环境（dev/staging/prod） | 必填 |
| 2 | 目标 URL + scope（allow_hosts/deny_paths/methods） | 至少 1 host；deny 优先 |
| 3 | 授权（selfcheck 自有 / bounty 授权编号+有效期） | bounty 无编号拒绝 |
| 4 | profile + intensity（safe/standard/redteam） | prod + redteam 提示风险 |
| 5 | 账号池（anonymous/user_a/user_b/admin） | token 健康检查；缺 B 账号提示 IDOR 会跳过 |
| 6 | 资源池（mine/others）与 OpenAPI/流量导入（可选） | 资源 ID 不得为空 |
| 7 | 规则选择（默认全部可执行规则） | 至少 1 条 |
| 8 | 确认并启动 | 汇总“将测什么/不测什么” |

### 2.2 交互

- 每步可返回修改；配置自动保存草稿。
- “开始”前展示 **预检结果**：缺 OpenAPI、缺账号、scope 冲突、redteam 生产风险。
- 按钮：`保存草稿` / `校验` / `开始自测` / `开始红队`（按 profile）。
- 错误：字段级提示 + 顶部汇总；不弹大段 JSON。

## 3. 任务页

### 3.1 列表

列：run key、目标、profile/intensity、状态、confirmed/inconclusive、开始时间、耗时、操作（查看/暂停/恢复/停止/报告）。

### 3.2 详情

```text
Header: run key · 目标 · 状态 · 进度 · 暂停/恢复/停止
Tabs: 概览 / 探针 / 事件 / 覆盖 / 证据
```

- **概览**：阶段进度（surface → probes → judge → report → retro）、计数、覆盖率、当前 probe。
- **探针**：按标准分组；行显示 `standard/endpoint/param/verdict/耗时`；点开看 P1/P2/P3/P6 步骤和证据。
- **事件**：SSE 卡片，自然语言；`run.started`/`probe.verdict`/`finding.created`；断线横幅 + 重连。
- **覆盖**：每个接口 `tested/skipped/reason`；身份相关标 `missing_identity`。
- **证据**：列表 + “查看原始请求/响应”（脱敏）。

### 3.3 操作

- 暂停：当前 step 完成后停；显示 `paused_by`。
- 恢复：从断点继续；已完成 step 不重跑。
- 停止：aborted，保留证据；确认弹窗。
- 重新运行：复制配置开新 run（不覆盖旧 run）。

## 4. 报告页

- 顶部：目标、运行时间、总体结果（confirmed/inconclusive/not_vuln）、导出（md/html/json）。
- 结论区：按严重度排序；每条含“为什么有问题 / 怎么修 / 依据证据 / 复现步骤”。
- 每条可展开：证明标准、策略、P1–P6 证据、复测按钮。
- **不确定项**：单独区，写清“被拦/证据不足/缺身份”，不混进 confirmed。
- **覆盖账本**：应测/已测/跳过/原因；支持按模块筛选。
- 空态：还没跑完显示进度；失败显示原因与下一步。
- 报告里不出现 Token/Cookie/真实手机号；导出前脱敏检查。

## 5. 仲裁 / critic 页

```text
左：待裁决列表（priority 排序）
中：决策包（rule_says / llm_says / critic / 证据）
右：critic 对话（只读）+ 勾选转发 + 裁决按钮
```

- 决策包：问题、双方理由、证据、相似历史案例、判错的代价。
- critic：只读；可讨论；可勾选“材料性缺陷/缺证据/替代解释”转发主 agent。
- 裁决：`confirm_rule` / `confirm_llm` / `both_wrong` / `need_evidence`；写回 `arbitration`/`critique`。
- 材料性反驳未解决：显示“不能维持 confirmed”，只能 inconclusive。
- 批量：键盘 `j/k` 上下、`a` 接受、`r` 拒绝、`f` 转发；必须支持批量，否则人不会看。

## 6. 成长 / 记忆页

### 6.1 成长

- 复盘：本次覆盖、三态、证据完整度、成本、拒答率。
- lesson 列表：`candidate/validated/applied/retired`；scope `run/target/global`。
- 每条 lesson：证据引用、出现次数、置信度、过期时间、应用动作（规则/回归/证明标准/prompt/模型路由）。
- 操作：验证、应用、pin、删除；global 晋升需 ≥3 次或人工批准。

### 6.2 记忆 Wiki

- 搜索：关键词/标签（FTS5/BM25），不走向量。
- 阅读：Markdown + frontmatter；显示来源 run/证据/过期时间；backlinks。
- 过滤：scope（target/global）、状态、标签。
- 操作：pin/删除（仅本地）；显示“point-in-time note”。

## 7. 状态与交互规范

| 场景 | 表现 |
|---|---|
| 加载 | 骨架屏；不白屏 |
| 空 | 说明“还没有 run/还没有 finding”，给下一步按钮 |
| 错误 | 错误码 + 人能看懂的原因 + 重试 |
| 被拦/WAF | 黄色“不确定”，不显示“安全” |
| 409 状态冲突 | 提示当前状态，刷新后重试 |
| 429 限流 | 提示“目标限流，稍后继续”，显示倒计时 |
| SSE 断线 | 顶部横幅 + 自动重连；不丢事件 |
| scope 外 | 置灰/不可点；tooltip 说明 |
| 证据原文 | 二次确认 + 脱敏提示 |

## 8. API 映射

| 页面 | API |
|---|---|
| 配置 | `/api/projects/:id/config`、`/config/validate` |
| 任务列表 | `GET /api/runs` |
| 任务详情 | `GET /api/runs/:id`、`/events`(SSE)、`/probes` |
| 暂停/恢复/停止 | `POST /api/runs/:id/{pause,resume,stop}` |
| 报告 | `GET /api/runs/:id/report`、`/findings`、`/evidence/:id` |
| 仲裁 | `GET/POST /api/runs/:id/arbitration`、`/api/critiques` |
| 成长 | `GET /api/runs/:id/retrospective`、`/api/lessons` |
| 记忆 | `GET /api/memory/search`、`GET /api/memory/doc?path=` |

## 9. P0 / P1 范围

- **P0**：配置、任务列表/详情、SSE 事件、探针、证据、报告、暂停/恢复/停止。
- **P1**：仲裁/critic 页、成长/记忆页、批量裁决、成本/拒答面板。

## 10. 验收

- [ ] 新人按向导填完能启动，预检能解释“缺什么”。
- [ ] 任务页实时收到 events，断线重连不丢/不重复。
- [ ] 暂停在 step 边界生效；恢复不重跑已完成。
- [ ] 报告每条 confirmed 能点开证据；inconclusive 不混入 confirmed。
- [ ] 页面不显示 Token/Cookie/手机号原文；证据原文需二次确认。
- [ ] 无死路：空态/错误/被拦都有下一步。
