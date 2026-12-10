-- ============================================================================
-- preflight schema v1.9 (SQLite / better-sqlite3 唯一真相源)
-- 对齐 PRD.md v1.9 §8 / §5.1(R/P/W/D) / §5.7-§5.10 / §15 / §16.8
--
-- 分层演进原则：
--   Phase 1（确定性扫盘必建，12 张）:
--     project, asset, scope_rule, action_catalog, run, decision,
--     account, probe, evidence, finding, coverage, retest
--   Phase 2 & 治理扩展（按需启用，14 张）:
--     exploration_node, exploration_edge, finding_case, finding_case_member,
--     finding_case_block, finding_relation, chain, arbitration, intervention,
--     intercept_rule, cleanup_pending, archive, llm_record, notification_channel
--   v1.5 追加（3 张，26 → 29）:
--     agent_run, payload_family, agent_message
--   v1.6 追加（3 张，29 → 32）:
--     retrospective, lesson, lesson_action
--   v1.7 追加（1 张，32 → 33）:
--     critique
--   v1.8 追加（2 张，33 → 35）:
--     agent_spec, memory_doc
--   v1.9 追加（8 张，35 → 43）:
--     capability_check, agent_slot, evidence_claim, residual_unknown,
--     asset_segment, asset_fact, skill_catalog, agent_spec_audit
--   注：memory_fts（FTS5）由实现层从 memory/**/*.md 重建，不计入 43 张业务表
--
-- 约束：
--   1. decision 与 evidence 是地基，所有结论必须能指回 evidence.id
--   2. verdict 三态（confirmed | inconclusive | not_vuln），禁止硬判
--   3. finding.status 采用 9 态，由服务端白名单校验（不加 CHECK 以便演进）
--   4. v1.5: probe.kind 扩展 flow/race/idem/graphql/ws；run.intensity 为 safe/standard/redteam
--   5. v1.6: lesson 无 evidence_refs 只能 candidate；global 需 >=3 次或人工批准；target 必须 expires_at
--   6. v1.7: critique 材料性反驳未解决前不得维持 confirmed；只有用户勾选才 forwarded_to_main
--   7. v1.8: agent_spec.tools 是 base 子集；tier 不含 D；memory_doc 真相源是 markdown，不做向量
--   8. v1.8 执行层: probe 加 standard/strategy/tier/budget/plan；evidence 加 purpose/duration/body_path/head；finding 加 probe_id/standard_id
--   9. v1.9: 只有 observed 能进 finding；claimed 必须验证；missing capability 阻断 redteam；agent_spec_audit=fail 不得 active
-- ============================================================================

PRAGMA foreign_keys = ON;

BEGIN TRANSACTION;

