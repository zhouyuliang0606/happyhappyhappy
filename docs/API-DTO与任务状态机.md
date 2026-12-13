# API / DTO 与任务状态机 v0.1

> 版本：v0.1-draft ｜ 日期：2026-12-10 ｜ 状态：设计稿
>
> 技术栈：Fastify + TS（API/状态/DB）+ Vue（前端）+ Python core（采集/判定/报告，JSONL）。
> 关联：`docs/判定引擎规格.md`、`docs/探针编译器与证据包契约.md`、`schema.sql`、PRD §9/§15.6。

## 0. 约定

| 项 | 约定 |
|---|---|
| Base URL | `http://127.0.0.1:5090`（只绑本地，无认证） |
| 内容类型 | `application/json`；事件流 `text/event-stream` |
| 认证 | 无；边界在网络层（127.0.0.1 + SSH 隧道） |
| 错误包 | `{error:{code,message,details?,request_id}}` |
| 请求 ID | `x-request-id`，响应回显；日志可追 |
| ID | 内部 `id` 整数；对外 URL 用 `id`，另给 `key`（run 的时间串） |
| 时间 | ISO 8601，带时区 |
| 分页 | `?limit=&cursor=`；返回 `{items,next_cursor}` |
| 幂等 | POST 支持 `Idempotency-Key`；同 key 同结果 |
| 错误码 | 400 参数 / 404 不存在 / 409 状态冲突 / 422 校验失败 / 429 限流 / 500 内部 |
| CORS | 关闭；前端同源 |

## 1. DTO（TS 类型，`packages/shared/src/dto.ts`）

```ts
export type RunStatus = 'pending'|'running'|'paused'|'settling'|'done'|'failed'|'aborted';
export type Verdict = 'pending'|'confirmed'|'inconclusive'|'not_vuln';
export type FindingStatus = 'pending'|'in_progress'|'confirmed'|'resolved'|'fixed'
  |'false_positive'|'ignored'|'duplicate'|'risk_accepted';

export interface RunDTO {
  id: number; key: string;
  project_id: number; profile: 'selfcheck'|'bounty';
  intensity: 'safe'|'standard'|'redteam';
  status: RunStatus; paused_by?: string;
  target: string; started_at?: string; finished_at?: string;
  counts: { probes: number; confirmed: number; inconclusive: number; not_vuln: number };
}

export interface ProbeDTO {
  id: number; run_id: number; standard_id: string;
  strategy: string; tier: 'R'|'P'|'W'|'D';
  endpoint: string; param?: string;
  status: 'pending'|'running'|'done';
  verdict: Verdict; reason?: string;
  created_at: string; finished_at?: string;
}

export interface EvidenceDTO {
  id: number; run_id: number; probe_id?: number;
  session_role?: 'anonymous'|'user_a'|'user_b'|'admin';
  step_index?: number; purpose?: 'control'|'positive'|'attack'|'truth'|'baseline'|'followup';
  position: number; url: string; status?: number;
  duration_ms?: number; body_sha256?: string; body_path?: string; body_bytes?: number;
  req_head?: string; resp_head?: string; content_type?: string;
}

export interface FindingDTO {
  id: number; run_id: number; probe_id?: number;
  standard_id?: string; check_id: number;
  endpoint: string; param?: string;
  verdict: 'confirmed'|'inconclusive'|'not_vuln';
  severity?: 'critical'|'high'|'medium'|'low'|'info';
  status: FindingStatus; evidence_ids: number[];
  reason?: string; advice?: string;
  submittable?: number; dup_key: string; cvss?: string;
}

export interface EventDTO {
  seq: number; ts: string; run_id: number;
  type: 'run.started'|'stage.started'|'stage.done'|'probe.started'|'probe.step'
    |'probe.verdict'|'evidence.saved'|'finding.created'|'critique.created'
    |'run.paused'|'run.resumed'|'run.done'|'error'|'heartbeat';
  payload: Record<string, unknown>;
}

export interface ErrorDTO {
  error: { code: string; message: string; details?: unknown; request_id?: string };
}
```

## 2. API 清单

### 2.1 P0（先做）

