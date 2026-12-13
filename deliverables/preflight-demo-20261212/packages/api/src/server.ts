import fs from 'node:fs';
import http from 'node:http';
import path from 'node:path';
import Fastify from 'fastify';
import fastifyStatic from '@fastify/static';
import { HOST, PORT, PUBLIC_DIR, PYTHON_BIN, RUNS_ROOT, VERSION } from './config.js';
import * as agent from './agent.js';
import * as store from './db.js';
import { getLLMConfig, getLLMInfo, testLLM } from './llm.js';
import * as runner from './runner.js';
import { RULE_CATALOG } from './rules.js';
import { startRunRequest, type StartRunBody } from './runs-service.js';
import { clearLLMSettings, defaultModel, maskKey, normalizeBaseUrl, readLLMSettings, saveLLMSettings } from './settings.js';
import { ISOLATION_RULES, TOOL_CATALOG } from './tools.js';

class ApiError extends Error {
  constructor(
    public statusCode: number,
    public code: string,
    message: string,
    public details?: unknown,
  ) {
    super(message);
  }
}

function requireRun(key: string): store.RunRecord {
  const run = store.getRun(key);
  if (!run) throw new ApiError(404, 'run_not_found', '找不到这次扫描');
  return run;
}

function evidenceDir(key: string): string {
  return path.join(RUNS_ROOT, key, 'evidence');
}

function assertInsideRunsRoot(filePath: string): string {
  const resolved = path.resolve(filePath);
  const root = path.resolve(RUNS_ROOT) + path.sep;
  if (!resolved.startsWith(root)) throw new ApiError(400, 'invalid_report_path', '报告路径不在 runs 目录内');
  return resolved;
}

function parseConversationId(raw: string): number {
  const id = Number(raw);
  if (!Number.isInteger(id) || id <= 0) throw new ApiError(400, 'invalid_conversation', '对话 ID 不合法');
  return id;
}

function probeUrl(url: string): Promise<boolean> {
  return new Promise((resolve) => {
    const request = http.get(url, { timeout: 900 }, (response) => {
      response.resume();
      resolve((response.statusCode || 500) < 500);
    });
    request.on('timeout', () => {
      request.destroy();
      resolve(false);
    });
    request.on('error', () => resolve(false));
  });
}

function serializeToolCalls(records: store.ToolCallRecord[]): Array<Record<string, unknown>> {
  return records.map((record) => {
    let args: Record<string, unknown> = {};
    let result: Record<string, unknown> = {};
    try {
      args = JSON.parse(record.arguments) as Record<string, unknown>;
    } catch {
      args = {};
    }
    try {
      result = JSON.parse(record.result) as Record<string, unknown>;
    } catch {
      result = {};
    }
    return {
      id: record.id,
      message_id: record.message_id,
      name: record.name,
      arguments: args,
      result,
      status: record.status,
      created_at: record.created_at,
    };
  });
}

function publicLLMSettings(): Record<string, unknown> {
  const stored = readLLMSettings();
  if (stored) {
    return {
      configured: true,
      provider: stored.provider,
      model: stored.model,
      baseUrl: stored.baseUrl,
      key_masked: maskKey(stored.apiKey),
      source: 'settings',
    };
  }
  const info = getLLMInfo();
  if (info.provider !== 'fallback') {
    return {
      configured: true,
      provider: info.provider,
      model: info.model,
      baseUrl: '',
      key_masked: '来自环境变量',
      source: 'env',
    };
  }
  return {
    configured: false,
    provider: 'deepseek',
    model: defaultModel('deepseek'),
    baseUrl: '',
    key_masked: '',
    source: 'none',
  };
}

const app = Fastify({ logger: false, bodyLimit: 1_000_000 });

app.addHook('onRequest', async (request, reply) => {
  reply.header('x-request-id', request.id);
});

app.setErrorHandler((error: unknown, request, reply) => {
  const raw = (error || {}) as { statusCode?: number; code?: string; message?: string; details?: unknown };
  const statusCode = raw.statusCode && raw.statusCode >= 400 ? raw.statusCode : 500;
  const code = raw.code || (statusCode === 500 ? 'internal_error' : 'bad_request');
  const message = statusCode === 500 ? '服务内部错误，请查看 API 控制台日志' : raw.message || '请求失败';
  console.error(`[api] ${request.method} ${request.url} -> ${statusCode}: ${raw.message || 'unknown error'}`);
  reply.code(statusCode).send({
    error: {
      code,
      message,
      details: error instanceof ApiError ? error.details : undefined,
      request_id: request.id,
    },
  });
});

