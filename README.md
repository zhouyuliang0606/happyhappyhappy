<div align="center">

# preflight

**Sh​ip with evidence, not guesses.**

上线前自测与漏洞挖掘平台 · 每条结论可复现 · 单机 docker 一行启动

![status](https://img.shields.io/badge/status-design%20complete-blue?style=flat-square)
![stack](https://img.shields.io/badge/stack-TypeScript%20%2B%20Python-3178c6?style=flat-square)
![deploy](https://img.shields.io/badge/deploy-docker%20compose-2496ed?style=flat-square)
![port](https://img.shields.io/badge/listen-127.0.0.1%3A5090-success?style=flat-square)

</div>

---

```bash
docker compose -f deploy/docker-compose.yml up -d
open http://127.0.0.1:5090
```

<div align="center"><sub>第一步启动服务，第二步打开页面，第三步按引导填目标。</sub></div>

---

## 目录

- [为什么](#为什么)
- [快速开始](#快速开始)
- [工作方式](#工作方式)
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

## 快速开始

### 一、Docker（推荐）

```bash
cp deploy/.env.example .env            # 可选：LLM Key、OAST 域名
docker compose -f deploy/docker-compose.yml up -d
```

打开 <http://127.0.0.1:5090> → 引导页填项目、目标、账号 → 开始。

> **只跑只读与探测类检查**（不启用浏览器采集）：
> ```bash
> docker compose -f deploy/docker-compose.yml up -d app
> ```

### 二、本地开发

```bash
# Python 侧（采集 + 判定）
python -m venv .venv && source .venv/bin/activate
pip install -r deploy/requirements.txt
playwright install chromium

# Node 侧（API + UI）
corepack enable
pnpm install
pnpm --filter api dev
pnpm --filter web dev
```

### 三、只验证判定逻辑

不启动服务，直接跑一个任务：

```bash
python -m core.run --task examples/task.json
```

输出是 JSONL 事件流，可管道给 `jq`：

```bash
python -m core.run --task examples/task.json | jq -c 'select(.type=="finding")'
```

---

## 工作方式

```
┌──────────────────────────────────────────────────────────────┐
│  web  ·  Vue 3 + TS                    四个页面               │
│  配置  /  任务  /  报告  /  仲裁队列                          │
└───────────────────────────┬──────────────────────────────────┘
                            │ REST
┌───────────────────────────▼──────────────────────────────────┐
│  api  ·  Fastify + TS                  管状态                │
│  任务队列  ·  run 状态机  ·  SQLite  ·  报告渲染  ·  DTO      │
└───────────────────────────┬──────────────────────────────────┘
                            │ spawn + JSONL
┌───────────────────────────▼──────────────────────────────────┐
│  core  ·  Python                       管计算                │
│  采集  →  规则检查  →  四层判定  →  事件流                     │
└──────────────────────────────────────────────────────────────┘
```

**四层判定，逐层收敛：**

| 层 | 执行者 | 处理量 | 做什么 |
|---|---|---:|---|
| 硬排除 | 规则 YAML | ~55% | 404、与基线同字节、字段不存在 |
| 证据包 | 代码 | 全量 | 结构化提取响应、基线与字段 |
| 语义分级 | LLM | ~28% | 业务数据 vs 展示数据、机制缺陷是否成立 |
| 人工仲裁 | 人 | ~10% | 高代价 × 高不确定 |

---

## 配置

单个文件描述本次测试的全部输入。

```yaml
project: shop
env: staging
profile: selfcheck          # selfcheck | bounty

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
| `authorization` | 赏金模式必填，无凭证拒绝启动 |

---

## 命令

```bash
preflight run      --config config/target.yaml [--profile bounty]
preflight retest   --finding F-0042
preflight regress  --cases regression/cases.yaml
preflight review   --queue                    # 人工仲裁队列
```

产物写入 `runs/<run_id>/`：

```
runs/<run_id>/
├── state.json        执行状态，支持断点续跑
├── surface.json      接口与参数清单
├── findings.json     结论（含证据引用）
├── report.md         可读报告
├── evidence/         原始请求与响应
└── archives/         上下文压缩归档
```

---

## 规则

一条规则描述一类检查，YAML 存放于 `rules/`。

```yaml
id: idor.param.ownership
name: 多参数归属校验不全
category: authz
tier: P                  # R 只读 | P 探测 | C 变更确认
evidence_level: E1       # E1 回显 | E2 带外 | E3 时间 | E4 指纹
severity_base: medium

precondition:
  - 接口同时接收 ≥2 个身份相关参数

execute:
  steps:
    - 保持身份参数为本人，仅替换资源参数

judge:
  confirmed: resp.status == 200 AND 响应含他人归属字段
  not_vuln: resp.status in (401, 403, 404)
  inconclusive: true     # 强制出口

constraints:
  max_replacements: 3
  no_write: true
```

三条硬规则：

| 规则 | 理由 |
|---|---|
| `judge` 必须有 `inconclusive` | 判不了的不硬判，是压误报的唯一办法 |
| `note` 必须写常见误报情形 | 这是规则真正值钱的部分 |
| `constraints` 不可为空 | 声明它能做什么、不能做什么 |

新增规则后用回归集验证：

```bash
preflight regress --cases regression/cases.yaml --rules <新规则ID>
```

---

## 安全边界

| 机制 | 说明 |
|---|---|
| **目标白名单** | 未在 `scope` 中的主机拒绝访问，deny 恒优先 |
| **三档约束** | 只读 / 探测 / 变更确认；写操作需审批令牌 + 快照 |
| **授权凭证** | 赏金模式无授权编号拒绝启动 |
| **默认不暴露** | 仅监听 `127.0.0.1:5090` |
| **无内置认证** | 单机部署，边界在网络层 |

远程访问用 SSH 隧道，不要暴露端口：

```bash
ssh -L 5090:127.0.0.1:5090 user@your-server
```

---

## 项目结构

```
packages/
  shared/    DTO 类型（前端后端共用）
  api/       Fastify：队列 / 状态 / 数据库 / 报告
  web/       Vue 3：四个页面
core/        Python：采集 / 规则 / 判定（可独立运行）
rules/       检测规则 + 门禁规则
engine/      判定层可执行脚本
prompts/     语义分级契约
regression/  回归案例
config/      配置模板
deploy/      容器编排
docs/        规格与用户文档
```

---

## 文档

| 文档 | 内容 |
|---|---|
| **[Demo 200 行](docs/demo-200行.md)** | **先看这个**：一天跑通一条规则的最小实现清单 |
| **[Demo 之后](docs/demo之后.md)** | 批量跑 20 个真实目标，三个分支决策，接 UI 的判断标准 |
| [产品规格](docs/PRD.md) | 模式、档位、判定管线、数据模型、部署 |
| [实现检查清单](docs/实现检查清单.md) | 分阶段路径与验收断言 |
| [部署方案](docs/部署方案.md) | 单机部署、备份、故障排查 |
| [规则编写](rules/README.md) | 规则格式与三条硬规则 |
| [回归集模板](docs/回归集模板.md) | 回归案例采集与录入 |

---

## 许可

内部使用。