| 方法 | 路径 | 作用 |
|---|---|---|
| GET | `/api/health` | 健康检查 + 版本 |
| GET | `/api/projects` | 项目列表 |
| POST | `/api/projects` | 新建项目 |
| GET | `/api/projects/:id/config` | 读 target.yaml |
| PUT | `/api/projects/:id/config` | 写配置（校验 scope/账号） |
| POST | `/api/projects/:id/config/validate` | 校验配置，返回缺项 |
| POST | `/api/runs` | 启动 run（body: target, mode?, rules?）；`mode=vertical` 走建面 + 匿名验证，默认 `rules` |
| GET | `/api/runs` | run 列表（状态/计数） |
| GET | `/api/runs/:id` | run 详情 |
| POST | `/api/runs/:id/pause` | 暂停（合作式，当前 step 后停） |
| POST | `/api/runs/:id/resume` | 恢复（从断点） |
| POST | `/api/runs/:id/stop` | 停止（aborted，保留证据） |
| GET | `/api/runs/:id/events` | SSE 事件流（支持 `Last-Event-ID`） |
| GET | `/api/runs/:id/probes` | probe 列表（状态/verdict） |
| GET | `/api/probes/:id` | probe 详情（plan/steps/evidence） |
| GET | `/api/evidence/:id` | 证据元数据 |
| GET | `/api/evidence/:id/blob` | 原始响应体（支持 Range） |
| GET | `/api/runs/:id/findings` | finding 列表 |
| GET | `/api/runs/:id/coverage` | 覆盖账本（tested / skipped / missing + reason） |
| GET | `/api/findings/:id` | finding 详情（证据/报告） |
| PATCH | `/api/findings/:id` | 人工改状态/备注 |
| POST | `/api/findings/:id/retest` | 复测 |
| GET | `/api/runs/:id/report` | 报告（md/html/json） |

### 2.2 P1（后做）

- `GET/POST /api/runs/:id/arbitration`（人工仲裁）
- `GET /api/runs/:id/retrospective`、`GET /api/lessons`、`POST /api/lessons/:id/actions`
- `GET/POST /api/critiques`、`POST /api/critiques/:id/forward`
- `GET /api/memory/search`、`GET /api/memory/doc?path=`、`POST /api/memory/pin`
- `GET/POST /api/agent-specs`、`POST /api/agent-specs/:id/approve`
- `GET /api/system/metrics`

### 2.3 原型对话 API（2026-12-12 新增）

当前工作台先走“会话 + 消息 + run 关联”的最小形态；仍复用上面的 run / SSE / evidence / report。

| 方法 | 路径 | 作用 |
|---|---|---|
| GET | `/api/conversations` | 会话列表（标题、最后消息、运行次数） |
| POST | `/api/conversations` | 新建会话 |
| GET | `/api/conversations/:id` | 会话详情 + 消息 + 关联 run |
| POST | `/api/conversations/:id/messages` | 发一条用户消息；返回 agent 回复，可能启动 run |
| GET | `/api/lab/status` | 本地靶场 8000 探活 |
| GET | `/api/agent/info` | 当前 provider / 模型 / 工具白名单 / 隔离规则 |
| GET | `/api/settings/llm` | 读取模型配置（Key 脱敏） |
| PUT | `/api/settings/llm` | 保存/清除模型配置（写本机 `data/llm-config.json`） |
| POST | `/api/settings/llm/test` | 用当前表单/已存配置真实测试一次模型连接 |

消息字段：`role`（user/agent）、`kind`（text / run_start / run_summary / report）、`run_key`、`content`。
`POST messages` 的 body：`{content}`；当前为自测模式，操作者负责确认目标为自有或已授权，不在 API 层逐目标要求授权字段。
每条 agent 消息可关联 `tool_call` 记录（工具名、参数、结果摘要、状态），用于前端展示真实工具轨迹；`GET /api/agent/info` 返回当前 provider、模型、工具白名单与隔离规则。


## 3. 事件协议（JSONL + SSE）

### 3.1 事件源

- Python core 写 `runs/<key>/events.jsonl`，一行一个事件。
- Node 不逐条写 DB；SSE 直接 tail 文件，按 `seq` 去重。
- 历史回放：`GET /api/runs/:id/events?from=seq`；SSE 用 `Last-Event-ID`。

### 3.2 事件格式

```json
{"seq":12,"ts":"2026-12-10T12:00:00+08:00","run_id":7,"type":"probe.verdict",
 "payload":{"probe_id":3,"standard_id":"idor.read.cross_tenant","verdict":"confirmed","evidence_ids":[11,12,13,14]}}
```

### 3.3 顺序与心跳

- `seq` 单调递增；客户端按 seq 去重。
- 每 15s 无事件发 `heartbeat`。
- run 结束发 `run.done`，payload 含 `terminal_reason/hint`。
- 断线重连：带 `Last-Event-ID: <seq>`，服务端从 seq+1 补发。

## 4. 任务状态机

### 4.1 run

| 当前 | 事件 | 下一状态 | 守卫 |
|---|---|---|---|
| pending | start | running | 配置校验通过、scope 非空 |
| running | pause | paused | 当前 step 完成后 |
| paused | resume | running | 无未决 scope 冲突 |
| running | settle | settling | 预算/停止条件触发 |
| settling | done | done | 报告生成、证据完整 |
| running/settling | stop | aborted | 用户叫停；保留证据 |
| running | error | failed | core 退出非 0 |

