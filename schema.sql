-- ============================================================================
-- preflight schema v0.3
-- 目标库：PostgreSQL 15+（SQLite 兼容差异见文末注）
-- 对齐 PRD §8（14 张表）+ §5.5（profile）+ §6.5（可提交性评分）
--
-- 设计原则：
--   1. decision 与 evidence 是地基，其余表都引用它们
--   2. 一切"结论"必须能指回 evidence.id
--   3. 判不了的不硬判 → verdict 有 inconclusive 出口
--   4. profile 只影响 run 与输出，不影响内核表结构
--   5. 规则命中统计内建（借鉴 ARTEX poc 表的 verified/hit_count 设计）
-- ============================================================================

BEGIN;

-- ─────────────────────────────────────────────────────────────────────────────
-- 1. project —— 项目（一个资产集合的容器）
-- ─────────────────────────────────────────────────────────────────────────────
CREATE TABLE project (
    id            BIGSERIAL PRIMARY KEY,
    name          TEXT NOT NULL UNIQUE,
    env           TEXT NOT NULL CHECK (env IN ('dev','staging','prod')),
    note          TEXT,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ─────────────────────────────────────────────────────────────────────────────
-- 2. asset —— 授权资产台账（唯一"能不能打"的依据）
--    bounty profile 下必须带授权凭证，否则 G1 门禁拒绝启动
-- ─────────────────────────────────────────────────────────────────────────────
CREATE TABLE asset (
    id                BIGSERIAL PRIMARY KEY,
    project_id        BIGINT NOT NULL REFERENCES project(id) ON DELETE CASCADE,
    kind              TEXT NOT NULL CHECK (kind IN ('host','url','regex','cidr')),
    value             TEXT NOT NULL,

    -- 允许的动作（空数组 = 只读）
    allow_methods     TEXT[] NOT NULL DEFAULT ARRAY['GET','HEAD','OPTIONS'],
    deny_paths        TEXT[] NOT NULL DEFAULT '{}',

    -- 授权凭证（bounty 必填；selfcheck 可为空）
    auth_ref          TEXT,          -- 授权书编号 / 工单号
    auth_scope_note   TEXT,          -- 授权范围原文摘要
    authorized_by     TEXT,
    expires_at        TIMESTAMPTZ,
    window_start      TIMESTAMPTZ,   -- 允许测试的时间窗
    window_end        TIMESTAMPTZ,

    max_rps           NUMERIC(5,2) NOT NULL DEFAULT 2.0,
    note              TEXT,
    created_at        TIMESTAMPTZ NOT NULL DEFAULT now(),

    -- 凭证完整性：bounty 模式下由应用层强制校验（见 zz_gate_check）
    CONSTRAINT asset_window_sane CHECK (window_end IS NULL OR window_start IS NULL OR window_end > window_start)
);

CREATE INDEX idx_asset_project ON asset(project_id);
CREATE INDEX idx_asset_value   ON asset(value);

-- ─────────────────────────────────────────────────────────────────────────────
-- 3. scope_rule —— 作用域规则（deny 恒优先于 allow）
-- ─────────────────────────────────────────────────────────────────────────────
CREATE TABLE scope_rule (
    id         BIGSERIAL PRIMARY KEY,
    asset_id   BIGINT NOT NULL REFERENCES asset(id) ON DELETE CASCADE,
    effect     TEXT NOT NULL CHECK (effect IN ('allow','deny')),
    pattern    TEXT NOT NULL,          -- 主机名 / regex / CIDR
    priority   INT NOT NULL DEFAULT 100,   -- 数值越大越先匹配（同 ARTEX 约定）
    note       TEXT
);

CREATE INDEX idx_scope_rule_asset ON scope_rule(asset_id, priority DESC);

-- ─────────────────────────────────────────────────────────────────────────────
-- 4. action_catalog —— 动作 + 规则统一目录（含命中统计）
--    effect 决定档位下限；hit_* 用于 ROI 排序与新颖度判断
-- ─────────────────────────────────────────────────────────────────────────────
CREATE TABLE action_catalog (
    id             BIGSERIAL PRIMARY KEY,
    name           TEXT NOT NULL UNIQUE,      -- 规则 id，如 idor.read.cross_tenant
    category       TEXT NOT NULL,             -- authz|injection|exposure|secret|config|logic
    tier           TEXT NOT NULL CHECK (tier IN ('R','P','C')),
    effect         TEXT NOT NULL CHECK (effect IN ('read','probe','write')),
    evidence_level TEXT CHECK (evidence_level IN ('E1','E2','E3','E4')),
    severity_base  TEXT CHECK (severity_base IN ('critical','high','medium','low')),
    owasp          TEXT,                      -- WSTG 编号，覆盖率账本用
    rule_path      TEXT,                      -- rules/<id>.yaml 的路径
    enabled        BOOLEAN NOT NULL DEFAULT true,

    -- 命中统计（借鉴 ARTEX poc.verified / hit_count / used_on）
    verified       BOOLEAN NOT NULL DEFAULT false,
    hit_count      INT NOT NULL DEFAULT 0,
    last_hit_at    TIMESTAMPTZ,
    false_positive_count INT NOT NULL DEFAULT 0,

    created_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ─────────────────────────────────────────────────────────────────────────────
-- 5. run —— 一次执行
-- ─────────────────────────────────────────────────────────────────────────────
CREATE TABLE run (
    id              BIGSERIAL PRIMARY KEY,
    project_id      BIGINT NOT NULL REFERENCES project(id) ON DELETE CASCADE,
    profile         TEXT NOT NULL DEFAULT 'selfcheck'
                    CHECK (profile IN ('selfcheck','bounty')),   -- v0.3

    tier            TEXT NOT NULL DEFAULT 'P' CHECK (tier IN ('R','P','C')),
    status          TEXT NOT NULL DEFAULT 'pending'
                    CHECK (status IN ('pending','running','done','failed','aborted')),

    baseline_run_id BIGINT REFERENCES run(id),
    snapshot_id     TEXT,          -- C 档写操作前的快照
    approval_by     TEXT,          -- C 档审批人

    state_path      TEXT,          -- runs/<id>/state.json
    started_at      TIMESTAMPTZ,
    finished_at     TIMESTAMPTZ,
    note            TEXT
);

CREATE INDEX idx_run_project ON run(project_id, started_at DESC);

-- ─────────────────────────────────────────────────────────────────────────────
-- 6. decision —— 闸门裁决日志（G3 逐请求生效的凭据）
-- ─────────────────────────────────────────────────────────────────────────────
CREATE TABLE decision (
    id         BIGSERIAL PRIMARY KEY,
    run_id     BIGINT NOT NULL REFERENCES run(id) ON DELETE CASCADE,
    action     TEXT NOT NULL,            -- action_catalog.name
    target     TEXT NOT NULL,            -- 实际请求的 url/host
    verdict    TEXT NOT NULL CHECK (verdict IN ('allow','ask','deny')),
    reason     TEXT NOT NULL,            -- deny 时必须写清哪条不满足
    ts         TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX idx_decision_run ON decision(run_id, ts);
CREATE INDEX idx_decision_deny ON decision(run_id) WHERE verdict <> 'allow';

-- ─────────────────────────────────────────────────────────────────────────────
-- 7. evidence —— 证据（一切结论的地基）
--    原始 req/resp 100% 落盘；报告里出现但这里没有的，不允许
-- ─────────────────────────────────────────────────────────────────────────────
CREATE TABLE evidence (
    id          BIGSERIAL PRIMARY KEY,
    run_id      BIGINT NOT NULL REFERENCES run(id) ON DELETE CASCADE,
    -- v1.2 身份层：探测单元归属 + 身份标记（越权判定的数据基础）
    probe_id     BIGINT,                -- 属于哪个探测单元（probe.id）
    session_role TEXT,                  -- 用哪个身份发的：anonymous|user_a|user_b|admin
    step_index   SMALLINT,              -- 单元内第几步：1基线 2正样本 3攻击 4真值
    req_raw     TEXT NOT NULL,
    resp_raw    TEXT,
    req_sha256  CHAR(64) NOT NULL,
    resp_sha256 CHAR(64),
    tool        TEXT NOT NULL,
    tool_version TEXT NOT NULL,
    tool_sha256 CHAR(64),               -- 二进制 hash，复现用
    ts          TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX idx_evidence_run ON evidence(run_id);

-- ─────────────────────────────────────────────────────────────────────────────
-- 8. finding —— 结论
-- ─────────────────────────────────────────────────────────────────────────────
CREATE TABLE finding (
    id            BIGSERIAL PRIMARY KEY,
    run_id        BIGINT NOT NULL REFERENCES run(id) ON DELETE CASCADE,
    check_id      BIGINT NOT NULL REFERENCES action_catalog(id),

    endpoint      TEXT NOT NULL,
    param         TEXT,
    verdict       TEXT NOT NULL CHECK (verdict IN ('confirmed','inconclusive','not_vuln')),
    severity      TEXT CHECK (severity IN ('critical','high','medium','low','info')),

    evidence_ids  BIGINT[] NOT NULL DEFAULT '{}',
    dup_key       TEXT NOT NULL,        -- 去重指纹：(check,endpoint,param) hash
    status        TEXT NOT NULL DEFAULT 'candidate'
                  CHECK (status IN ('candidate','verified','fixed','risk_accepted','false_positive')),
    risk_accepted_until TIMESTAMPTZ,
    owner         TEXT,

    -- v0.3
    submittable   INT CHECK (submittable BETWEEN 0 AND 100),   -- bounty 下必填
    dup_risk      TEXT CHECK (dup_risk IN ('low','medium','high')),
    cvss          TEXT,                                        -- CVSS 3.1 向量串

    first_seen    TIMESTAMPTZ NOT NULL DEFAULT now(),
    last_seen     TIMESTAMPTZ NOT NULL DEFAULT now(),
    hit_count     INT NOT NULL DEFAULT 1,

    CONSTRAINT finding_evidence_required
        CHECK (verdict <> 'confirmed' OR cardinality(evidence_ids) > 0),
    CONSTRAINT finding_submittable_required
        CHECK (submittable IS NOT NULL OR verdict <> 'confirmed')
);

CREATE UNIQUE INDEX uq_finding_dup ON finding(run_id, dup_key);
CREATE INDEX idx_finding_status  ON finding(run_id, status);
CREATE INDEX idx_finding_sev     ON finding(run_id, severity);

-- ─────────────────────────────────────────────────────────────────────────────
-- 9. finding_relation —— finding 之间的关系边（链推演的输入）
-- ─────────────────────────────────────────────────────────────────────────────
CREATE TABLE finding_relation (
    id           BIGSERIAL PRIMARY KEY,
    from_finding BIGINT NOT NULL REFERENCES finding(id) ON DELETE CASCADE,
    to_finding   BIGINT NOT NULL REFERENCES finding(id) ON DELETE CASCADE,
    relation     TEXT NOT NULL CHECK (relation IN
                 ('provides_access','provides_data','elevates_priv','bypasses_protection')),
    source       TEXT NOT NULL CHECK (source IN ('llm','human')),
    confirmed_by TEXT,
    ts           TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (from_finding, to_finding, relation)
);

-- ─────────────────────────────────────────────────────────────────────────────
-- 10. chain —— 链（图上一条路径 + 定级结果 + 锚点验证）
-- ─────────────────────────────────────────────────────────────────────────────
CREATE TABLE chain (
    id               BIGSERIAL PRIMARY KEY,
    run_id           BIGINT NOT NULL REFERENCES run(id) ON DELETE CASCADE,
    finding_ids      BIGINT[] NOT NULL,
    severity_before  TEXT,
    severity_after   TEXT,
    anchor_check     TEXT,              -- 锚点验证的请求/结果摘要
    status           TEXT NOT NULL DEFAULT 'pending'
                     CHECK (status IN ('pending','confirmed','rejected','inconclusive'))
);

-- ─────────────────────────────────────────────────────────────────────────────
-- 11. surface_node —— 面图节点（v0.3 加 profile 无关，但置信度必须留）
-- ─────────────────────────────────────────────────────────────────────────────
CREATE TABLE surface_node (
    id             BIGSERIAL PRIMARY KEY,
    project_id     BIGINT NOT NULL REFERENCES project(id) ON DELETE CASCADE,
    run_id         BIGINT REFERENCES run(id),   -- 哪一轮发现的
    kind           TEXT NOT NULL CHECK (kind IN ('asset','endpoint','param','field')),
    ref            TEXT NOT NULL,               -- "GET /api/users/{id}" / "id" / "phone"
    source_file    TEXT,
    source_line    INT,
    source_snippet TEXT,
    confidence     TEXT NOT NULL DEFAULT 'observed'
                   CHECK (confidence IN ('observed','inferred')),
    UNIQUE (project_id, kind, ref)
);

CREATE INDEX idx_surface_node_kind ON surface_node(project_id, kind);

-- ─────────────────────────────────────────────────────────────────────────────
-- 12. surface_edge —— 面图边
-- ─────────────────────────────────────────────────────────────────────────────
CREATE TABLE surface_edge (
    id        BIGSERIAL PRIMARY KEY,
    from_node BIGINT NOT NULL REFERENCES surface_node(id) ON DELETE CASCADE,
    to_node   BIGINT NOT NULL REFERENCES surface_node(id) ON DELETE CASCADE,
    kind      TEXT NOT NULL CHECK (kind IN ('calls','flows_to','returns')),
    UNIQUE (from_node, to_node, kind)
);

-- ─────────────────────────────────────────────────────────────────────────────
-- 13. coverage —— 覆盖率账本（selfcheck 核心产出）
-- ─────────────────────────────────────────────────────────────────────────────
CREATE TABLE coverage (
    id        BIGSERIAL PRIMARY KEY,
    run_id    BIGINT NOT NULL REFERENCES run(id) ON DELETE CASCADE,
    item_id   TEXT NOT NULL,         -- WSTG 编号或规则 id
    category  TEXT NOT NULL,
    status    TEXT NOT NULL CHECK (status IN ('tested','skipped','missing')),
    reason    TEXT,                  -- skipped/missing 必须写原因
    CONSTRAINT coverage_reason_required
        CHECK (status = 'tested' OR reason IS NOT NULL)
);

CREATE INDEX idx_coverage_run ON coverage(run_id, status);

-- ─────────────────────────────────────────────────────────────────────────────
-- 14. retest —— 复测记录
-- ─────────────────────────────────────────────────────────────────────────────
CREATE TABLE retest (
    id         BIGSERIAL PRIMARY KEY,
    finding_id BIGINT NOT NULL REFERENCES finding(id) ON DELETE CASCADE,
    ts         TIMESTAMPTZ NOT NULL DEFAULT now(),
    result     TEXT NOT NULL CHECK (result IN ('still','fixed','unclear')),
    evidence_id BIGINT REFERENCES evidence(id)
);

CREATE INDEX idx_retest_finding ON retest(finding_id, ts DESC);

-- ══════════════════════════════════════════════════════════════════════════
-- v1.2 身份层：账号池 + 探测单元（越权检测的数据基础）
-- 起因：只有匿名检测能力时，产出全是配置类（HSTS 8 条，submittable 1 分）。
--       越权检测需要「多身份 × 同一请求 × 交叉比对」，这需要两张表。
-- ══════════════════════════════════════════════════════════════════════════

-- 账号池：配置落库，运行时引用
-- 为什么不只用 target.yaml：需要记录「这条证据用了哪个身份」「这个身份的标识是什么」
CREATE TABLE account (
    id          BIGSERIAL PRIMARY KEY,
    project_id  BIGINT NOT NULL REFERENCES project(id) ON DELETE CASCADE,
    role        TEXT NOT NULL,          -- anonymous | user_a | user_b | admin
    auth_type   TEXT NOT NULL DEFAULT 'none',  -- none|bearer|cookie|header|basic
    secret_ref  TEXT,                   -- 环境变量名，绝不存明文
    -- profile 是 IDOR 判定的依据：响应里出现谁的标识 = 读到了谁的数据
    -- 例：{"phone_tail":"1234","tenant_id":"t-1001","user_id":"u-1001"}
    profile     JSONB NOT NULL DEFAULT '{}',
    enabled     BOOLEAN NOT NULL DEFAULT true,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (project_id, role)
);

-- 探测单元：把 N 个请求绑成一组对照
-- 水平越权(IDOR) = 4 步：匿名基线 / A读自己 / A读B / B读自己
-- 垂直越权 = 3 步：admin 发 / user 重放 / 确认低权被拒
-- 没有这张表，那 4 条 evidence 就是散的，judge 无法交叉比对
CREATE TABLE probe (
    id          BIGSERIAL PRIMARY KEY,
    run_id      BIGINT NOT NULL REFERENCES run(id) ON DELETE CASCADE,
    check_id    TEXT NOT NULL,          -- idor.read.cross_tenant / authz.role.escalation
    kind        TEXT NOT NULL DEFAULT 'idor',  -- idor(水平) | priv(垂直) | anon(未授权)
    endpoint    TEXT NOT NULL,
    param       TEXT,
    -- 派任务时就说清「什么算成立」，子 agent 才知道该收什么证据
    hypothesis       TEXT,              -- "只校验存在性，不校验归属"
    expected_evidence TEXT,             -- "响应含他人 userId"
    -- 三态判定（与 finding 一致）
    verdict     TEXT NOT NULL DEFAULT 'pending',
                -- pending | confirmed | inconclusive | not_vuln
    reason      TEXT,                   -- 判定理由（必须能说清依据哪个 step）
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    finished_at TIMESTAMPTZ,
    CONSTRAINT ck_probe_verdict CHECK (
        verdict IN ('pending','confirmed','inconclusive','not_vuln'))
);

-- 探测单元内步骤的角色约束（写在文档里，PG 不好用 CHECK 表达跨表逻辑）
-- step_index: 1=基线(匿名) 2=正样本(A读自己) 3=攻击(A读B) 4=真值(B读自己)
-- 垂直越权:  1=admin发 2=user重放 3=对照(可选)

CREATE INDEX idx_account_project ON account(project_id, role);
CREATE INDEX idx_probe_run ON probe(run_id, check_id);
CREATE INDEX idx_probe_verdict ON probe(run_id, verdict) WHERE verdict <> 'not_vuln';
CREATE INDEX idx_evidence_probe ON evidence(probe_id, step_index);


COMMIT;

-- ============================================================================
-- 注：SQLite 兼容差异
--   1. BIGSERIAL → INTEGER PRIMARY KEY AUTOINCREMENT
--   2. TIMESTAMPTZ → TEXT（ISO8601）
--   3. TEXT[] → JSON 文本，用 json_each 查
--   4. CHECK 里的 cardinality() → length()（JSON 数组）
--   5. 部分索引（WHERE）SQLite 支持；GENERATED 列不支持，已避开
--
-- 注：为什么 action_catalog 带 hit_count / false_positive_count
--   借鉴 ARTEX knowledge.db 的 poc 表：
--     verified / verified_note / hit_count / used_on / asset_target
--   它把"这个 POC 在哪类目标上成功过、验证过"作为一等数据。
--   本项目同理：规则的命中率决定 ROI 排序，误报率决定是否下线。
-- ============================================================================
