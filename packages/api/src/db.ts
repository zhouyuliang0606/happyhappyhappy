import fs from 'node:fs';
import path from 'node:path';
import Database from 'better-sqlite3';
import { DATA_DIR, DB_PATH } from './config.js';

export interface Counts {
  confirmed: number;
  inconclusive: number;
  not_vuln: number;
}

export interface RunRecord {
  key: string;
  target: string;
  profile: string;
  intensity: string;
  rules: string[];
  auth_path: string | null;
  status: string;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
  counts: Counts;
  report_path: string | null;
  html_path: string | null;
  error: string | null;
}

export interface FindingRecord {
  id: number;
  run_key: string;
  rule: string;
  tier: string;
  title: string;
  severity: string;
  verdict: string;
  evidence_id: string;
  reason: string;
  advice: string;
  created_at: string;
}

export interface CoreEvent {
  seq: number;
  ts: string;
  run_id: string;
  type: string;
  payload: Record<string, unknown>;
}

export interface ConversationRecord {
  id: number;
  title: string;
  created_at: string;
  updated_at: string;
  last_message?: string;
  run_count?: number;
}

export interface MessageRecord {
  id: number;
  conversation_id: number;
  role: 'user' | 'agent';
  content: string;
  kind: string;
  run_key: string | null;
  created_at: string;
}

export interface ToolCallRecord {
  id: number;
  conversation_id: number;
  message_id: number | null;
  name: string;
  arguments: string;
  result: string;
  status: string;
  created_at: string;
}

interface RunRow {
  key: string;
  target: string;
  profile: string;
  intensity: string;
  rules: string;
  auth_path: string | null;
  status: string;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
  counts: string;
  report_path: string | null;
  html_path: string | null;
  error: string | null;
}

const ZERO_COUNTS: Counts = { confirmed: 0, inconclusive: 0, not_vuln: 0 };

fs.mkdirSync(path.dirname(DB_PATH) || DATA_DIR, { recursive: true });
export const db = new Database(DB_PATH);
db.pragma('journal_mode = WAL');
db.pragma('foreign_keys = ON');

db.exec(`
CREATE TABLE IF NOT EXISTS run (
  key TEXT PRIMARY KEY,
  target TEXT NOT NULL,
  profile TEXT NOT NULL,
  intensity TEXT NOT NULL,
  rules TEXT NOT NULL,
  auth_path TEXT,
  status TEXT NOT NULL,
  created_at TEXT NOT NULL,
  started_at TEXT,
  finished_at TEXT,
  counts TEXT NOT NULL,
  report_path TEXT,
  html_path TEXT,
  error TEXT
);

CREATE TABLE IF NOT EXISTS finding (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  run_key TEXT NOT NULL,
  rule TEXT NOT NULL,
  tier TEXT NOT NULL DEFAULT '',
  title TEXT NOT NULL DEFAULT '',
  severity TEXT NOT NULL DEFAULT 'low',
  verdict TEXT NOT NULL,
  evidence_id TEXT NOT NULL DEFAULT '',
  reason TEXT NOT NULL DEFAULT '',
  advice TEXT NOT NULL DEFAULT '',
  created_at TEXT NOT NULL,
  UNIQUE(run_key, rule)
);

CREATE TABLE IF NOT EXISTS event (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  run_key TEXT NOT NULL,
  seq INTEGER NOT NULL,
  ts TEXT NOT NULL,
  type TEXT NOT NULL,
  payload TEXT NOT NULL,
  UNIQUE(run_key, seq)
);

CREATE INDEX IF NOT EXISTS idx_event_run_seq ON event(run_key, seq);

CREATE TABLE IF NOT EXISTS conversation (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  title TEXT NOT NULL,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS message (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  conversation_id INTEGER NOT NULL,
  role TEXT NOT NULL,
  content TEXT NOT NULL,
  kind TEXT NOT NULL DEFAULT 'text',
  run_key TEXT,
  created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_message_conversation ON message(conversation_id, id);

CREATE TABLE IF NOT EXISTS conversation_run (
  conversation_id INTEGER NOT NULL,
  run_key TEXT NOT NULL,
  created_at TEXT NOT NULL,
  PRIMARY KEY (conversation_id, run_key)
);

CREATE TABLE IF NOT EXISTS tool_call (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  conversation_id INTEGER NOT NULL,
  message_id INTEGER,
  name TEXT NOT NULL,
  arguments TEXT NOT NULL,
  result TEXT NOT NULL,
  status TEXT NOT NULL,
  created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_tool_call_conversation ON tool_call(conversation_id, id);
`);