app.setNotFoundHandler((request, reply) => {
  reply.code(404).send({
    error: { code: 'not_found', message: '接口或页面不存在', request_id: request.id },
  });
});

app.get('/api/health', async () => ({
  ok: true,
  version: VERSION,
  python: PYTHON_BIN,
  runs_root: RUNS_ROOT,
  rules: RULE_CATALOG.length,
}));

app.get('/api/rules', async () => ({ items: RULE_CATALOG }));

app.get('/api/conversations', async (request) => {
  const query = request.query as { limit?: string };
  const limit = Math.min(Math.max(Number(query.limit) || 60, 1), 200);
  return { items: store.listConversations(limit) };
});

app.post('/api/conversations', async (_request, reply) => {
  const conversation = store.createConversation();
  return reply.code(201).send({ conversation });
});

app.get('/api/conversations/:id', async (request) => {
  const id = parseConversationId((request.params as { id: string }).id);
  const conversation = store.getConversation(id);
  if (!conversation) throw new ApiError(404, 'conversation_not_found', '找不到这个对话');
  return {
    conversation,
    messages: store.listMessages(id),
    runs: store.listConversationRuns(id),
    tool_calls: serializeToolCalls(store.listToolCalls(id)),
  };
});

app.get('/api/conversations/:id/runs', async (request) => {
  const id = parseConversationId((request.params as { id: string }).id);
  const conversation = store.getConversation(id);
  if (!conversation) throw new ApiError(404, 'conversation_not_found', '找不到这个对话');
  return { items: store.listConversationRuns(id) };
});

app.post('/api/conversations/:id/messages', async (request, reply) => {
  const id = parseConversationId((request.params as { id: string }).id);
  const conversation = store.getConversation(id);
  if (!conversation) throw new ApiError(404, 'conversation_not_found', '找不到这个对话');

  const body = (request.body || {}) as { content?: unknown; acknowledge_authorized?: unknown };
  const content = typeof body.content === 'string' ? body.content.trim() : '';
  if (!content) throw new ApiError(422, 'empty_message', '消息不能为空');
  if (content.length > 4000) throw new ApiError(422, 'message_too_long', '消息太长，请控制在 4000 字以内');

  const userMessage = store.addMessage(id, 'user', content);
  const placeholder = store.addMessage(id, 'agent', '正在执行…', { kind: 'placeholder' });
  let result: Awaited<ReturnType<typeof agent.handleMessage>>;
  try {
    result = await agent.handleMessage(id, content, { acknowledgeAuthorized: body.acknowledge_authorized === true });
  } catch (error) {
    store.updateMessage(placeholder.id, { content: '处理失败，请稍后再试。', kind: 'text', runKey: null });
    throw error;
  }

  const current = store.getConversation(id);
  if (current && current.title === '新对话') {
    const title = content.replace(/\s+/g, ' ').slice(0, 40) || '新对话';
    store.setConversationTitle(id, title);
  }

  const agentMessage =
    store.updateMessage(placeholder.id, {
      content: result.text,
      kind: result.kind || 'text',
      runKey: result.runKey || null,
    }) || placeholder;
  for (const call of result.toolCalls) {
    store.addToolCall(id, agentMessage.id, call.name, call.arguments, {
      status: call.status,
      summary: call.summary,
      data: call.data,
    }, call.status);
  }
  const run = result.runKey ? store.getRun(result.runKey) : null;
  return reply.code(201).send({
    user_message: userMessage,
    agent_message: agentMessage,
    tool_calls: serializeToolCalls(store.listToolCalls(id).filter((record) => record.message_id === agentMessage.id)),
    provider: result.provider,
    run,
    conversation: store.getConversation(id),
  });
});

app.get('/api/lab/status', async () => {
  const url = process.env.PREFLIGHT_LAB_URL || 'http://127.0.0.1:8000';
  return { url, up: await probeUrl(url) };
});

app.get('/api/agent/info', async () => ({
  ...getLLMInfo(),
  tools: TOOL_CATALOG,
  isolation: ISOLATION_RULES,
}));

app.get('/api/settings/llm', async () => publicLLMSettings());