-- ─────────────────────────────────────────────────────────────────────────────
-- Phase 1：确定性扫盘核心（12 张表）
-- ─────────────────────────────────────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS project (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT NOT NULL UNIQUE,
    env         TEXT NOT NULL CHECK (env IN ('dev','staging','prod')),
    note        TEXT,
    created_at  TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS asset (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id      INTEGER NOT NULL REFERENCES project(id) ON DELETE CASCADE,
    kind            TEXT NOT NULL CHECK (kind IN ('host','url','regex','cidr')),
    value           TEXT NOT NULL,
    allow_methods   TEXT NOT NULL DEFAULT '["GET","HEAD","OPTIONS"]', -- JSON array
    deny_paths      TEXT NOT NULL DEFAULT '[]',                      -- JSON array
    -- 授权凭证（bounty 必填，selfcheck 可空）
    auth_ref        TEXT,
    auth_scope_note TEXT,
    authorized_by   TEXT,
    expires_at      TEXT,
    window_start    TEXT,
    window_end      TEXT,
    max_rps         REAL NOT NULL DEFAULT 5.0,
    note            TEXT,
    -- v1.9 资产图谱补列（purge asset 口径收敛）
    segment_cidr    TEXT REFERENCES asset_segment(cidr) ON DELETE SET NULL,
    state           TEXT NOT NULL DEFAULT 'unknown'
                    CHECK (state IN ('unknown','alive','dead','filtered')),
    scope           TEXT CHECK (scope IS NULL OR scope IN ('external','internal')),
    priority        TEXT,
    potential       TEXT,
    assess_reason   TEXT,
    discovered_at   TEXT,
    last_seen       TEXT,
    created_at      TEXT NOT NULL DEFAULT (datetime('now')),
    CHECK (window_end IS NULL OR window_start IS NULL OR window_end > window_start)
);

CREATE INDEX IF NOT EXISTS idx_asset_project ON asset(project_id);
CREATE INDEX IF NOT EXISTS idx_asset_value   ON asset(value);

CREATE TABLE IF NOT EXISTS scope_rule (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    asset_id  INTEGER NOT NULL REFERENCES asset(id) ON DELETE CASCADE,
    effect    TEXT NOT NULL CHECK (effect IN ('allow','deny')),  -- deny 恒优先
    pattern   TEXT NOT NULL,
    priority  INTEGER NOT NULL DEFAULT 100,
    note      TEXT
);

CREATE INDEX IF NOT EXISTS idx_scope_rule_asset ON scope_rule(asset_id, priority DESC);

CREATE TABLE IF NOT EXISTS action_catalog (
    id                   INTEGER PRIMARY KEY AUTOINCREMENT,
    name                 TEXT NOT NULL UNIQUE,
    category             TEXT NOT NULL,
    tier                 TEXT NOT NULL CHECK (tier IN ('R','P','W','D')),
    effect               TEXT NOT NULL CHECK (effect IN ('read','probe','write','destructive')),
    evidence_level       TEXT CHECK (evidence_level IN ('E1','E2','E3','E4')),
    severity_base        TEXT CHECK (severity_base IN ('critical','high','medium','low')),
    owasp                TEXT,
    rule_path            TEXT,
    enabled              INTEGER NOT NULL DEFAULT 1 CHECK (enabled IN (0,1)),
    verified             INTEGER NOT NULL DEFAULT 0 CHECK (verified IN (0,1)),
    hit_count            INTEGER NOT NULL DEFAULT 0,
    last_hit_at          TEXT,
    false_positive_count INTEGER NOT NULL DEFAULT 0,
    created_at           TEXT NOT NULL DEFAULT (datetime('now'))
);

-- v1.5: payload 资产注册表（只存元数据，不存原文；payload 不进入 LLM 上下文）
CREATE TABLE IF NOT EXISTS payload_family (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    family      TEXT NOT NULL UNIQUE,       -- 如 sqli.error.quote / ssti.arithmetic
    context     TEXT NOT NULL CHECK (context IN ('query','body','path','header','cookie','json','multipart')),
    encoding    TEXT NOT NULL DEFAULT 'raw' CHECK (encoding IN ('raw','url','double_url','unicode','html')),
    signal      TEXT NOT NULL CHECK (signal IN ('error','boolean','timing','oast','echo')),
    risk_tier   TEXT NOT NULL DEFAULT 'P' CHECK (risk_tier IN ('R','P','W','D')),
    safe_marker TEXT,                        -- 如算术表达式 / 唯一 token
    source      TEXT,                        -- PayloadsAllTheThings / 自研 / 其他
    license     TEXT,
    enabled     INTEGER NOT NULL DEFAULT 1 CHECK (enabled IN (0,1)),
    note        TEXT,
    created_at  TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_payload_family_lookup ON payload_family(enabled, context, signal);

CREATE TABLE IF NOT EXISTS run (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id      INTEGER NOT NULL REFERENCES project(id) ON DELETE CASCADE,
    profile         TEXT NOT NULL DEFAULT 'selfcheck' CHECK (profile IN ('selfcheck','bounty')),
    intensity       TEXT NOT NULL DEFAULT 'standard' CHECK (intensity IN ('safe','standard','redteam')),
    mode            TEXT NOT NULL DEFAULT 'fast' CHECK (mode IN ('fast','deep')),
    tier            TEXT NOT NULL DEFAULT 'P' CHECK (tier IN ('R','P','W','D')),
    status          TEXT NOT NULL DEFAULT 'pending'
                    CHECK (status IN ('pending','running','paused','settling','done','failed','aborted')),
    paused_by       TEXT CHECK (paused_by IS NULL OR paused_by IN ('rule_conflict','llm_low_confidence','human_review','auto_threshold')),
    baseline_run_id INTEGER REFERENCES run(id),
    snapshot_id     TEXT,
    approval_by     TEXT,
    state_path      TEXT,
    terminal_reason TEXT,
    terminal_hint   TEXT,
    started_at      TEXT,
    finished_at     TEXT,
    note            TEXT
);

CREATE INDEX IF NOT EXISTS idx_run_project ON run(project_id, started_at DESC);

CREATE TABLE IF NOT EXISTS decision (
    id       INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id   INTEGER NOT NULL REFERENCES run(id) ON DELETE CASCADE,
    action   TEXT NOT NULL,
    target   TEXT NOT NULL,
    verdict  TEXT NOT NULL CHECK (verdict IN ('allow','ask','deny')),
    reason   TEXT NOT NULL,
    ts       TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_decision_run  ON decision(run_id, ts);
CREATE INDEX IF NOT EXISTS idx_decision_deny ON decision(run_id) WHERE verdict <> 'allow';

-- v1.2 身份层：账号池（profile 用于 IDOR 归属判定；secret_ref 仅存环境变量名）
CREATE TABLE IF NOT EXISTS account (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id  INTEGER NOT NULL REFERENCES project(id) ON DELETE CASCADE,
    role        TEXT NOT NULL,             -- anonymous | user_a | user_b | admin
    auth_type   TEXT NOT NULL DEFAULT 'none' CHECK (auth_type IN ('none','bearer','cookie','header','basic')),
    secret_ref  TEXT,
    profile     TEXT NOT NULL DEFAULT '{}', -- JSON: {"phone_tail":"1234","tenant_id":"t-1001"}
    health_url  TEXT,                       -- AuthHealthCheck 基准接口（防 Token 过期误判 401）
    enabled     INTEGER NOT NULL DEFAULT 1 CHECK (enabled IN (0,1)),
    created_at  TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE (project_id, role)
);

CREATE INDEX IF NOT EXISTS idx_account_project ON account(project_id, role);

-- v1.2 探测单元：把多请求对照（如 IDOR 四步法）绑成一组
CREATE TABLE IF NOT EXISTS probe (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id            INTEGER NOT NULL REFERENCES run(id) ON DELETE CASCADE,
    check_id          TEXT NOT NULL,
    kind              TEXT NOT NULL DEFAULT 'idor'
                      CHECK (kind IN ('idor','priv','anon','tamper','flow','race','idem','graphql','ws')),
    endpoint          TEXT NOT NULL,
    param             TEXT,
    standard_id       TEXT,                 -- v1.8: 证明标准 ID
    standard_version  INTEGER,              -- v1.8: 标准版本
    strategy          TEXT,                 -- v1.8: 策略名
    strategy_version  INTEGER,              -- v1.8: 策略版本
    tier              TEXT NOT NULL DEFAULT 'P' CHECK (tier IN ('R','P','W','D')),
    budget_json       TEXT NOT NULL DEFAULT '{}', -- v1.8: {max_requests,max_seconds,max_rps}
    plan_json         TEXT,                 -- v1.8: ProbePlan（steps/budget/stop）
    hypothesis        TEXT,
    expected_evidence TEXT,
    verdict           TEXT NOT NULL DEFAULT 'pending'
                      CHECK (verdict IN ('pending','confirmed','inconclusive','not_vuln')),
    reason            TEXT,
    created_at        TEXT NOT NULL DEFAULT (datetime('now')),
    finished_at       TEXT
);

CREATE INDEX IF NOT EXISTS idx_probe_run     ON probe(run_id, check_id);
CREATE INDEX IF NOT EXISTS idx_probe_verdict ON probe(run_id, verdict) WHERE verdict <> 'not_vuln';

-- v1.5: 临时子 agent 的执行账本（每次派发一条；status=refused 用于拒答率）
CREATE TABLE IF NOT EXISTS agent_run (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id           INTEGER NOT NULL REFERENCES run(id) ON DELETE CASCADE,
    intent_id        INTEGER,               -- exploration_node(id)，弱引用，允许先派发后落图
    profile          TEXT NOT NULL CHECK (profile IN ('scout','hunter','verifier','advisor','retro','critic')),
    model            TEXT NOT NULL,
    spec_id          INTEGER,                 -- v1.8: 自定义 agent_spec.id；固定 profile 为 NULL
    spec_version     INTEGER,                 -- v1.8: 自定义 spec 版本
    status           TEXT NOT NULL DEFAULT 'pending'
                     CHECK (status IN ('pending','running','done','failed','blocked','refused')),
    budget_requests  INTEGER NOT NULL DEFAULT 0,
    used_requests    INTEGER NOT NULL DEFAULT 0,
    output_schema    TEXT,                   -- JSON: orchestrator 给子 agent 的返回契约
    result_ref       TEXT,                   -- 结果文件 / agent_message 引用
    error            TEXT,
    started_at       TEXT,
    finished_at      TEXT,
    created_at       TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_agent_run_run    ON agent_run(run_id, status);
CREATE INDEX IF NOT EXISTS idx_agent_run_intent ON agent_run(intent_id);

CREATE TABLE IF NOT EXISTS evidence (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id       INTEGER NOT NULL REFERENCES run(id) ON DELETE CASCADE,
    probe_id     INTEGER REFERENCES probe(id) ON DELETE SET NULL,
    session_role TEXT,                      -- anonymous | user_a | user_b | admin
    step_index   INTEGER,                   -- 1基线 2正样本 3攻击 4真值
    purpose      TEXT                       -- v1.8: control/positive/attack/truth/baseline/followup
                 CHECK (purpose IS NULL OR purpose IN ('control','positive','attack','truth','baseline','followup')),
    position     INTEGER NOT NULL DEFAULT 1, -- 绑定到 finding 时的复现步骤顺序
    url          TEXT NOT NULL,
    host         TEXT NOT NULL,
    final_url    TEXT,
    content_type TEXT,
    status       INTEGER,
    duration_ms  INTEGER,                   -- v1.8: 请求耗时（时间盲注/统计用）
    req_head     TEXT,                      -- v1.8: 请求头快照
    resp_head    TEXT,                      -- v1.8: 响应头快照
    req_raw      TEXT NOT NULL,
    resp_raw     TEXT,
    req_sha256   TEXT NOT NULL,
    resp_sha256  TEXT,
    norm_sha256  TEXT,
    body_path    TEXT,                      -- v1.8: 完整响应体落盘路径
    body_bytes   INTEGER,                   -- v1.8: 完整响应体大小
    tool         TEXT NOT NULL,
    tool_version TEXT NOT NULL,
    tool_sha256  TEXT,
    ts           TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_evidence_run   ON evidence(run_id);
CREATE INDEX IF NOT EXISTS idx_evidence_probe ON evidence(probe_id, step_index);

CREATE TABLE IF NOT EXISTS finding (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id              INTEGER NOT NULL REFERENCES run(id) ON DELETE CASCADE,
    probe_id            INTEGER REFERENCES probe(id) ON DELETE SET NULL, -- v1.8: 产出本 finding 的探针
    check_id            INTEGER NOT NULL REFERENCES action_catalog(id),
    standard_id         TEXT,                 -- v1.8: 证明标准 ID
    endpoint            TEXT NOT NULL,
    param               TEXT,
    verdict             TEXT NOT NULL CHECK (verdict IN ('confirmed','inconclusive','not_vuln')),
    severity            TEXT CHECK (severity IN ('critical','high','medium','low','info')),
    evidence_ids        TEXT NOT NULL DEFAULT '[]', -- JSON array of evidence.id
    dup_key             TEXT NOT NULL,
    -- 9 态：pending | in_progress | confirmed | resolved | fixed | false_positive | ignored | duplicate | risk_accepted
    -- 不加 CHECK，由服务端白名单校验（兼容旧库演进）
    status              TEXT NOT NULL DEFAULT 'pending',
    risk_accepted_until TEXT,
    owner               TEXT,
    submittable         INTEGER CHECK (submittable IS NULL OR (submittable BETWEEN 0 AND 100)),
    dup_risk            TEXT CHECK (dup_risk IS NULL OR dup_risk IN ('low','medium','high')),
    cvss                TEXT,
    first_seen          TEXT NOT NULL DEFAULT (datetime('now')),
    last_seen           TEXT NOT NULL DEFAULT (datetime('now')),
    hit_count           INTEGER NOT NULL DEFAULT 1,
    CHECK (verdict <> 'confirmed' OR json_array_length(evidence_ids) > 0),
    CHECK (verdict <> 'confirmed' OR submittable IS NOT NULL)
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_finding_dup   ON finding(run_id, dup_key);
CREATE INDEX        IF NOT EXISTS idx_finding_stat ON finding(run_id, status);
CREATE INDEX        IF NOT EXISTS idx_finding_sev  ON finding(run_id, severity);

CREATE TABLE IF NOT EXISTS coverage (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id    INTEGER NOT NULL REFERENCES run(id) ON DELETE CASCADE,
    item_id   TEXT NOT NULL,
    category  TEXT NOT NULL,
    status    TEXT NOT NULL CHECK (status IN ('tested','skipped','missing')),
    reason    TEXT,
    CHECK (status = 'tested' OR reason IS NOT NULL)
);

CREATE INDEX IF NOT EXISTS idx_coverage_run ON coverage(run_id, status);

CREATE TABLE IF NOT EXISTS retest (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    finding_id  INTEGER NOT NULL REFERENCES finding(id) ON DELETE CASCADE,
    ts          TEXT NOT NULL DEFAULT (datetime('now')),
    result      TEXT NOT NULL CHECK (result IN ('reproduced','fixed','inconclusive')),
    evidence_id INTEGER REFERENCES evidence(id)
);

CREATE INDEX IF NOT EXISTS idx_retest_finding ON retest(finding_id, ts DESC);

-- ─────────────────────────────────────────────────────────────────────────────
-- Phase 2 & 协同治理扩展（14 张表）
-- ─────────────────────────────────────────────────────────────────────────────

-- 统一探索图（合并原 surface_node / intent / finding 节点态；SQL WHERE 原子状态机）
CREATE TABLE IF NOT EXISTS exploration_node (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id         INTEGER NOT NULL REFERENCES run(id) ON DELETE CASCADE,
    kind           TEXT NOT NULL CHECK (kind IN ('begin','goal','intent','fact','finding','hint','digest')),
    payload        TEXT NOT NULL DEFAULT '{}', -- JSON
    priority       INTEGER NOT NULL DEFAULT 0,
    state          TEXT NOT NULL DEFAULT 'open',
    origin         TEXT,
    owner          TEXT,
    blocked_reason TEXT,
    delete_reason  TEXT,
    created_at     TEXT NOT NULL DEFAULT (datetime('now')),
    completed_at   TEXT,
    CHECK (
        (kind='begin'   AND state IN ('open','done')) OR
        (kind='goal'    AND state IN ('open','met','abandoned')) OR
        (kind='intent'  AND state IN ('open','running','paused','done','blocked','exhausted','stopped','deleted')) OR
        (kind='fact'    AND state IN ('confirmed','dismissed','origin')) OR
        (kind='finding' AND state IN ('confirmed','dismissed')) OR
        (kind='hint'    AND state IN ('active','consumed')) OR
        (kind='digest'  AND state IN ('active','superseded'))
    )
);

CREATE INDEX IF NOT EXISTS idx_exp_node_run_kind ON exploration_node(run_id, kind, state);

CREATE TABLE IF NOT EXISTS exploration_edge (
    run_id  INTEGER NOT NULL REFERENCES run(id) ON DELETE CASCADE,
    src_id  INTEGER NOT NULL REFERENCES exploration_node(id) ON DELETE CASCADE,
    dst_id  INTEGER NOT NULL REFERENCES exploration_node(id) ON DELETE CASCADE,
    rel     TEXT NOT NULL CHECK (rel IN ('spawns','derived_from','yields','proves','covers')),
    PRIMARY KEY (run_id, src_id, rel, dst_id),
    CHECK (src_id <> dst_id)
);

-- v1.5: 子 agent 的反问/建议/结果消息；orchestrator 校验后合并进 exploration_node
CREATE TABLE IF NOT EXISTS agent_message (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id        INTEGER NOT NULL REFERENCES run(id) ON DELETE CASCADE,
    intent_id     INTEGER,
    author        TEXT NOT NULL,             -- agent_run.id / profile 名
    kind          TEXT NOT NULL CHECK (kind IN ('question','suggestion','result','claim','verification','hook')),
    confidence    TEXT CHECK (confidence IS NULL OR confidence IN ('claimed','observed','derived','inferred')),
    payload       TEXT NOT NULL DEFAULT '{}',-- JSON
    evidence_refs TEXT NOT NULL DEFAULT '[]',-- JSON array of evidence.id
    consumed      INTEGER NOT NULL DEFAULT 0 CHECK (consumed IN (0,1)),
    created_at    TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_agent_message_intent ON agent_message(run_id, intent_id, kind);

-- 判重与根因归并（finding_case）
CREATE TABLE IF NOT EXISTS finding_case (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id          INTEGER NOT NULL REFERENCES run(id) ON DELETE CASCADE,
    title           TEXT NOT NULL,
    root_cause      TEXT NOT NULL,
    severity        TEXT NOT NULL,
    version         INTEGER NOT NULL DEFAULT 1,
    report_md       TEXT
);

CREATE TABLE IF NOT EXISTS finding_case_member (
    finding_id  INTEGER PRIMARY KEY REFERENCES finding(id) ON DELETE CASCADE, -- 一洞只能进一组
    case_id     INTEGER NOT NULL REFERENCES finding_case(id) ON DELETE CASCADE,
    joined_at   TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS finding_case_block (
    left_id   INTEGER NOT NULL REFERENCES finding(id) ON DELETE CASCADE,
    right_id  INTEGER NOT NULL REFERENCES finding(id) ON DELETE CASCADE,
    reason    TEXT NOT NULL,
    PRIMARY KEY (left_id, right_id),
    CHECK (left_id < right_id)
);

CREATE TABLE IF NOT EXISTS finding_relation (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    from_finding INTEGER NOT NULL REFERENCES finding(id) ON DELETE CASCADE,
    to_finding   INTEGER NOT NULL REFERENCES finding(id) ON DELETE CASCADE,
    relation     TEXT NOT NULL CHECK (relation IN ('provides_access','provides_data','elevates_priv','bypasses_protection')),
    source       TEXT NOT NULL CHECK (source IN ('llm','human')),
    confirmed_by TEXT,
    ts           TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE (from_finding, to_finding, relation)
);

CREATE TABLE IF NOT EXISTS chain (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id          INTEGER NOT NULL REFERENCES run(id) ON DELETE CASCADE,
    finding_ids     TEXT NOT NULL, -- JSON array
    severity_before TEXT,
    severity_after  TEXT,
    anchor_check    TEXT,
    status          TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','confirmed','rejected','inconclusive'))
);

-- 第四层人工仲裁（单条进队不阻塞 run，仅阻塞 G4 出报告）
CREATE TABLE IF NOT EXISTS arbitration (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id        INTEGER NOT NULL REFERENCES run(id) ON DELETE CASCADE,
    finding_id    INTEGER NOT NULL REFERENCES finding(id) ON DELETE CASCADE,
    rule_says     TEXT NOT NULL, -- JSON
    llm_says      TEXT NOT NULL, -- JSON
    disagreement  TEXT NOT NULL,
    priority      REAL NOT NULL,
    trigger       TEXT NOT NULL CHECK (trigger IN ('high_sev_weak_evidence','rule_llm_conflict','llm_low_confidence','llm_contract_violation','chain_anchor')),
    human_verdict TEXT CHECK (human_verdict IS NULL OR human_verdict IN ('confirm_rule','confirm_llm','both_wrong','need_evidence')),
    verdict_by    TEXT,
    verdict_why   TEXT,
    resolved_at   TEXT,
    fed_back      INTEGER NOT NULL DEFAULT 0 CHECK (fed_back IN (0,1))
);

CREATE INDEX IF NOT EXISTS idx_arb_pending ON arbitration(run_id, priority DESC) WHERE human_verdict IS NULL;

-- 执行中干预（插话）
CREATE TABLE IF NOT EXISTS intervention (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id      INTEGER NOT NULL REFERENCES run(id) ON DELETE CASCADE,
    mode        TEXT NOT NULL CHECK (mode IN ('soft','hard')),
    text        TEXT NOT NULL DEFAULT '',
    reason      TEXT NOT NULL,
    at_step     TEXT,
    by          TEXT NOT NULL,
    ts          TEXT NOT NULL DEFAULT (datetime('now')),
    effect      TEXT,
    request_id  TEXT NOT NULL UNIQUE
);

-- G3 拦截规则（含 ask 三态 + 超时默认 deny）
CREATE TABLE IF NOT EXISTS intercept_rule (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    name            TEXT NOT NULL UNIQUE,
    enabled         INTEGER NOT NULL DEFAULT 1 CHECK (enabled IN (0,1)),
    priority        INTEGER NOT NULL DEFAULT 100,
    match_target    TEXT NOT NULL CHECK (match_target IN ('tool_name','tool_input')),
    match_type      TEXT NOT NULL CHECK (match_type IN ('string','regex')),
    pattern         TEXT NOT NULL,
    action          TEXT NOT NULL CHECK (action IN ('allow','deny','ask')),
    message         TEXT,
    timeout_enabled INTEGER NOT NULL DEFAULT 1 CHECK (timeout_enabled IN (0,1)),
    timeout_seconds INTEGER NOT NULL DEFAULT 60,
    timeout_action  TEXT NOT NULL DEFAULT 'deny' CHECK (timeout_action IN ('deny','allow'))
);

-- W 档回滚失败待人工清理清单（§5.9）
CREATE TABLE IF NOT EXISTS cleanup_pending (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id       INTEGER NOT NULL REFERENCES run(id) ON DELETE CASCADE,
    action_name  TEXT NOT NULL,
    target_url   TEXT NOT NULL,
    created_ref  TEXT,                      -- 已创建资源的 ID / 路径（若可提取）
    rollback_err TEXT NOT NULL,
    status       TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','cleaned')),
    created_at   TEXT NOT NULL DEFAULT (datetime('now'))
);

-- 上下文无损归档（Tier 1 必需）与 LLM 调用审计
CREATE TABLE IF NOT EXISTS archive (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id        INTEGER NOT NULL REFERENCES run(id) ON DELETE CASCADE,
    block_id      TEXT NOT NULL,
    tier          INTEGER NOT NULL DEFAULT 1 CHECK (tier IN (1,2,3)),
    range_start   TEXT NOT NULL,
    range_end     TEXT NOT NULL,
    path          TEXT NOT NULL,
    tokens_before INTEGER NOT NULL,
    tokens_after  INTEGER NOT NULL,
    created_at    TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS llm_record (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id         INTEGER NOT NULL REFERENCES run(id) ON DELETE CASCADE,
    task_id        TEXT,
    worker         TEXT,
    model          TEXT NOT NULL,
    input_tokens   INTEGER NOT NULL DEFAULT 0,
    output_tokens  INTEGER NOT NULL DEFAULT 0,
    cached_tokens  INTEGER NOT NULL DEFAULT 0,
    input_summary  TEXT,
    output_summary TEXT,
    duration_ms    INTEGER NOT NULL DEFAULT 0,
    ts             TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS notification_channel (
    id      INTEGER PRIMARY KEY AUTOINCREMENT,
    name    TEXT NOT NULL UNIQUE,
    kind    TEXT NOT NULL CHECK (kind IN ('dingtalk','feishu','wecom','webhook','telegram','email')),
    enabled INTEGER NOT NULL DEFAULT 1 CHECK (enabled IN (0,1)),
    config  TEXT NOT NULL,                 -- JSON
    mode    TEXT NOT NULL DEFAULT 'realtime' CHECK (mode IN ('realtime','digest')),
    filter  TEXT NOT NULL DEFAULT '{}'     -- JSON
);

-- ─────────────────────────────────────────────────────────────────────────────
-- v1.6：复盘与成长（3 张，29 → 32）
-- ─────────────────────────────────────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS retrospective (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id        INTEGER NOT NULL REFERENCES run(id) ON DELETE CASCADE,
    summary       TEXT,
    coverage_json TEXT NOT NULL DEFAULT '{}', -- 覆盖账本快照
    metrics_json  TEXT NOT NULL DEFAULT '{}', -- 三态/成本/拒答/证据完整度
    report_path   TEXT,
    created_at    TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_retro_run ON retrospective(run_id);

CREATE TABLE IF NOT EXISTS lesson (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id    INTEGER REFERENCES project(id) ON DELETE CASCADE,
    source_run_id INTEGER REFERENCES run(id) ON DELETE SET NULL,
    scope         TEXT NOT NULL CHECK (scope IN ('run','target','global')),
    target        TEXT,
    category      TEXT NOT NULL CHECK (category IN ('rule','proof','prompt','model','surface','tool')),
    title         TEXT NOT NULL,
    statement     TEXT NOT NULL,
    evidence_refs TEXT NOT NULL DEFAULT '[]', -- JSON array of evidence.id
    occurrences   INTEGER NOT NULL DEFAULT 1,
    confidence    TEXT NOT NULL DEFAULT 'low' CHECK (confidence IN ('low','medium','high')),
    status        TEXT NOT NULL DEFAULT 'candidate'
                  CHECK (status IN ('candidate','validated','applied','retired')),
    -- v1.9 ECC instinct：衰减 / 最近命中 / 晋升 / 聚类成 skill
    decay_score   REAL NOT NULL DEFAULT 1.0 CHECK (decay_score >= 0.0 AND decay_score <= 1.0),
    last_seen_at  TEXT,
    promoted_at   TEXT,
    evolved_skill_id TEXT,
    expires_at    TEXT,
    created_by    TEXT,
    created_at    TEXT NOT NULL DEFAULT (datetime('now')),
    CHECK (scope <> 'target' OR expires_at IS NOT NULL)
);

CREATE INDEX IF NOT EXISTS idx_lesson_scope  ON lesson(scope, status);
CREATE INDEX IF NOT EXISTS idx_lesson_target ON lesson(project_id, target);

CREATE TABLE IF NOT EXISTS lesson_action (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    lesson_id     INTEGER NOT NULL REFERENCES lesson(id) ON DELETE CASCADE,
    action_type   TEXT NOT NULL CHECK (action_type IN ('rule_gate','regression_case','proof_update','prompt_update','model_route','surface_heuristic','instinct_promote','skill_evolve')),
    target_ref    TEXT,                       -- 规则 ID / 用例 ID / 文档路径
    status        TEXT NOT NULL DEFAULT 'proposed'
                  CHECK (status IN ('proposed','approved','done','rejected')),
    owner         TEXT,
    applied_at    TEXT,
    metric_before TEXT,                       -- JSON
    metric_after  TEXT,                       -- JSON
    created_at    TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_lesson_action_lesson ON lesson_action(lesson_id, status);

-- ─────────────────────────────────────────────────────────────────────────────
-- v1.7：对抗式复核（1 张，32 → 33）
-- ─────────────────────────────────────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS critique (
    id                        INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id                    INTEGER NOT NULL REFERENCES run(id) ON DELETE CASCADE,
    intent_id                 INTEGER,
    target_ref                TEXT NOT NULL,   -- finding / probe / result 引用
    author                    TEXT NOT NULL,   -- critic profile / agent_run.id
    model                     TEXT,
    verdict_challenge         TEXT NOT NULL
                              CHECK (verdict_challenge IN ('confirm','downgrade','need_evidence','no_material_objection')),
    material_defects          TEXT NOT NULL DEFAULT '[]', -- JSON array
    alternative_explanations  TEXT NOT NULL DEFAULT '[]', -- JSON array
    missing_evidence          TEXT NOT NULL DEFAULT '[]', -- JSON array
    suggested_next_steps      TEXT NOT NULL DEFAULT '[]', -- JSON array
    confidence                TEXT NOT NULL DEFAULT 'low'
                              CHECK (confidence IN ('low','medium','high')),
    what_would_change_mind    TEXT,
    decision                  TEXT NOT NULL DEFAULT 'pending'
                              CHECK (decision IN ('pending','accepted','rejected','need_evidence','ignored')),
    forwarded_to_main         INTEGER NOT NULL DEFAULT 0 CHECK (forwarded_to_main IN (0,1)),
    user_note                 TEXT,
    created_at                TEXT NOT NULL DEFAULT (datetime('now')),
    resolved_at               TEXT
);

CREATE INDEX IF NOT EXISTS idx_critique_run    ON critique(run_id, decision);
CREATE INDEX IF NOT EXISTS idx_critique_target ON critique(target_ref);

-- ─────────────────────────────────────────────────────────────────────────────
-- v1.8：自定义 Agent 与记忆 Wiki（2 张，33 → 35）
-- memory_fts（FTS5）由实现层从 memory/**/*.md 重建，不计入业务表
-- ─────────────────────────────────────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS agent_spec (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    version       INTEGER NOT NULL DEFAULT 1,
    name          TEXT NOT NULL,
    base_profile  TEXT NOT NULL CHECK (base_profile IN ('scout','hunter','verifier','advisor','retro','critic')),
    system_prompt TEXT NOT NULL,
    tools         TEXT NOT NULL DEFAULT '[]',  -- JSON array；必须是 base profile 工具的子集
    tier          TEXT NOT NULL DEFAULT 'P' CHECK (tier IN ('R','P','W')), -- D 禁止
    budget        TEXT NOT NULL DEFAULT '{}',  -- JSON: {requests,seconds}
    output_schema TEXT NOT NULL DEFAULT '{}',  -- JSON schema
    status        TEXT NOT NULL DEFAULT 'draft'
                  CHECK (status IN ('draft','validated','active','retired')),
    created_by    TEXT,
    approved_by   TEXT,
    expires_at    TEXT,
    metrics_json  TEXT NOT NULL DEFAULT '{}',
    created_at    TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE (name, version)
);

CREATE INDEX IF NOT EXISTS idx_agent_spec_status ON agent_spec(status, base_profile);

CREATE TABLE IF NOT EXISTS memory_doc (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    path          TEXT NOT NULL UNIQUE,        -- memory/**.md，真相源
    scope         TEXT NOT NULL CHECK (scope IN ('target','global')),
    project_id    INTEGER REFERENCES project(id) ON DELETE CASCADE,
    target        TEXT,
    title         TEXT NOT NULL,
    summary       TEXT NOT NULL,
    tags          TEXT NOT NULL DEFAULT '[]',  -- JSON array
    body_sha256   TEXT NOT NULL,
    source_run_id INTEGER REFERENCES run(id) ON DELETE SET NULL,
    confidence    TEXT NOT NULL DEFAULT 'low'
                  CHECK (confidence IN ('low','medium','high')),
    status        TEXT NOT NULL DEFAULT 'candidate'
                  CHECK (status IN ('candidate','validated','canonical','deprecated')),
    expires_at    TEXT,
    updated_at    TEXT NOT NULL DEFAULT (datetime('now')),
    CHECK (scope <> 'target' OR expires_at IS NOT NULL)
);

CREATE INDEX IF NOT EXISTS idx_memory_doc_scope  ON memory_doc(scope, status);
CREATE INDEX IF NOT EXISTS idx_memory_doc_target ON memory_doc(project_id, target);

-- ─────────────────────────────────────────────────────────────────────────────
-- v1.9：ECC/purge 工程机制（8 张，35 → 43）
-- ─────────────────────────────────────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS capability_check (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id       INTEGER NOT NULL REFERENCES run(id) ON DELETE CASCADE,
    check_key    TEXT NOT NULL,               -- skill:xxx / env:FOFA_KEY / bin:nuclei / infra:oast
    category     TEXT NOT NULL
                 CHECK (category IN ('skill','env','binary','credential','infra','model','browser','network')),
    status       TEXT NOT NULL
                 CHECK (status IN ('ok','missing','degraded','skipped')),
    detail       TEXT NOT NULL DEFAULT '{}',  -- JSON: expected/actual/hint/limitations
    evidence_ref TEXT,
    checked_at   TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE (run_id, check_key)
);

CREATE INDEX IF NOT EXISTS idx_capability_run ON capability_check(run_id, status);

CREATE TABLE IF NOT EXISTS agent_slot (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id        INTEGER NOT NULL REFERENCES run(id) ON DELETE CASCADE,
    slot_no       INTEGER NOT NULL,
    agent_run_id  INTEGER REFERENCES agent_run(id) ON DELETE SET NULL,
    state         TEXT NOT NULL DEFAULT 'free'
                  CHECK (state IN ('free','leased','released','expired')),
    lease_until   TEXT,
    acquired_at   TEXT,
    released_at   TEXT,
    note          TEXT,
    UNIQUE (run_id, slot_no)
);

CREATE INDEX IF NOT EXISTS idx_agent_slot_run ON agent_slot(run_id, state);

CREATE TABLE IF NOT EXISTS evidence_claim (
    id                       INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id                   INTEGER NOT NULL REFERENCES run(id) ON DELETE CASCADE,
    agent_run_id             INTEGER REFERENCES agent_run(id) ON DELETE SET NULL,
    operation                TEXT NOT NULL,
    parameters               TEXT NOT NULL DEFAULT '{}',  -- JSON
    result                   TEXT NOT NULL DEFAULT '{}',  -- JSON
    confidence               TEXT NOT NULL DEFAULT 'claimed'
                             CHECK (confidence IN ('claimed','observed','derived','inferred')),
    authority                TEXT NOT NULL DEFAULT 'subagent-report'
                             CHECK (authority IN ('tool-output','database-record','screenshot','request-replay','subagent-report','operator-input')),
    ev_hash                  TEXT NOT NULL,              -- sha256(canonical semantic)
    status                   TEXT NOT NULL DEFAULT 'unverified'
                             CHECK (status IN ('unverified','verified','rejected','superseded')),
    verified_by_evidence_id  INTEGER REFERENCES evidence(id) ON DELETE SET NULL,
    limitations              TEXT NOT NULL DEFAULT '[]', -- JSON array
    supporting_claim_ids     TEXT NOT NULL DEFAULT '[]', -- JSON array
    raw_ref                  TEXT,
    created_at               TEXT NOT NULL DEFAULT (datetime('now')),
    verified_at              TEXT,
    UNIQUE (run_id, ev_hash)
);

CREATE INDEX IF NOT EXISTS idx_claim_run_status ON evidence_claim(run_id, status);
CREATE INDEX IF NOT EXISTS idx_claim_agent      ON evidence_claim(agent_run_id);

CREATE TABLE IF NOT EXISTS residual_unknown (
    id                     INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id                 INTEGER NOT NULL REFERENCES run(id) ON DELETE CASCADE,
    question               TEXT NOT NULL,
    status                 TEXT NOT NULL DEFAULT 'open'
                           CHECK (status IN ('open','investigating','blocked','contradicted','resolved','withdrawn')),
    severity               TEXT NOT NULL DEFAULT 'medium'
                           CHECK (severity IN ('low','medium','high','critical')),
    domain                 TEXT NOT NULL DEFAULT 'general',
    supporting_claim_ids   TEXT NOT NULL DEFAULT '[]',  -- JSON array
    contradicting_claim_ids TEXT NOT NULL DEFAULT '[]', -- JSON array
    recommended_probe      TEXT,
    resolution             TEXT,
    created_by             TEXT,
    created_at             TEXT NOT NULL DEFAULT (datetime('now')),
    resolved_at            TEXT
);

CREATE INDEX IF NOT EXISTS idx_unknown_run ON residual_unknown(run_id, status, severity);

CREATE TABLE IF NOT EXISTS asset_segment (
    cidr        TEXT PRIMARY KEY,
    ip_start    TEXT,
    ip_end      TEXT,
    org         TEXT,
    asn         TEXT,
    country     TEXT,
    city        TEXT,
    source      TEXT,
    first_seen  TEXT NOT NULL DEFAULT (datetime('now')),
    last_seen   TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_segment_org ON asset_segment(org);
CREATE INDEX IF NOT EXISTS idx_segment_asn ON asset_segment(asn);

CREATE TABLE IF NOT EXISTS asset_fact (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    asset_id    INTEGER NOT NULL REFERENCES asset(id) ON DELETE CASCADE,
    kind        TEXT NOT NULL
                CHECK (kind IN ('dns','port','service','fingerprint','header','tech','observation','endpoint')),
    key         TEXT NOT NULL,
    value       TEXT NOT NULL,
    confidence  REAL NOT NULL DEFAULT 1.0 CHECK (confidence >= 0.0 AND confidence <= 1.0),
    provenance  TEXT NOT NULL
                CHECK (provenance IN ('passive','active','manual','imported','agent')),
    tool        TEXT,
    evidence_id INTEGER REFERENCES evidence(id) ON DELETE SET NULL,
    raw_ref     TEXT,
    first_seen  TEXT NOT NULL DEFAULT (datetime('now')),
    last_seen   TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE (asset_id, kind, key, value)
);

CREATE INDEX IF NOT EXISTS idx_asset_fact_asset ON asset_fact(asset_id, kind, key);
CREATE INDEX IF NOT EXISTS idx_asset_fact_ev    ON asset_fact(evidence_id);

CREATE TABLE IF NOT EXISTS skill_catalog (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    skill_id        TEXT NOT NULL,
    version         TEXT NOT NULL DEFAULT '1',
    path            TEXT NOT NULL,
    sha256          TEXT NOT NULL,
    scope           TEXT NOT NULL DEFAULT 'builtin'
                    CHECK (scope IN ('builtin','user','project','plugin')),
    stage_allowlist TEXT NOT NULL DEFAULT '[]',  -- JSON array
    status          TEXT NOT NULL DEFAULT 'active'
                    CHECK (status IN ('active','disabled','retired')),
    usage_count     INTEGER NOT NULL DEFAULT 0,
    last_used_at    TEXT,
    retired_reason  TEXT,
    created_at      TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE (skill_id, version)
);

CREATE INDEX IF NOT EXISTS idx_skill_status ON skill_catalog(status, scope);

CREATE TABLE IF NOT EXISTS agent_spec_audit (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    spec_id       INTEGER NOT NULL REFERENCES agent_spec(id) ON DELETE CASCADE,
    spec_version  INTEGER NOT NULL,
    status        TEXT NOT NULL CHECK (status IN ('pass','warn','fail')),
    findings      TEXT NOT NULL DEFAULT '[]',  -- JSON array
    report_path   TEXT,
    audited_by    TEXT,
    audited_at    TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE (spec_id, spec_version)
);

CREATE INDEX IF NOT EXISTS idx_spec_audit_status ON agent_spec_audit(spec_id, status);

COMMIT;