- `paused_by`: `rule_conflict | llm_low_confidence | human_review | auto_threshold | user`。
- `terminal_reason`: `completed | max_turns | timeout | no_progress | context_limit | paused | killed | goal_met | aborted_streaming | aborted_tools`。
- 每个终态写 `terminal_hint`。

### 4.2 stage

`pending → running → done | failed | skipped`；stage 完成写 `state.json`，resume 跳过 `done`。

### 4.3 probe

| 当前 | 事件 | 下一状态 |
|---|---|---|
| pending | start | running |
| running | verdict | done（verdict=confirmed/inconclusive/not_vuln） |
| running | stop | done（inconclusive，reason=aborted） |
| running | error | done（inconclusive，reason=probe_error） |

- `verdict=pending` 只表示未出结论；`status` 由 `created_at/finished_at` 推断（P0 不新增列）。
- 同一 `probe_id+standard_version+strategy_version` 幂等；重跑覆盖结论，不追加。

### 4.4 finding

9 态；允许的人工迁移：

```
pending → in_progress → confirmed → fixed | risk_accepted | false_positive | duplicate | ignored
confirmed → resolved → fixed
false_positive/duplicate/ignored → pending（复核后重开）
```

- `risk_accepted` 必须带 `risk_accepted_until`。
- `duplicate` 必须有 `finding_case` 或 `dup_key` 证据。

### 4.5 critique / lesson

- critique：`pending → accepted | rejected | need_evidence | ignored`；`forwarded_to_main` 只由用户操作置 1。
- lesson：`candidate → validated → applied → retired`；global 需 ≥3 次或人工批准。

## 5. Python core 协议

### 5.1 调用

```bash
python -m core.run --task runs/<key>/task.json --jsonl
```

`task.json`：

```json
{
  "run_key": "20261210-120000",
  "target": "https://staging.example.com",
  "profile": "selfcheck",
  "intensity": "standard",
  "config_path": "config/target.yaml",
  "rules": ["authz.anonymous.access", "idor.read.cross_tenant"],
  "auth_path": "/api/admin",
  "resume": false,
  "out_dir": "runs/20261210-120000"
}
```

### 5.2 输出

- stdout：JSONL 事件（见 §3.2）。
- stderr：日志；不进前端。
- 退出码：`0` 成功、`2` 配置/输入错误、`3` 运行时失败。
- 暂停/停止：Node 发 `SIGTERM`；core 在 step 边界退出，写 `run.paused/run.aborted` 事件。
- 续跑：`resume=true` + 已有 `state.json`；跳过 done step。

### 5.3 与 Node 的边界

- Python 不碰 DB；只写 `runs/<key>/`（events/evidence/report/state）。
- Node 负责 DB 投影：run/probe/evidence/finding 元数据在 run 完成后或事件流中增量写入。
- 证据 body 落 `runs/<key>/evidence/blobs/`；Node 只存路径/哈希/长度。

## 6. 并发、恢复与限流

| 项 | 约定 |
|---|---|
| 单机并发 | 同时最多 1 个 running run；其余排队（P0） |
| 探针并发 | 2–4（按机理，不按接口数量） |
| 限流 | 全局/目标/接口三级令牌桶；429 熔断 |
| 恢复 | `state.json` + events seq；SSE `Last-Event-ID` |
| 幂等 | `Idempotency-Key` + probe step key |
| 软删 | run/finding 默认软删；硬删需显式 + 回执 |

## 7. 安全

- 只绑 `127.0.0.1`；无认证/无 CORS。
- 所有 execute 前过 G3：scope/deny/tier/rate/circuit。
- 证据脱敏：Cookie/Token/手机号不打进报告。
- `GET /api/evidence/:id/blob` 仅本地；禁止目录穿越（只按 DB path）。
- 错误信息不回显内部路径/凭据。

## 8. P0 验收

- [ ] 启动 run → SSE 收到 `run.started`/`stage.*`/`probe.verdict`/`run.done`。
- [ ] 暂停后 core 在 step 边界停；resume 从断点继续，不重复 done。
- [ ] `GET /api/runs/:id/findings` 与 `probe.verdict` 一致。
- [ ] 每条 finding 能追到 evidence + blob。
- [ ] SSE 断线重连带 `Last-Event-ID` 不丢事件、不重复。
- [ ] 409：对终态 run pause；404：不存在的 probe/evidence。
- [ ] 429：限流触发时返回错误包，不崩。

## 9. 待定

- `run.key` 用时间串还是 ULID。
- 事件是否落 DB（P0 用文件；P1 再加 `run_event` 表）。
- 多项目并发/多 run 排队的调度策略。
- `probe.status` 是否单独加列（P0 用 created/finished 推断）。
- 报告生成在 Node 还是 Python（P0 用 Python 写 md/html，Node 只透传）。
