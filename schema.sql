-- ============================================================================
-- preflight schema v1.4 (SQLite / better-sqlite3 唯一真相源)
-- 对齐 PRD.md v1.4 §8 / §5.1(R/P/W/D) / §5.7-§5.9 / §15 / §16.8
--
-- 分层演进原则：
--   Phase 1（确定性扫盘必建，12 张）:
--     project, asset, scope_rule, action_catalog, run, decision,
--     account, probe, evidence, finding, coverage, retest
--   Phase 2 & 治理扩展（按需启用，14 张）:
--     exploration_node, exploration_edge, finding_case, finding_case_member,
--     finding_case_block, finding_relation, chain, arbitration, intervention,
--     intercept_rule, cleanup_pending, archive, llm_record, notification_channel
--
-- 约束：
--   1. decision 与 evidence 是地基，所有结论必须能指回 evidence.id
--   2. verdict 三态（confirmed | inconclusive | not_vuln），禁止硬判
--   3. finding.status 采用 9 态，由服务端白名单校验（不加 CHECK 以便演进）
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

CREATE TABLE IF NOT EXISTS run (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id      INTEGER NOT NULL REFERENCES project(id) ON DELETE CASCADE,
    profile         TEXT NOT NULL DEFAULT 'selfcheck' CHECK (profile IN ('selfcheck','bounty')),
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
    kind              TEXT NOT NULL DEFAULT 'idor' CHECK (kind IN ('idor','priv','anon','tamper')),
    endpoint          TEXT NOT NULL,
    param             TEXT,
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

CREATE TABLE IF NOT EXISTS evidence (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id       INTEGER NOT NULL REFERENCES run(id) ON DELETE CASCADE,
    probe_id     INTEGER REFERENCES probe(id) ON DELETE SET NULL,
    session_role TEXT,                      -- anonymous | user_a | user_b | admin
    step_index   INTEGER,                   -- 1基线 2正样本 3攻击 4真值
    position     INTEGER NOT NULL DEFAULT 1, -- 绑定到 finding 时的复现步骤顺序
    url          TEXT NOT NULL,
    host         TEXT NOT NULL,
    final_url    TEXT,
    content_type TEXT,
    status       INTEGER,
    req_raw      TEXT NOT NULL,
    resp_raw     TEXT,
    req_sha256   TEXT NOT NULL,
    resp_sha256  TEXT,
    norm_sha256  TEXT,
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
    check_id            INTEGER NOT NULL REFERENCES action_catalog(id),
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

COMMIT;