app.put('/api/settings/llm', async (request) => {
  const body = (request.body || {}) as Record<string, unknown>;
  if (body.clear === true) {
    clearLLMSettings();
    return publicLLMSettings();
  }
  try {
    saveLLMSettings({
      provider: body.provider,
      apiKey: body.apiKey,
      baseUrl: body.baseUrl,
      model: body.model,
    });
  } catch (error) {
    throw new ApiError(422, 'invalid_llm_settings', error instanceof Error ? error.message : String(error));
  }
  return publicLLMSettings();
});

app.post('/api/settings/llm/test', async (request) => {
  const body = (request.body || {}) as Record<string, unknown>;
  const current = readLLMSettings() || getLLMConfig();
  const provider: 'deepseek' | 'openai' =
    body.provider === 'openai' || (body.provider !== 'deepseek' && current?.provider === 'openai') ? 'openai' : 'deepseek';
  const apiKey =
    typeof body.apiKey === 'string' && body.apiKey.trim()
      ? body.apiKey.trim()
      : current?.apiKey || '';
  if (!apiKey) throw new ApiError(422, 'missing_api_key', '请填写 API Key');
  let baseUrl: string;
  try {
    baseUrl =
      typeof body.baseUrl === 'string' && body.baseUrl.trim()
        ? normalizeBaseUrl(body.baseUrl, provider)
        : current && current.provider === provider
          ? current.baseUrl
          : normalizeBaseUrl('', provider);
  } catch (error) {
    throw new ApiError(422, 'invalid_llm_settings', error instanceof Error ? error.message : String(error));
  }
  const model =
    typeof body.model === 'string' && body.model.trim()
      ? body.model.trim()
      : current && current.provider === provider
        ? current.model
        : defaultModel(provider);
  try {
    const message = await testLLM({ provider, apiKey, baseUrl, model });
    return { ok: true, message: message.slice(0, 200) };
  } catch (error) {
    const detail = error instanceof Error ? error.message : String(error);
    const message = detail.startsWith('LLM') ? detail : `连接失败：${detail}`;
    throw new ApiError(400, 'llm_test_failed', message.slice(0, 500));
  }
});

app.post('/api/runs', async (request, reply) => {
  const run = startRunRequest((request.body || {}) as StartRunBody);
  console.log(`[api] run ${run.key} started: ${run.target} (${run.rules.length} rules)`);
  return reply.code(201).send({ run });
});

app.get('/api/runs', async (request) => {
  const query = request.query as { limit?: string };
  const limit = Math.min(Math.max(Number(query.limit) || 50, 1), 200);
  return { items: store.listRuns(limit) };
});

app.get('/api/runs/:key', async (request) => {
  const { key } = request.params as { key: string };
  const run = requireRun(key);
  return { run, findings: store.listFindings(key) };
});

app.get('/api/runs/:key/findings', async (request) => {
  const { key } = request.params as { key: string };
  requireRun(key);
  return { items: store.listFindings(key) };
});

app.get('/api/runs/:key/events', async (request, reply) => {
  const { key } = request.params as { key: string };
  requireRun(key);
  const accept = String(request.headers.accept || '');
  if (!accept.includes('text/event-stream')) {
    const query = request.query as { from?: string };
    const from = Number(query.from) || 0;
    return { items: store.listEvents(key, from), last_seq: store.lastEventSeq(key) };
  }

  reply.hijack();
  const res = reply.raw;
  res.writeHead(200, {
    'Content-Type': 'text/event-stream; charset=utf-8',
    'Cache-Control': 'no-cache, no-transform',
    Connection: 'keep-alive',
    'X-Accel-Buffering': 'no',
  });

  let closed = false;
  let heartbeat: NodeJS.Timeout | null = null;
  let unsubscribe: (() => void) | null = null;

  function end(): void {
    if (closed) return;
    closed = true;
    if (heartbeat) clearInterval(heartbeat);
    if (unsubscribe) unsubscribe();
    res.end();
  }

  function writeEvent(event: store.CoreEvent): void {
    if (closed) return;
    res.write(`id: ${event.seq}\ndata: ${JSON.stringify(event)}\n\n`);
  }

  const rawLastId = request.headers['last-event-id'];
  const headerLastId = Number(Array.isArray(rawLastId) ? rawLastId[0] : rawLastId) || 0;
  const query = request.query as { from?: string };
  const lastId = Math.max(headerLastId, Number(query.from) || 0);

  unsubscribe = runner.subscribe(key, (event) => {
    writeEvent(event);
    if (['done', 'run.failed', 'run.aborted'].includes(event.type)) {
      setTimeout(end, 120);
    }
  });

  for (const event of store.listEvents(key, lastId)) writeEvent(event);

  const current = store.getRun(key);
  if (!current || current.status !== 'running') {
    setTimeout(end, 120);
  } else {
    heartbeat = setInterval(() => {
      if (!closed) res.write(': heartbeat\n\n');
    }, 15000);
  }

  request.raw.on('close', end);
});