function parseCounts(raw: string): Counts {
  try {
    return { ...ZERO_COUNTS, ...JSON.parse(raw) } as Counts;
  } catch {
    return { ...ZERO_COUNTS };
  }
}

function rowToRun(row: RunRow): RunRecord {
  let rules: string[] = [];
  try {
    rules = JSON.parse(row.rules);
  } catch {
    rules = [];
  }
  return { ...row, rules, counts: parseCounts(row.counts) };
}

export function createRun(input: {
  key: string;
  target: string;
  profile: string;
  intensity: string;
  rules: string[];
  auth_path?: string | null;
}): RunRecord {
  const now = new Date().toISOString();
  db.prepare(`
    INSERT INTO run (key, target, profile, intensity, rules, auth_path, status, created_at, started_at, counts)
    VALUES (@key, @target, @profile, @intensity, @rules, @auth_path, 'running', @created_at, @created_at, @counts)
  `).run({
    key: input.key,
    target: input.target,
    profile: input.profile,
    intensity: input.intensity,
    rules: JSON.stringify(input.rules),
    auth_path: input.auth_path || null,
    created_at: now,
    counts: JSON.stringify(ZERO_COUNTS),
  });
  return getRun(input.key)!;
}

export function getRun(key: string): RunRecord | null {
  const row = db.prepare('SELECT * FROM run WHERE key = ?').get(key) as RunRow | undefined;
  return row ? rowToRun(row) : null;
}

export function listRuns(limit = 50): RunRecord[] {
  const rows = db.prepare('SELECT * FROM run ORDER BY created_at DESC LIMIT ?').all(limit) as RunRow[];
  return rows.map(rowToRun);
}

export function hasRunningRun(): boolean {
  return Boolean(db.prepare("SELECT 1 FROM run WHERE status = 'running' LIMIT 1").get());
}

export function finishRun(key: string, payload: Record<string, unknown>): void {
  const counts = (payload.counts || ZERO_COUNTS) as Counts;
  db.prepare(`
    UPDATE run SET status = 'done', finished_at = ?, counts = ?, report_path = ?, html_path = ?, error = NULL
    WHERE key = ?
  `).run(
    new Date().toISOString(),
    JSON.stringify({ ...ZERO_COUNTS, ...counts }),
    typeof payload.report === 'string' ? payload.report : null,
    typeof payload.html === 'string' ? payload.html : null,
    key,
  );
}

export function failRun(key: string, message: string): void {
  db.prepare(`
    UPDATE run SET status = 'failed', finished_at = ?, error = ? WHERE key = ? AND status = 'running'
  `).run(new Date().toISOString(), message.slice(0, 2000), key);
}

export function abortRun(key: string): void {
  db.prepare(`
    UPDATE run SET status = 'aborted', finished_at = ?, error = '用户停止' WHERE key = ? AND status = 'running'
  `).run(new Date().toISOString(), key);
}

export function markStaleRuns(): number {
  const result = db.prepare(`
    UPDATE run SET status = 'failed', finished_at = ?, error = 'API 重启，原扫描进程已丢失'
    WHERE status = 'running'
  `).run(new Date().toISOString());
  return result.changes;
}

