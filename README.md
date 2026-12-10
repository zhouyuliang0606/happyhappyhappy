<div align="center">

# preflight

**Sh​ip with evidence, not guesses.**

自测 + 红队 + 复盘成长 · 每条结论可复现 · 只证明不利用

![status](https://img.shields.io/badge/status-design%20v1.9-blue?style=flat-square)
![core](https://img.shields.io/badge/core-Python%20demo-success?style=flat-square)
![stack](https://img.shields.io/badge/stack-TypeScript%20%2B%20Python-3178c6?style=flat-square)
![deploy](https://img.shields.io/badge/deploy-docker%20compose%20(planned)-2496ed?style=flat-square)

</div>

---

```bash
pip install -r deploy/requirements.txt
python -m core.run --url https://example.com
```

<div align="center"><sub>当前可用的是 Python core（采集 + 规则 + 判定 + 报告）；Web / Docker 为规划中。</sub></div>

---

## 目录

- [为什么](#为什么)
- [当前状态](#当前状态)
- [快速开始](#快速开始)
- [工作方式](#工作方式)
- [复盘与成长](#复盘与成长)
- [配置](#配置)
- [命令](#命令)
- [规则](#规则)
- [安全边界](#安全边界)
- [项目结构](#项目结构)
- [文档](#文档)
- [许可](#许可)

---

## 为什么

扫描器给你 300 条告警，你要花两天筛出 3 条真的。
**preflight 做的是从 300 到 20 的那条流水线**，不是再生产 300 条。

```
原始发现 300  ──▶  去重合并 180  ──▶  规则证伪 60  ──▶  可提交 20
                跨工具/跨轮次          证据不足即剔除      按价值排序
```

三条硬约束贯穿始终：

| 约束 | 含义 |
|---|---|
| **证据先行** | 每条结论绑定原始请求、响应与哈希；复现不了的自动降级 |
| **判不了就说判不了** | 三态输出，`inconclusive` 是合法结论，不允许硬判 |
| **越权零容忍** | 目标白名单 + 授权凭证 + 档位 + 审批 + 快照，五道闸 |

---

## 当前状态

| 部分 | 状态 |
|---|---|
| 设计 | PRD **v1.9** + `schema.sql` **43 表** + `docs/证明标准-v1.md` v1.1-draft |
| Python core | **可运行**：采集 / 基线 / 规则 / 证据 / 报告 / 断点续跑 |
| 规则库 | 25 条 YAML；**9 条可执行**，16 条草案（无 `judge.strategy`，默认跳过） |
| Payload 资产 | 10 族（P0 6 / P1 4）；P0 6 族 40 条已抽取到 `curated/`，P1 4 族仅元数据 |
| API / Web / Docker | 规划中，尚未实现 |
| 自测红队 / 多 Agent / 复盘成长 / 对抗式复核 / 自定义 Agent / 记忆 Wiki | 已设计，未实现 |
| ECC/purge 工程机制（v1.9） | 已设计：能力预检、agent slot、claimed→observed、residual_unknown、资产图谱、skill 库存、AgentShield 式审计 |
| 技术栈（已定） | Node 20 + Fastify + TS + better-sqlite3 + Python 3.11 |
| 前端 | 现有设计 Vue 3；若复用 DeepSeek Web UI，按其仓库/许可证与框架调整 |
| 仓库实际 | 仅 Python `core/`；无 `packages/`；`requirements` 已移除 FastAPI/uvicorn 残留 |
| Docker 构建 | 待补 `packages/api|web`，当前仍会失败 |

> 技术栈走 **A（TS）**；下一步补 `packages/`。DeepSeek 接入用 OpenAI 兼容协议，`web_search` 仅在 Anthropic 兼容端点可用。

---

## 快速开始

### 一、验证 core（当前可用）

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r deploy/requirements.txt

# 跑默认规则
python -m core.run --url https://example.com

# 只跑指定规则
python -m core.run --url https://example.com --rules hdr.missing.hsts,exposure.git

# JSONL 事件流
python -m core.run --url https://example.com --jsonl | jq -c 'select(.type=="finding")'
```

### 二、跑 demo

```bash
python demo/preflight.py --url https://example.com
```

### 三、Docker / Web（规划中）

设计已完成，代码未实现；当前不要按下面的命令启动：

```bash
cp deploy/.env.example .env
docker compose -f deploy/docker-compose.yml up -d
# 规划端口: http://127.0.0.1:5090
```

---

## 工作方式

```
┌──────────────────────────────────────────────────────────────┐
│  web  ·  Vue 3 + TS (规划中)           四个页面               │
│  配置  /  任务  /  报告  /  仲裁队列                          │
└───────────────────────────┬──────────────────────────────────┘
                            │ REST
┌───────────────────────────▼──────────────────────────────────┐
│  api  ·  Fastify + TS (规划中)         管状态                │
│  任务队列  ·  run 状态机  ·  SQLite  ·  报告渲染  ·  DTO      │
└───────────────────────────┬──────────────────────────────────┘
                            │ spawn + JSONL
┌───────────────────────────▼──────────────────────────────────┐
│  core  ·  Python (当前可用)            管计算                │
│  采集  →  规则检查  →  四层判定  →  事件流                     │
└──────────────────────────────────────────────────────────────┘
```

**v1.6 / v1.7 / v1.8 / v1.9 新增（已设计，未实现）：**

- 自测强度：`safe / standard / redteam`；redteam 只给 URL + scope 也能启动。
- 多 Agent：固定 profile + orchestrator 起草的 `agent_spec`；临时、用完即弃，权限只收窄。
- 复盘成长：run → lesson → action → 指标回看（见下节）。
- 对抗式复核：结果节点临时 `critic`，只读；成功挑缺陷、失败给方向；用户决定是否转发主 agent。
- 记忆 Wiki：Markdown + YAML frontmatter + FTS5/BM25，**无 RAG/向量**；target/global 分层，global 需晋升。
- ECC/purge 机制：能力预检、并发槽、`claimed→observed` 证据升级、`residual_unknown`、资产图谱、skill 库存与退役、AgentShield 式 spec 审计（见 PRD §15.24）。
- 明确不抄：宿主补丁/破甲/webshell/隧道/横向/25 条演练计分。

**四层判定，逐层收敛：**

| 层 | 执行者 | 处理量 | 做什么 |
|---|---|---:|---|
| 硬排除 | 规则 YAML | ~55% | 404、与基线同字节、字段不存在 |
| 证据包 | 代码 | 全量 | 结构化提取响应、基线与字段 |
| 语义分级 | LLM | ~28% | 业务数据 vs 展示数据、机制缺陷是否成立 |
| 人工仲裁 | 人 | ~10% | 高代价 × 高不确定 |

---

## 复盘与成长

每次 run 结束（或每轮挖洞后）自动进入复盘：

```text
运行复盘 → 候选 lesson → 校验 → 应用 → 指标回看
```

- 三层 scope：`run`（本次）、`target`（这个站的稳定特征，会过期）、`global`（跨目标规律，≥3 次或人工批准）。
- lesson 生命周期：`candidate → validated → applied → retired`。
- 应用动作：规则门禁、回归用例、证明标准、prompt、模型路由、建面启发式。
- 防学歪：无 `evidence_refs` 只能 candidate；不自动改规则；应用前重跑校准集，指标下降回滚。

详见 [PRD §15.20](PRD.md)。

---

## 配置

单个文件描述本次测试的全部输入。

```yaml
project: shop
env: staging
profile: selfcheck          # selfcheck | bounty
intensity: standard         # safe | standard | redteam

scope:
  allow_hosts: [staging.shop.com]
  allow_methods: [GET, HEAD, OPTIONS]
  deny_paths: [/api/pay/*]
  max_rps: 10

surface:
  openapi: ./openapi.yaml

accounts:
  - role: anonymous
  - role: user_a
    type: bearer
    token: ${TOKEN_A}
    profile:                # 身份标识特征，越权判定依赖它
      phone_tail: "1234"
      tenant_id: "t-1001"
```

完整字段见 [`config/target.example.yaml`](config/target.example.yaml)。

| 字段 | 作用 |
|---|---|
| `scope.allow_hosts` | 唯一允许访问的目标，未命中直接拒绝 |
| `scope.deny_paths` | 额外禁写清单，优先级高于允许 |
| `accounts[].profile` | 身份标识特征，用于判断"读到的是不是别人的数据" |
| `profile` | `selfcheck` 追覆盖与门禁；`bounty` 追可提交性 |
| `intensity` | `safe` 生产只读；`standard` 带账号；`redteam` 只给 URL + scope 也能启动 |
| `authorization` | 赏金模式必填，无凭证拒绝启动 |

---

## 命令

当前可用（Python core）：

```bash
python -m core.run --url https://example.com
python -m core.run --url https://example.com --rules <id1,id2>
python -m core.run --url https://example.com --auth-path /api/admin
python -m core.run --resume runs/<run_id>
```

规划中：`preflight run / retest / regress / review`（见 PRD §6 / §12）。

产物写入 `runs/<run_id>/`（当前实际）：

```
runs/<run_id>/
├── state.json        执行状态，支持断点续跑
├── evidence/         原始请求与响应
├── report.md         可读报告
└── report.html       离线 HTML 报告
```

`surface.json` / `findings.json` / `archives/` 为规划中。

---

## 规则

一条规则描述一类检查，YAML 存放于 `rules/`。当前 25 条：**9 条有 `judge.strategy` 可执行**，16 条草案会被 loader 跳过。

```yaml
id: authz.anonymous.access
name: 敏感接口允许匿名未授权访问
category: authz
tier: P                  # R 只读 | P 探测 | W 可清理写 | D 破坏性
evidence_level: E1
severity_base: critical

request:
  method: GET
  paths: [/api/admin, /rest/admin/application-configuration]

judge:
  strategy: anonymous_json_api
  params: { large_threshold: 4096 }
  confirmed: 'status == 200 且 body 为非空 JSON 业务对象'
  not_vuln: '401/403、跳登录页、404/基线模板或返回 HTML'
  inconclusive: true

constraints:
  - max_requests: 5
  - no_write: true
```

三条硬规则：

| 规则 | 理由 |
|---|---|
| `judge` 必须有 `inconclusive` | 判不了的不硬判，是压误报的唯一办法 |
| `note` 必须写常见误报情形 | 这是规则真正值钱的部分 |
| `constraints` 不可为空 | 声明它能做什么、不能做什么 |
| **`judge.strategy` 必须已注册** | 否则 loader 跳过；可执行规则要在 `core/judge.py` 有对应策略 |

新增/修改规则后，先用 `regression/cases.yaml` 人工回放；`preflight regress` 规划中。

---

## 安全边界

| 机制 | 说明 |
|---|---|
| **目标白名单** | 未在 `scope` 中的主机拒绝访问，deny 恒优先 |
| **四档约束** | R 只读 / P 探测 / W 可清理写（需回滚）/ D 破坏性（需审批） |
| **强度档** | `safe` 生产只读；`standard` 带账号；`redteam` 模型驱动深挖 |
| **授权凭证** | 赏金模式无授权编号拒绝启动；R/P 在 scope 内免审 |
| **子 agent 隔离** | 临时子 agent 按 profile 限权；advisor/retro 无网络；不派生 |
| **默认不暴露** | 规划仅监听 `127.0.0.1:5090`；当前 core 无服务端口 |
| **无内置认证** | 单机部署，边界在网络层 |

远程访问用 SSH 隧道，不要暴露端口：

```bash
ssh -L 5090:127.0.0.1:5090 user@your-server
```

---

## 项目结构

```
packages/    (规划中，尚未实现)
  shared/    DTO 类型（前端后端共用）
  api/       Fastify：队列 / 状态 / 数据库 / 报告
  web/       Vue 3：四个页面
core/        Python：采集 / 规则 / 判定 / 报告（当前可用）
rules/       检测规则（25 条：9 可执行 + 16 草案）
engine/      判定层可执行脚本
prompts/     语义分级契约
regression/  回归案例
config/      配置模板
deploy/      容器编排（规划中）
docs/        规格与用户文档（含证明标准）
payloads/    精选 payload 元数据 + curated 原文（待抽取）
reference/   ARTEX 源码 + PayloadsAllTheThings
runs/        运行产物
```

---

## 文档

| 文档 | 内容 |
|---|---|
| **[产品规格 PRD](PRD.md)** | **先看这个**：定位、模式、四档、强度、判定管线、43 表、多 Agent、复盘成长 |
| **[证明标准 v1](docs/证明标准-v1.md)** | 认证/授权 + 注入；每类 confirm / deny / 对照 / 反例 |
| **[判定引擎规格](docs/判定引擎规格.md)** | 15 条标准 → 策略 → 证据 → 三态；ARTEX 取舍表 |
| **[P0 探针规格](docs/P0探针规格.md)** | 7 条 P0 的 control/attack/truth、阈值、验收 |
| **[探针编译器与证据包契约](docs/探针编译器与证据包契约.md)** | ProbePlan / EvidencePack / 策略接口 / 证据落盘 |
| **[API / DTO 与任务状态机](docs/API-DTO与任务状态机.md)** | Fastify 路由 / DTO / JSONL-SSE / run-probe 状态机 |
| **[Web 页面与交互规格](docs/Web页面与交互规格.md)** | 配置 / 任务 / 报告 / 仲裁 / 成长五个页面 |
| **[执行沙箱与工具网关](docs/执行沙箱与工具网关规格.md)** | L1/L2/L3 隔离、SSRF、命令白名单、证据落盘 |
| **[P0 实施计划](docs/P0实施计划.md)** | 7 条标准 / 22 API / 三页面 / sandbox 的里程碑与验收 |
| **[Payload 资产](payloads/README.md)** | 10 个安全 family 的元数据；原文不进 LLM 上下文 |
| **[Demo 200 行](docs/demo-200行.md)** | 一天跑通一条规则的最小实现清单 |
| **[Demo 之后](docs/demo之后.md)** | 批量跑真实目标、接 UI 的判断标准 |
| [实现检查清单](docs/实现检查清单.md) | 分阶段路径与验收断言 |
| [部署方案](docs/部署方案.md) | 单机部署、备份、故障排查（规划中） |
| [回归集模板](docs/回归集模板.md) | 回归案例采集与录入 |
| [内部研究](docs/internal/README.md) | ARTEX 提取资料（不是权威规格） |

---

## 许可

内部使用。
