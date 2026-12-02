# preflight

上线前自测与漏洞挖掘平台。输入目标与配置，输出可复现、可定级、可复测的漏洞报告。

```bash
docker compose up -d
open http://127.0.0.1:8000
```

---

## 特性

- **两种模式**：自测（追求覆盖与门禁）与赏金（追求可提交性），共用同一内核
- **四层判定**：规则硬排除 → 结构化证据 → 语义分级 → 人工仲裁，逐层收敛噪音
- **证据驱动**：每条结论绑定原始请求、响应与哈希，可一键复现
- **作用域约束**：白名单 + 授权凭证 + 档位 + 审批 + 快照回滚
- **单机部署**：SQLite 内嵌，无外部依赖，`docker compose up` 即用

---

## 快速开始

### Docker

```bash
cp deploy/.env.example .env          # 可选：填写 LLM Key 与 OAST 域名
docker compose -f deploy/docker-compose.yml up -d
```

打开 <http://127.0.0.1:8000>，按引导页填写项目、目标、账号即可。

只跑只读与探测类检查（不启用浏览器采集）：

```bash
docker compose -f deploy/docker-compose.yml up -d app
```

### 本地开发

```bash
python -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r deploy/requirements.txt
playwright install chromium

python -m preflight run --url https://target.example.com
```

### 从源码构建

```bash
git clone <repo> && cd preflight
docker build -f deploy/Dockerfile -t preflight:latest .
```

---

## 配置

单个文件描述本次测试的全部输入：`config/target.yaml`。

```yaml
project: shop
env: staging
profile: selfcheck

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
    profile:
      phone_tail: "1234"
      tenant_id: "t-1001"
```

完整字段说明见 [`config/target.example.yaml`](config/target.example.yaml)。

**关键字段：**

| 字段 | 作用 |
|---|---|
| `scope.allow_hosts` | 唯一允许访问的目标，未命中直接拒绝 |
| `scope.deny_paths` | 额外禁写清单，优先级高于允许 |
| `accounts[].profile` | 身份标识特征，越权判定依赖它 |
| `profile` | `selfcheck` 或 `bounty`，决定默认参数与输出格式 |

---

## 使用

```bash
# 自测
preflight run --config config/target.yaml --profile selfcheck

# 赏金
preflight run --config config/target.yaml --profile bounty

# 只跑指定规则
preflight run --config config/target.yaml --rules idor.read.cross_tenant,sqli.error.based

# 复测某条结论
preflight retest --finding F-0042

# 用回归集验证规则质量
preflight regress --cases regression/cases.yaml
```

产物：

```
runs/<run_id>/
├── state.json          执行状态（支持断点续跑）
├── surface.json        接口与参数清单
├── findings.json       结论（含证据引用）
├── report.md           可读报告
├── evidence/           原始请求与响应
└── archives/           上下文压缩归档
```

---

## 架构

```
core/     采集、判定、报告       纯逻辑，不依赖 Web 框架
api/      HTTP 接口              薄封装
web/      前端                   调用 api
```

**约束：删除 `api/` 与 `web/` 后，`core/` 必须仍可独立运行。**

| 目录 | 内容 |
|---|---|
| `core/` | 采集、判定、证据、报告 |
| `api/` | REST 接口 |
| `web/` | 前端页面 |
| `config/` | 配置模板 |
| `rules/` | 检测规则与门禁规则 |
| `engine/` | 判定层可执行脚本 |
| `prompts/` | 语义分级契约 |
| `regression/` | 回归案例 |
| `deploy/` | 容器编排 |
| `docs/` | 设计与用户文档 |

---

## 规则

规则为 YAML，放在 `rules/`，一条规则描述一类检查。

```yaml
id: idor.param.ownership
name: 多参数归属校验不全
category: authz
tier: P
evidence_level: E1
severity_base: medium

precondition:
  - 接口同时接收 ≥2 个身份相关参数

execute:
  steps:
    - 保持身份参数为本人，仅替换资源参数

judge:
  confirmed: resp.status == 200 AND 响应含他人归属字段
  not_vuln: resp.status in (401, 403, 404)
  inconclusive: true

constraints:
  max_replacements: 3
  no_write: true
```

- `tier`：`R` 只读 / `P` 探测 / `C` 变更确认
- `judge` 必须有 `inconclusive` 出口
- `constraints` 不可为空

新增规则后跑回归集验证：

```bash
preflight regress --cases regression/cases.yaml --rules <新规则ID>
```

---

## 安全边界

| 机制 | 说明 |
|---|---|
| 目标白名单 | 未在 `scope` 中的主机拒绝访问 |
| 档位约束 | 只读、探测、变更确认三级；写操作需审批与快照 |
| 授权凭证 | 赏金模式下无授权编号拒绝启动 |
| 网络监听 | 默认仅 `127.0.0.1`，远程访问请使用 SSH 隧道 |
| 无内置认证 | 单机部署，边界在网络层；如需多人使用请前置反向代理 |

远程访问示例：

```bash
ssh -L 8000:127.0.0.1:8000 user@your-server
```

---

## 文档

| 文档 | 内容 |
|---|---|
| [PRD](docs/PRD.md) | 完整规格：模式、档位、判定管线、数据模型、部署 |
| [部署方案](docs/部署方案.md) | 单机部署、数据备份、故障排查 |
| [实现检查清单](docs/实现检查清单.md) | 分阶段实现路径与验收断言 |
| [Skill 编写规范](Skill编写规范.md) | 检查流程的组织方式 |
| [工具注册表](工具注册表.md) | 外部工具选型与版本策略 |
| [回归集模板](docs/回归集模板.md) | 回归案例的采集与录入 |

---

## 环境要求

| 项 | 要求 |
|---|---|
| Docker | 24+（推荐） |
| Python | 3.11+（本地开发） |
| 磁盘 | `runs/` 增长较快，建议预留 10 GB |
| 网络 | 需可访问目标；赏金模式建议配置代理 |

---

## 许可

内部使用。