export function upsertFinding(runKey: string, finding: Record<string, unknown>): void {
  db.prepare(`
    INSERT INTO finding (run_key, rule, tier, title, severity, verdict, evidence_id, reason, advice, created_at)
    VALUES (@run_key, @rule, @tier, @title, @severity, @verdict, @evidence_id, @reason, @advice, @created_at)
    ON CONFLICT(run_key, rule) DO UPDATE SET
      tier = excluded.tier,
      title = excluded.title,
      severity = excluded.severity,
      verdict = excluded.verdict,
      evidence_id = excluded.evidence_id,
      reason = excluded.reason,
      advice = excluded.advice
  `).run({
    run_key: runKey,
    rule: String(finding.rule || ''),
    tier: String(finding.tier || ''),
    title: String(finding.title || ''),
    severity: String(finding.severity || 'low'),
    verdict: String(finding.verdict || 'inconclusive'),
    evidence_id: String(finding.evidence_id || ''),
    reason: String(finding.reason || ''),
    advice: String(finding.advice || ''),
    created_at: new Date().toISOString(),
  });
  recomputeCounts(runKey);
}

export function listFindings(runKey: string): FindingRecord[] {
  const rank: Record<string, number> = { critical: 4, high: 3, medium: 2, low: 1 };
  const rows = db.prepare('SELECT * FROM finding WHERE run_key = ?').all(runKey) as FindingRecord[];
  return rows.sort((a, b) => (rank[b.severity] || 0) - (rank[a.severity] || 0) || a.id - b.id);
}

function recomputeCounts(runKey: string): void {
  const rows = db.prepare('SELECT verdict, COUNT(*) AS n FROM finding WHERE run_key = ? GROUP BY verdict').all(runKey) as Array<{ verdict: string; n: number }>;
  const counts: Counts = { ...ZERO_COUNTS };
  for (const row of rows) {
    if (row.verdict in counts) counts[row.verdict as keyof Counts] = row.n;
  }
  db.prepare('UPDATE run SET counts = ? WHERE key = ?').run(JSON.stringify(counts), runKey);
}

export function appendEvent(runKey: string, event: CoreEvent): boolean {
  const result = db.prepare(`
    INSERT OR IGNORE INTO event (run_key, seq, ts, type, payload) VALUES (?, ?, ?, ?, ?)
  `).run(runKey, event.seq, event.ts || new Date().toISOString(), event.type, JSON.stringify(event.payload || {}));
  return result.changes > 0;
}

export function lastEventSeq(runKey: string): number {
  const row = db.prepare('SELECT COALESCE(MAX(seq), 0) AS seq FROM event WHERE run_key = ?').get(runKey) as { seq: number };
  return Number(row?.seq || 0);
}

export function listEvents(runKey: string, fromSeq = 0): CoreEvent[] {
  const rows = db.prepare('SELECT seq, ts, type, payload FROM event WHERE run_key = ? AND seq > ? ORDER BY seq ASC').all(runKey, fromSeq) as Array<{
    seq: number;
    ts: string;
    type: string;
    payload: string;
  }>;
  return rows.map((row) => ({
    seq: row.seq,
    ts: row.ts,
    run_id: runKey,
    type: row.type,
    payload: JSON.parse(row.payload) as Record<string, unknown>,
  }));
}

export function createConversation(title = '新对话'): ConversationRecord {
  const now = new Date().toISOString();
  const result = db.prepare('INSERT INTO conversation (title, created_at, updated_at) VALUES (?, ?, ?)').run(title, now, now);
  return getConversation(Number(result.lastInsertRowid))!;
}

export function getConversation(id: number): ConversationRecord | null {
  const row = db.prepare('SELECT id, title, created_at, updated_at FROM conversation WHERE id = ?').get(id) as ConversationRecord | undefined;
  return row || null;
}

export function listConversations(limit = 100): ConversationRecord[] {
  return db.prepare(`
    SELECT c.id, c.title, c.created_at, c.updated_at,
      (SELECT content FROM message m WHERE m.conversation_id = c.id ORDER BY m.id DESC LIMIT 1) AS last_message,
      (SELECT COUNT(*) FROM conversation_run cr WHERE cr.conversation_id = c.id) AS run_count
    FROM conversation c
    ORDER BY c.updated_at DESC, c.id DESC
    LIMIT ?
  `).all(limit) as ConversationRecord[];
}