app.get('/api/runs/:key/evidence', async (request) => {
  const { key } = request.params as { key: string };
  requireRun(key);
  const dir = evidenceDir(key);
  const items: Array<Record<string, unknown>> = [];
  if (fs.existsSync(dir)) {
    for (const file of fs.readdirSync(dir).filter((name) => name.endsWith('.json')).sort()) {
      try {
        const raw = JSON.parse(fs.readFileSync(path.join(dir, file), 'utf8')) as Record<string, unknown>;
        items.push({
          id: raw.id,
          kind: raw.kind,
          label: raw.label,
          method: raw.method,
          url: raw.url,
          status: raw.status,
          bytes: raw.bytes,
          content_type: raw.content_type,
          body_sha256: raw.body_sha256,
          ts: raw.ts,
        });
      } catch {
        // 跳过损坏的证据文件，不影响其余列表
      }
    }
  }
  items.sort((a, b) => String(a.id).localeCompare(String(b.id)));
  return { items };
});

app.get('/api/runs/:key/evidence/:eid', async (request) => {
  const { key, eid } = request.params as { key: string; eid: string };
  requireRun(key);
  if (!/^[A-Za-z0-9._-]+$/.test(eid)) throw new ApiError(400, 'invalid_evidence_id', '证据 ID 不合法');
  const file = path.join(evidenceDir(key), `${eid}.json`);
  if (!fs.existsSync(file)) throw new ApiError(404, 'evidence_not_found', '找不到这条证据');
  return JSON.parse(fs.readFileSync(file, 'utf8'));
});

app.get('/api/runs/:key/coverage', async (request) => {
  const { key } = request.params as { key: string };
  requireRun(key);
  const file = assertInsideRunsRoot(path.join(RUNS_ROOT, key, 'coverage.json'));
  if (!fs.existsSync(file)) throw new ApiError(404, 'coverage_not_ready', '覆盖账本还没生成');
  return JSON.parse(fs.readFileSync(file, 'utf8'));
});

app.get('/api/runs/:key/report', async (request, reply) => {
  const { key } = request.params as { key: string };
  const run = requireRun(key);
  const query = request.query as { format?: string };
  const format = query.format || 'html';
  if (format === 'json') {
    return { run, findings: store.listFindings(key) };
  }
  const filePath = format === 'md' ? run.report_path : run.html_path;
  if (!filePath || !fs.existsSync(filePath)) {
    throw new ApiError(404, 'report_not_ready', '报告还没生成，请等扫描完成');
  }
  const safePath = assertInsideRunsRoot(filePath);
  const body = fs.readFileSync(safePath);
  reply.header('Content-Type', format === 'md' ? 'text/markdown; charset=utf-8' : 'text/html; charset=utf-8');
  return reply.send(body);
});

app.post('/api/runs/:key/stop', async (request) => {
  const { key } = request.params as { key: string };
  const run = requireRun(key);
  if (run.status !== 'running') {
    throw new ApiError(409, 'not_running', `当前状态是 ${run.status}，不能停止`);
  }
  if (!runner.stopRun(key)) {
    store.abortRun(key);
  }
  return { ok: true, status: 'aborting' };
});

await app.register(fastifyStatic, { root: PUBLIC_DIR, prefix: '/' });

const stale = store.markStaleRuns();
if (stale > 0) console.warn(`[api] 已将 ${stale} 个中断的扫描标记为 failed`);

await app.listen({ host: HOST, port: PORT });
console.log(`[api] preflight prototype: http://${HOST}:${PORT}`);
console.log(`[api] runs root: ${RUNS_ROOT}`);
console.log(`[api] rules: ${RULE_CATALOG.length} executable`);

function shutdown(): void {
  runner.shutdown();
  app.close().finally(() => {
    store.db.close();
    process.exit(0);
  });
}

process.on('SIGINT', shutdown);
process.on('SIGTERM', shutdown);
