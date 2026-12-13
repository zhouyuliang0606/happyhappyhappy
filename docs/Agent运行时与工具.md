# Agent 运行时与工具（最小原型）

> 版本：v0.1 ｜ 日期：2026-12-12 ｜ 状态：可运行原型
> 关联：`PRD.md` §15.5 / §15.19 / §15.24、`docs/PRD纵向Demo-v1.md`、`docs/原型走查清单.md`

## 0. 先对齐口径

PRD §15.5 的旧口径是：**不设独立 `mainagent` 对话，六种操舵进工作台**；它并没有把“对话作为主入口”写死。
2026-12-12 的原型把对话做成工作台唯一入口，但不新增第二个 agent 入口：
用户消息 → orchestrator（工作台）→ tool calling → run/证据/报告。设计角色仍是 `goals_init` / `planner` / `worker` + 确定性 `judge`。

## 1. 最小运行时

```text
用户消息
  → 会话/消息落库
  → Agent Runtime
      ├─ 有 DEEPSEEK_API_KEY / OPENAI_API_KEY：模型 tool-calling（最多 4 轮）
      └─ 无 Key 或模型失败：确定性规则 fallback
  → 工具白名单执行
  → tool_call 记录 + agent 消息
  → run 事件（SSE）→ 对话轨迹 + 右栏执行图
```

- **模型路径**：OpenAI 兼容 `/chat/completions`，`tools` 只暴露下面的白名单；模型不能执行任意命令。
- **fallback**：同一套工具，用确定性意图路由（扫描 / 停止 / 报告 / 帮助）执行；对话里同样记录 tool_call。
- **模型失败**：如果已经执行过工具，不会重复执行副作用工具；返回已执行结果并标注 fallback。
- **完成总结**：run 结束后由服务端自动写入一条 `run_summary` 消息（不是模型猜的）。

## 2. 内置工具（白名单）

| 工具 | 作用 | 效果 | 关键限制 |
|---|---|---|---|
| `scan_target` | 对目标启动只读自检：自动建面 + 匿名访问验证 | probe | 只发 GET/HEAD；公网必须用户先确认授权；单并发；云元数据拦截 |
| `stop_scan` | 停止当前运行 | probe | 只停当前对话/全局正在运行的一个 run |
| `get_run_status` | 查询最近一次运行状态与计数 | read | 只读 DB 投影 |
| `list_findings` | 读取最近一次结论摘要 | read | 最多 10 条；不返回原始报文 |
| `get_report` | 获取 HTML / Markdown 报告链接 | read | 仅已完成 run |
| `check_lab` | 检查本地靶场 8000 | read | 仅 127.0.0.1:8000 |

工具定义在 `packages/api/src/tools.ts`，模型只看到这些 schema；`scan_target` 的授权参数**不由模型提供**，由用户勾选/文本确认注入上下文。

`scan_target` 启动的是纵向模式：`plan.created → surface.* → baseline → probe.started/evidence/verdict → finding.created → coverage.updated → report.ready → done`。建面只抓同源首页、链接、表单、脚本、robots、sitemap；匿名 probe 对每个 API endpoint 发 control / attack 两次 GET，并在证据里记录状态码与响应指纹。

## 3. 隔离边界

- **工具白名单**：未知工具直接拒绝。
- **无 shell / 任意命令 / 文件读写**：运行时没有提供此类工具。
- **目标校验**：URL 协议、云元数据拦截、自测模式；scope 固定同源只读。
- **只读规则**：当前只跑 R/P 档规则，不发 POST/PUT/DELETE。
- **单并发**：同时只允许一个 running run；第二个目标返回“已有扫描在跑”。
- **密钥隔离**：LLM Key 只在服务端 env / `.env`，不下发前端；错误响应不回显 Key。
- **输出裁剪**：工具结果进模型上下文前截断到 2k 字符；结论只给摘要，不给原始报文。
- **前端不直连模型**：浏览器只调本地 Fastify。

这还不是容器沙箱；后续 L2 sandbox / tool gateway 见 `docs/执行沙箱与工具网关规格.md`。

## 4. 配置

界面入口：输入框左下角「配置模型」或左侧「API 设置」。保存后写入本机 `data/llm-config.json`，下一条消息立即生效，不需要重启；Key 不回传前端。

也可以复制 `.env.example` 为 `.env`（已被 gitignore）：

```ini
DEEPSEEK_API_KEY=...
# DEEPSEEK_BASE_URL=https://api.deepseek.com
# DEEPSEEK_MODEL=deepseek-chat
```

或：

```ini
OPENAI_API_KEY=...
OPENAI_BASE_URL=https://api.openai.com/v1
OPENAI_MODEL=gpt-4o-mini
```

设置文件优先于环境变量；两者都配置时以界面保存的为准。未配置时，界面模型 chip 显示“规则 fallback”，但工具调用、对话、运行链路都正常。

本机 Magpie 示例（2026-12-12 实测）：

```text
提供方：OpenAI 兼容
Base URL：http://127.0.0.1:3425/v1
模型：auto/deepseek-v4.1-flash
Authorization：sk-magpie-local（本机代理当前不校验，仅占位）
```

实测链路：`check_lab → scan_target → get_run_status → list_findings`；纵向 run 自动发现 17 个 endpoint、实测 8 个，最终 2 确认 / 3 待确认 / 3 正常。

> 注意：`data/llm-config.json` 是本地明文文件（目录已 gitignore）。不要把生产 Key 放在共享机器上。

## 5. 现在没做

- LLM 路径已用本机 Magpie（OpenAI 兼容代理）实测 tool-calling；DeepSeek / OpenAI 官方端点仍需各自的 Key 验证。
- 多 Agent：`planner` / `worker` 池、agent slot、`claimed→observed`、`residual_unknown`、critic 尚未实现；右栏执行图已按真实事件投影（计划 / 建面 / 证据 / 判定），但还不是完整的多 Agent DAG。
- 工具执行沙箱：没有容器/gateway；当前只靠代码层白名单和只读规则。
- 记忆/复盘：未接。
- 写操作 / 利用链 / 后渗透：明确不做。

## 6. 验收（原型）

- [x] 发“对 http://127.0.0.1:8000 做一次只读自检”：对话出现 `scan_target` 工具卡；计划卡、建面卡、探测行和 `run_summary` 依次出现。
- [x] 纵向执行图：目标 → 计划 → 建面 → 对照/重复 → 判定 → 覆盖 → 报告；点节点能定位对话，点证据能打开原文。
- [x] 发“查看最近报告”：出现 `get_run_status` / `list_findings` / `get_report` 三张工具卡和报告卡。
- [ ] 发“停止”：出现 `stop_scan` 工具卡；无运行时不崩。
- [x] 刷新页面：工具卡、消息、执行图仍在。
- [x] 不配 Key：模型 chip 为“规则 fallback”，纵向流程全部可用（实测 2/3/3）。
- [x] 本机 Magpie：模型 chip 为 `openai · tool calling`；模型实际调用 `check_lab` / `scan_target` / `get_run_status` / `list_findings`。
- [x] 公网目标不勾授权：`scan_target` 返回授权提示，不启动 run。