export function setConversationTitle(id: number, title: string): void {
  db.prepare('UPDATE conversation SET title = ?, updated_at = ? WHERE id = ?').run(title.slice(0, 120), new Date().toISOString(), id);
}

export function addMessage(
  conversationId: number,
  role: 'user' | 'agent',
  content: string,
  options: { kind?: string; runKey?: string | null } = {},
): MessageRecord {
  const now = new Date().toISOString();
  const result = db.prepare(`
    INSERT INTO message (conversation_id, role, content, kind, run_key, created_at)
    VALUES (?, ?, ?, ?, ?, ?)
  `).run(conversationId, role, content, options.kind || 'text', options.runKey || null, now);
  db.prepare('UPDATE conversation SET updated_at = ? WHERE id = ?').run(now, conversationId);
  return db.prepare('SELECT * FROM message WHERE id = ?').get(Number(result.lastInsertRowid)) as MessageRecord;
}

export function listMessages(conversationId: number): MessageRecord[] {
  return db.prepare('SELECT * FROM message WHERE conversation_id = ? ORDER BY id ASC').all(conversationId) as MessageRecord[];
}

export function updateMessage(
  messageId: number,
  fields: { content?: string; kind?: string; runKey?: string | null },
): MessageRecord | null {
  const existing = db.prepare('SELECT * FROM message WHERE id = ?').get(messageId) as MessageRecord | undefined;
  if (!existing) return null;
  const now = new Date().toISOString();
  db.prepare('UPDATE message SET content = ?, kind = ?, run_key = ? WHERE id = ?').run(
    fields.content ?? existing.content,
    fields.kind ?? existing.kind,
    fields.runKey === undefined ? existing.run_key : fields.runKey,
    messageId,
  );
  db.prepare('UPDATE conversation SET updated_at = ? WHERE id = ?').run(now, existing.conversation_id);
  return db.prepare('SELECT * FROM message WHERE id = ?').get(messageId) as MessageRecord;
}

export function linkRun(conversationId: number, runKey: string): void {
  db.prepare('INSERT OR IGNORE INTO conversation_run (conversation_id, run_key, created_at) VALUES (?, ?, ?)').run(
    conversationId,
    runKey,
    new Date().toISOString(),
  );
}

export function conversationsForRun(runKey: string): number[] {
  const rows = db.prepare('SELECT conversation_id FROM conversation_run WHERE run_key = ?').all(runKey) as Array<{ conversation_id: number }>;
  return rows.map((row) => row.conversation_id);
}

export function listConversationRuns(conversationId: number): RunRecord[] {
  const rows = db.prepare(`
    SELECT r.* FROM conversation_run cr
    JOIN run r ON r.key = cr.run_key
    WHERE cr.conversation_id = ?
    ORDER BY r.created_at DESC
  `).all(conversationId) as RunRow[];
  return rows.map(rowToRun);
}

export function latestConversationRun(conversationId: number): RunRecord | null {
  return listConversationRuns(conversationId)[0] || null;
}

export function addToolCall(
  conversationId: number,
  messageId: number | null,
  name: string,
  args: Record<string, unknown>,
  result: Record<string, unknown>,
  status: string,
): ToolCallRecord {
  const now = new Date().toISOString();
  const info = db.prepare(`
    INSERT INTO tool_call (conversation_id, message_id, name, arguments, result, status, created_at)
    VALUES (?, ?, ?, ?, ?, ?, ?)
  `).run(conversationId, messageId, name, JSON.stringify(args), JSON.stringify(result), status, now);
  return db.prepare('SELECT * FROM tool_call WHERE id = ?').get(Number(info.lastInsertRowid)) as ToolCallRecord;
}

export function listToolCalls(conversationId: number): ToolCallRecord[] {
  return db.prepare('SELECT * FROM tool_call WHERE conversation_id = ? ORDER BY id ASC').all(conversationId) as ToolCallRecord[];
}
