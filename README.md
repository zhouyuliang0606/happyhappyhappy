# preflight

上线前自测 + 面向白帽的漏洞挖掘平台。**一套内核，两个 profile，单机版 docker 一行启动。**

> 当前状态：**设计完成（PRD v0.7），代码待写。**
> 规则、schema、skill、部署编排都已就位；缺的是 `core/` 那约 1,000 行执行骨架。
> 见 [实现检查清单](docs/实现检查清单.md)。

---

## 它是什么

| 是 | 不是 |
|---|---|
| 半黑盒 DAST（白盒建面 + 黑盒验证） | 不是红队 / 打穿工具 |
| **证据生产系统**（每条结论可复现） | 不是"AI 打洞" |
| 双 profile：自测 + 白帽 | 不是通用扫描平台 |
| CI 门禁（selfcheck） | 不含 C2 / 隧道 / webshell / 免杀 |

**核心一句话：把 300 条噪音收敛成 20 条能提交的结论。**

---

## 两种用法

```bash
# ① selfcheck —— 给自己的项目，追"覆盖 + 门禁"
preflight run --profile selfcheck \
  --project shop --url https://staging.shop.com --openapi ./openapi.yaml

# ② bounty —— 给白帽，追"可提交性"
preflight run --profile bounty --project h1 --url https://target.com
```

| | selfcheck | bounty |
|---|---|---|
| 北极星 | 历史漏洞复现率 ≥ 70% | 提交通过率 ≥ 60% |
| 规则策略 | 全跑（覆盖率要对账） | 按 ROI 跑 Top 30 |
| 噪音阈值 | confirmed 即出 | confirmed **且** submittable ≥ 60 |
| 输出主文件 | `findings.json`（给 CI） | `submission.md`（贴 H1/补天） |
| 授权凭证 | 可空 | **必填，无凭证拒绝启动** |

---

## 快速开始

### 路线 A · Docker（推荐，分发形态）

```bash
cp deploy/.env.example .env        # 填 LLM_KEY（可选）
docker compose -f deploy/docker-compose.yml up -d
open http://127.0.0.1:8000
```

两个容器：`app`（~250 MB）+ `browser`（~1.5 GB，独立）。
**没有 db 容器**——SQLite 在 `data/` 卷里。

> 只跑 L1/L2（纯 HTTP，不用浏览器）时：`docker compose up app`，browser 不拉。

### 路线 B · 本地开发（改代码时用这个）

```bash
python -m venv .venv && . .venv/bin/activate    # Windows: .venv\Scripts\activate
pip install -r deploy/requirements.txt
playwright install chromium

python -m preflight run --url https://target --rules hdr.missing.hsts
```

**开发时不要用 Docker**——改一行要重建镜像，太慢。见下方"为什么需要 Docker"。

### 路线 C · 只读设计

不写代码，先看设计是否靠谱：

```
docs/PRD.md          1159→1272 行，17 节 + 4 附录，完整规格
docs/实现检查清单.md  六阶段，第一步只要 200 行
```

---

## 目录

```
core/            采集 + 判定 + 报告（纯 Python，不 import FastAPI）
api/             FastAPI 薄包装
web/             Vue 3（四个页面）
config/          target.example.yaml —— 采集与判定的唯一输入
rules/           31 条检测规则 + gate/ 审批规则
skills/          7 个 SKILL.md（三层结构：SKILL.md + refs/ + scripts/）
regression/      9 例回归案例（accepted 状态标注）
engine/          anon_hard / anon_pack / replay（判定层已有可跑脚本）
prompts/         LLM 语义分级契约
deploy/          Dockerfile + compose + requirements
docs/            14 份设计文档
schema.sql       18 张表（Postgres 版；SQLite 差异见文末）
runs/            运行产物（证据 / 归档 / 报告，不入库）
```

**架构红线：把 `api/` 和 `web/` 全删掉，`core/` 必须能跑。**

---

## 文档索引

### 规格

| 文档 | 内容 |
|---|---|
| [PRD](docs/PRD.md) | 完整规格：双 profile / 三档 / 四层判定 / 18 张表 / 部署 |
| [实现检查清单](docs/实现检查清单.md) | 六阶段进化路径 + 5 个断言 + 停止信号 |
| [Skill 编写规范](Skill编写规范.md) | 三层结构 / 决策链写法 / 上下文纪律 |
| [工具注册表](工具注册表.md) | 6 个工具封顶 + nuclei 模板裁剪方案 |

### 从 ARTEX 提取

| 文档 | 内容 |
|---|---|
| [AI 架构](docs/artex-AI架构.md) | 三级压缩 + 归档可回读 + nudge |
| [agent 骨架](docs/artex-agent骨架.md) | norma 框架 553 符号 / 13 组件 |
| [骨架挖掘结论](docs/agent骨架-挖掘结论.md) | 能挖到什么、挖不到什么 |
| [规则库清单](docs/artex规则库清单.md) | 模板 14,057 / POC 9,580 / CVE 213,274 的取舍 |
| [采集规范](docs/采集规范.md) | chunk map / 浏览器 hook / baseline 必存 |
| [报告模板](docs/报告模板.md) | 四件套 + "每条证据要写 supports" |

### 实战校准

| 文档 | 内容 |
|---|---|
| [实战校准](docs/实战校准.md) | 从 2,616 份真实记录反推的 8 条补丁 |
| [POC 判定模式](docs/poc判定模式.md) | 14 个可泛化判定模式（8 个我们还没有） |
| [回放验证](docs/回放验证-第一次.md) | 规则 vs 人工：65.4% → 70.4% 的误差分析 |
| [回归集模板](docs/回归集模板.md) | 复现率 ≥70% 的采集与判定方法 |

### 部署

| 文档 | 内容 |
|---|---|
| [部署方案](docs/部署方案.md) | 单机版十节 + 故障排查表 |

---

## 关键设计（四条）

### ① 判定分四层，不是一层

```
硬排除（规则 YAML）  ~55%   404/403、与 baseline 同字节、字段不存在
证据包（代码）        全量   结构化提取 → {resp, baseline_diff, fields}
语义分级（LLM）      ~28%   A1/A2（业务数据 vs 展示）、C0/C2（缺陷是否成立）
人工仲裁（人）       ~10%   priority = severity × 不确定性 × 证据弱度
```

**LLM 只判"证据说明什么"，不判"漏洞是否存在"。** 后者由规则 + 证据链给出。

### ② 三档按影响面，不按攻击力

| 档 | 定义 | 审批 |
|---|---|---|
| **R 只读** | GET/HEAD，零副作用 | 免审 |
| **P 探测** | 构造请求验证缺陷，可清理 | scope 内免审 |
| **C 变更确认** | 真实写，必须回滚 | 审批 + 快照 |

### ③ 证据四级，只有两级能进 Critical

| 级别 | 形态 | 效力 |
|---|---|---|
| E1 回显 | 响应含命令输出 | confirmed |
| E2 带外 | OAST 收到回连 | confirmed |
| E3 时间 | 3/3 次一致延迟 | probable（不进 Critical） |
| E4 指纹 | 版本/配置匹配 | candidate（需人工） |

### ④ 判不了的一律 inconclusive

```
confirmed     → 进报告、进门禁
inconclusive  → 进人工队列，不计数、不门禁
not_vuln      → 不记录
```

**禁止硬判。** 这是误报率能压到 5% 以下的唯一办法。

---

## 安全边界

| 机制 | 规则 |
|---|---|
| **scope 白名单** | `asset` 表登记 host/CIDR/regex + 授权书 + 有效期；deny 恒优先 |
| **G3 闸门** | 默认 deny；scope 不命中 / 无审批 / 无快照 / bounty 无授权 → 拒绝 |
| **写操作** | 必须审批令牌 + 快照 ID，跑完自动回滚 |
| **禁写清单** | `write_deny` 叠加在 scope 之上（支付/退款/改密默认禁） |
| **无认证** | 单机监听 `127.0.0.1`，远程走 SSH 隧道——不自己写登录 |

---

## 为什么需要 Docker（它不是"一定"）

| 阶段 | 用 Docker？ | 理由 |
|---|---|---|
| **开发** | ❌ 不要 | 改一行要重建镜像；日志/卷权限/网络调试都变难 |
| **分发** | ✅ 必须 | 三个硬理由见下 |

**分发必须 Docker 的三个理由：**

1. **playwright 的 chromium 依赖十几个系统库**（libnss3、libatk、libgbm…），在用户机器上装失败率高，且 Windows/macOS/Linux 各一套
2. **运行环境一致**：Python 版本、时区、locale 差异会导致"你这也叫 bug？"
3. **数据隔离**：`runs/` 挂卷，容器删了证据还在

**不需要 Docker 的场景**：只跑 L1/L2（纯 HTTP，无浏览器）→ 直接 `pip install` 更快。

---

## 当前进度

| 模块 | 状态 |
|---|---|
| PRD | ✅ v0.7，1272 行 |
| schema.sql | ✅ 18 张表（纸面，未跑过） |
| rules/ | ✅ 31 条（25 文件含 gate） |
| skills/ | ⚠️ 7 个 SKILL.md，refs 待写 |
| engine/ | ⚠️ 判定层可跑（anon_hard 实测 55.6%/75.6%） |
| regression/ | ⚠️ 9 例（只有 1 条 accepted） |
| **core/** | ❌ **未写（唯一的硬阻塞）** |
| api/ web/ | ❌ 未写（core 通了才有意义） |

**下一步**：`docs/实现检查清单.md` 阶段 0——一条规则 + state.json + report.md，约 200 行。
