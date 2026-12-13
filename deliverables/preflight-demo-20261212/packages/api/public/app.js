'use strict';

const dom = {
  app: document.getElementById('app'),
  newChat: document.getElementById('new-chat-btn'),
  search: document.getElementById('conv-search'),
  convList: document.getElementById('conversation-list'),
  settingsBtn: document.getElementById('settings-btn'),
  apiDot: document.getElementById('api-dot'),
  apiText: document.getElementById('api-text'),
  title: document.getElementById('chat-title'),
  subtitle: document.getElementById('chat-subtitle'),
  runStatus: document.getElementById('run-status'),
  reportBtn: document.getElementById('report-btn'),
  contextToggle: document.getElementById('context-toggle'),
  contextPanel: document.getElementById('context-panel'),
  contextClose: document.getElementById('context-close'),
  thread: document.getElementById('thread'),
  input: document.getElementById('composer-input'),
  send: document.getElementById('send-btn'),
  stop: document.getElementById('stop-btn'),
  ctxEnv: document.getElementById('ctx-env'),
  ctxProcesses: document.getElementById('ctx-processes'),
  ctxAgent: document.getElementById('ctx-agent'),
  ctxRules: document.getElementById('ctx-rules'),
  ctxOutput: document.getElementById('ctx-output'),
  ctxWorkflow: document.getElementById('ctx-workflow'),
  wfBadge: document.getElementById('wf-badge'),
  wfTools: document.getElementById('wf-tools'),
  modelChip: document.getElementById('model-chip'),
  modelText: document.getElementById('model-text'),
  modalRoot: document.getElementById('modal-root'),
  toastRoot: document.getElementById('toast-root'),
};

const state = {
  conversations: [],
  currentId: null,
  currentConversation: null,
  messages: [],
  runs: new Map(),
  rules: [],
  health: null,
  lab: null,
  agentInfo: null,
  sending: false,
  scanIntent: false,
  showHistoryGraph: false,
  runLookupStop: null,
  search: '',
  activeRunKey: null,
  expandedRuns: new Set(),
  runEvents: new Map(),
  seenEvents: new Map(),
  streams: new Map(),
  findingsCache: new Map(),
  findingsLoading: new Set(),
  workflowLoading: new Set(),
  workflowFailed: new Set(),
};

const VERDICT_LABEL = { confirmed: '确认成立', inconclusive: '待人工确认', not_vuln: '未发现问题' };
const SEVERITY_LABEL = { critical: '严重', high: '高危', medium: '中危', low: '低危' };
const STATUS_LABEL = { running: '运行中', done: '已完成', failed: '失败', aborted: '已停止' };
const SCAN_INTENT_RE = /(自检|扫描|扫一下|测一下|测试|scan)/i;
const WF_STATUS = {
  pending: '待执行',
  running: '执行中',
  skipped: '已跳过',
  done: '完成',
  confirmed: '确认',
  inconclusive: '待确认',
  not_vuln: '正常',
  failed: '失败',
  aborted: '已停止',
};
const COVERAGE_REASON_LABEL = {
  business_data: '确认匿名可读业务数据',
  auth_denied: '鉴权正常（401/403/跳登录）',
  not_deployed: '路径不存在（与基线一致）',
  public_data: '公开配置/展示数据',
  page_not_api: '返回页面而非接口',
  ambiguous_json: '200 + JSON 但语义不明',
  waf_or_error: '被拦截/限流/异常',
  unstable: '两次响应不一致',
  unreachable: '请求失败或超时',
  not_api_endpoint: '非 API 接口（本目标已有 API 候选）',
  dynamic_path: '路径含变量，暂不探测',
  method_not_get: '非 GET 方法，v1 不探测',
  side_effect_path: '疑似状态变更路径，跳过',
  probe_budget: '超出单次探测预算',
  homepage_unreachable: '首页不可达，未能建面',
};
const WF_RULE_SHORT = {
  'authz.anonymous.access': '匿名接口访问',
  'cors.wildcard.credentialed': 'CORS 过宽',
  'exposure.backup': '目录/备份暴露',
  'exposure.env': '.env 泄露',
  'exposure.git': '.git 暴露',
  'hdr.missing.csp': '缺 CSP',
  'hdr.missing.hsts': '缺 HSTS',
  'secret.error.stacktrace': '错误堆栈',
  'meta.negative.control': '负样本自检',
};
const TOOL_LABELS = {
  scan_target: '启动只读自检',
  stop_scan: '停止扫描',
  get_run_status: '查询运行状态',
  list_findings: '读取结论',
  get_report: '获取报告',
  check_lab: '检查本地靶场',
};

/* ── helpers ─────────────────────────────────────────────── */

function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (value === null || value === undefined || value === false) continue;
    if (key === 'class') node.className = value;
    else if (key === 'text') node.textContent = value;
    else if (key.startsWith('on') && typeof value === 'function') node.addEventListener(key.slice(2), value);
    else node.setAttribute(key, value === true ? '' : String(value));
  }
  for (const child of children.flat(Infinity)) {
    if (child === null || child === undefined || child === false) continue;
    node.append(child.nodeType ? child : document.createTextNode(String(child)));
  }
  return node;
}

function icon(name, cls = 'ico') {
  const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  svg.setAttribute('class', cls);
  const use = document.createElementNS('http://www.w3.org/2000/svg', 'use');
  use.setAttribute('href', `#i-${name}`);
  svg.append(use);
  return svg;
}

function sevBadge(severity) {
  return el('span', { class: `sev sev-${severity || 'low'}`, text: SEVERITY_LABEL[severity] || severity || '低危' });
}

function verdictText(verdict) {
  return el('span', { class: `verdict ${verdict || ''}`, text: VERDICT_LABEL[verdict] || verdict || '' });
}

function formatClock(iso) {
  if (!iso) return '';
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return '';
  return date.toLocaleTimeString('zh-CN', { hour12: false, hour: '2-digit', minute: '2-digit' });
}

function formatWhen(iso) {
  if (!iso) return '';
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return '';
  const now = new Date();
  if (date.toDateString() === now.toDateString()) return formatClock(iso);
  const yesterday = new Date(now);
  yesterday.setDate(now.getDate() - 1);
  if (date.toDateString() === yesterday.toDateString()) return '昨天';
  return `${date.getMonth() + 1}/${date.getDate()}`;
}

function elapsedLabel(iso) {
  if (!iso) return '';
  const start = new Date(iso).getTime();
  if (Number.isNaN(start)) return '';
  const sec = Math.max(0, Math.round((Date.now() - start) / 1000));
  if (sec < 60) return `${sec} 秒`;
  const min = Math.floor(sec / 60);
  return `${min} 分 ${sec % 60} 秒`;
}

function isNearBottom() {
  return dom.thread.scrollHeight - dom.thread.scrollTop - dom.thread.clientHeight < 140;
}

function scrollBottom(force = false) {
  if (force || isNearBottom()) dom.thread.scrollTop = dom.thread.scrollHeight;
}

function extractUrl(text) {
  const match = text.match(/https?:\/\/[^\s<>"'`，。；;、]+/i);
  return match ? match[0].replace(/[)\]}>.,;:!?，。；：！？]+$/g, '') : null;
}

function parseHashId() {
  const match = location.hash.match(/^#\/c\/(\d+)$/);
  return match ? Number(match[1]) : null;
}

function groupToolCalls(calls) {
  const map = new Map();
  for (const call of calls || []) {
    if (call.message_id === null || call.message_id === undefined) continue;
    const list = map.get(call.message_id) || [];
    list.push(call);
    map.set(call.message_id, list);
  }
  return map;
}

function setHashForConversation(id) {
  const next = `#/c/${id}`;
  if (location.hash !== next) history.replaceState(null, '', `${location.pathname}${location.search}${next}`);
}

async function api(path, options = {}) {
  const headers = { ...(options.headers || {}) };
  if (options.body) headers['Content-Type'] = 'application/json';
  const response = await fetch(path, { ...options, headers });
  const contentType = response.headers.get('content-type') || '';
  const payload = contentType.includes('application/json') ? await response.json() : await response.text();
  if (!response.ok) {
    const message = payload && payload.error ? payload.error.message : `请求失败（${response.status}）`;
    const error = new Error(message);
    error.status = response.status;
    error.code = payload && payload.error ? payload.error.code : '';
    throw error;
  }
  return payload;
}

function toast(text, bad = false) {
  const node = el('div', { class: `toast${bad ? ' bad' : ''}`, text });
  dom.toastRoot.append(node);
  requestAnimationFrame(() => node.classList.add('show'));
  setTimeout(() => {
    node.classList.remove('show');
    setTimeout(() => node.remove(), 220);
  }, 2800);
}

function runListForCurrent() {
  return [...state.runs.values()].sort((a, b) => String(b.created_at).localeCompare(String(a.created_at)));
}

function currentRunningRun() {
  return runListForCurrent().find((run) => run.status === 'running') || null;
}

function latestDoneRun() {
  return runListForCurrent().find((run) => run.status === 'done') || null;
}

function runMetaText(run) {
  if (!run) return '';
  if (run.status === 'running') {
    return `已运行 ${elapsedLabel(run.started_at || run.created_at)} · 确认 ${run.counts.confirmed} · 待确认 ${run.counts.inconclusive}`;
  }
  if (run.status === 'failed') return '执行失败';
  return `确认 ${run.counts.confirmed} · 待确认 ${run.counts.inconclusive} · 正常 ${run.counts.not_vuln}`;
}

function updateRunCardMeta(runKey) {
  const card = dom.thread.querySelector(`[data-run-block="${runKey}"]`);
  const run = state.runs.get(runKey);
  if (!card || !run) return;
  const meta = card.querySelector('.run-meta');
  if (meta) meta.textContent = runMetaText(run);
  if (run.status !== 'running') {
    const stateNode = card.querySelector('.run-state');
    if (stateNode) stateNode.replaceWith(runStateNode(run));
  }
}

function runStateNode(run) {
  if (run.status === 'running') {
    const node = el('span', { class: 'run-state running' }, el('span', { class: 'spinner' }), ' 正在执行');
    return node;
  }
  const mapping = {
    done: ['check', 'done', '执行完成'],
    failed: ['alert', 'failed', '执行失败'],
    aborted: ['stop', 'aborted', '已停止'],
  };
  const [iconName, cls, text] = mapping[run.status] || ['clock', '', STATUS_LABEL[run.status] || run.status];
  return el('span', { class: `run-state ${cls}` }, icon(iconName), text);
}

function openReport(runKey) {
  const url = `/api/runs/${encodeURIComponent(runKey)}/report?format=html`;
  const win = window.open(url, '_blank');
  if (!win) toast('浏览器拦截了新窗口，请用右侧「产出」里的报告链接', true);
}

/* ── boot ────────────────────────────────────────────────── */

async function init() {
  bindEvents();
  await Promise.allSettled([loadHealth(), loadLab(), loadRules(), loadAgentInfo()]);
  await loadConversations();
  const id = parseHashId();
  if (id) await openConversation(id, { updateHash: false });
  else if (state.conversations.length > 0) await openConversation(state.conversations[0].id, { updateHash: false });
  else showWelcome();
  updateHeader();
  updateContext();
  updateComposerState();
  setInterval(loadHealth, 30000);
  setInterval(loadLab, 30000);
  dom.input.focus();
}

function bindEvents() {
  dom.newChat.addEventListener('click', () => newChat());
  dom.search.addEventListener('input', () => {
    state.search = dom.search.value.trim();
    renderSidebar();
  });
  dom.contextToggle.addEventListener('click', () => {
    if (window.innerWidth > 1180) dom.app.classList.toggle('context-hidden');
    else dom.app.classList.toggle('context-open');
  });
  dom.contextClose.addEventListener('click', () => dom.app.classList.remove('context-open'));
  dom.settingsBtn.addEventListener('click', showSettings);
  dom.modelChip.addEventListener('click', showSettings);
  dom.wfTools.addEventListener('click', () => dom.ctxAgent.scrollIntoView({ behavior: 'smooth', block: 'start' }));
  dom.reportBtn.addEventListener('click', () => {
    const run = latestDoneRun();
    if (run) openReport(run.key);
  });
  dom.send.addEventListener('click', () => sendMessage());
  dom.stop.addEventListener('click', () => sendMessage('停止'));
  dom.input.addEventListener('input', () => {
    autoResize();
    updateComposerState();
  });
  dom.input.addEventListener('keydown', (event) => {
    if (event.key === 'Enter' && !event.shiftKey && !event.isComposing) {
      event.preventDefault();
      sendMessage();
    }
  });
  window.addEventListener('hashchange', handleRoute);
  document.addEventListener('keydown', (event) => {
    if (event.key === 'Escape') {
      dom.app.classList.remove('context-open');
      const modal = dom.modalRoot.querySelector('.modal');
      if (modal) modal.remove();
    }
    if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'k') {
      event.preventDefault();
      dom.search.focus();
    }
  });
}

async function handleRoute() {
  const id = parseHashId();
  if (id && id !== state.currentId) await openConversation(id, { updateHash: false });
  else if (!id) showWelcome();
}

async function loadHealth() {
  try {
    state.health = await api('/api/health');
    dom.apiDot.className = 'dot on';
    dom.apiText.textContent = `API · ${state.health.rules} 条规则`;
  } catch {
    state.health = null;
    dom.apiDot.className = 'dot off';
    dom.apiText.textContent = 'API 未连接';
  }
  updateContext();
}

async function loadLab() {
  try {
    state.lab = await api('/api/lab/status');
  } catch {
    state.lab = null;
  }
  updateContext();
}

async function loadRules() {
  try {
    const data = await api('/api/rules');
    state.rules = data.items || [];
  } catch {
    state.rules = [];
  }
  updateContext();
}

async function loadAgentInfo() {
  try {
    state.agentInfo = await api('/api/agent/info');
  } catch {
    state.agentInfo = null;
  }
  updateModelChip();
  updateContext();
}

function updateModelChip() {
  if (!dom.modelText) return;
  const info = state.agentInfo;
  if (!info) {
    dom.modelText.textContent = '加载中…';
    dom.modelChip.title = '';
    return;
  }
  if (info.provider === 'fallback') {
    dom.modelText.textContent = '规则 fallback · 配置模型';
  } else {
    dom.modelText.textContent = `${providerLabel(info)} · tool calling`;
  }
  dom.modelChip.title = `配置模型 API · 当前 ${providerLabel(info)} / ${info.model}`;
  if (dom.wfTools && info.tools) dom.wfTools.textContent = `${info.tools.length} 工具 · 白名单`;
}

function providerLabel(info) {
  if (!info) return '加载中';
  if (info.baseUrl && /(^|\/\/)(127\.0\.0\.1|localhost):3425(\/|$)/.test(info.baseUrl)) return 'Magpie';
  if (info.provider === 'fallback') return '规则 fallback';
  return info.provider;
}

async function loadConversations() {
  try {
    const data = await api('/api/conversations?limit=80');
    state.conversations = data.items || [];
    renderSidebar();
  } catch (error) {
    console.warn('load conversations failed', error);
  }
}

/* ── conversation routing ───────────────────────────────── */

function closeStreams() {
  for (const source of state.streams.values()) {
    try { source.close(); } catch { /* ignore */ }
  }
  state.streams.clear();
}

function newChat() {
  closeStreams();
  state.currentId = null;
  state.currentConversation = null;
  state.messages = [];
  state.runs.clear();
  state.activeRunKey = null;
  state.scanIntent = false;
  state.showHistoryGraph = false;
  if (location.hash) history.replaceState(null, '', `${location.pathname}${location.search}`);
  showWelcome();
  dom.input.focus();
}

function showWelcome() {
  state.currentId = null;
  state.currentConversation = null;
  state.messages = [];
  state.runs.clear();
  state.activeRunKey = null;
  state.scanIntent = false;
  state.showHistoryGraph = false;
  renderSidebar();
  updateHeader();
  renderThread({ forceBottom: true });
  updateContext();
  updateComposerState();
}

async function ensureConversation() {
  if (state.currentId) return state.currentId;
  const data = await api('/api/conversations', { method: 'POST' });
  state.currentId = data.conversation.id;
  state.currentConversation = data.conversation;
  setHashForConversation(state.currentId);
  return state.currentId;
}

async function openConversation(id, options = {}) {
  if (!id) return;
  closeStreams();
  state.currentId = id;
  state.activeRunKey = null;
  state.scanIntent = false;
  state.showHistoryGraph = false;
  try {
    const data = await api(`/api/conversations/${id}`);
    state.currentConversation = data.conversation;
    const callsByMessage = groupToolCalls(data.tool_calls);
    state.messages = (data.messages || []).map((message) => ({
      ...message,
      tool_calls: callsByMessage.get(message.id) || [],
    }));
    state.runs.clear();
    for (const run of data.runs || []) state.runs.set(run.key, run);
    const latestRun = (data.runs || [])[0];
    if (latestRun) state.expandedRuns.add(latestRun.key);
    const running = currentRunningRun();
    if (running) {
      state.activeRunKey = running.key;
      state.expandedRuns.add(running.key);
    }
    if (options.updateHash !== false) setHashForConversation(id);
    renderSidebar();
    updateHeader();
    renderThread({ forceBottom: true });
    updateContext();
    updateComposerState();
    if (running) subscribeRun(running);
  } catch (error) {
    toast(error.message, true);
    newChat();
  }
}

async function refreshConversation() {
  if (!state.currentId) return;
  const id = state.currentId;
  try {
    const data = await api(`/api/conversations/${id}`);
    if (state.currentId !== id) return;
    state.currentConversation = data.conversation;
    const callsByMessage = groupToolCalls(data.tool_calls);
    state.messages = (data.messages || []).map((message) => ({
      ...message,
      tool_calls: callsByMessage.get(message.id) || [],
    }));
    state.runs.clear();
    for (const run of data.runs || []) state.runs.set(run.key, run);
    const running = currentRunningRun();
    state.activeRunKey = running?.key || (state.activeRunKey && state.runs.has(state.activeRunKey) ? state.activeRunKey : null);
    renderSidebar();
    updateHeader();
    renderThread();
    updateContext();
    updateComposerState();
  } catch (error) {
    console.warn('refresh conversation failed', error);
  }
}

/* ── sidebar ────────────────────────────────────────────── */

function renderSidebar() {
  dom.convList.replaceChildren();
  const query = state.search.toLowerCase();
  const items = state.conversations.filter((conversation) => {
    if (!query) return true;
    return `${conversation.title || ''} ${conversation.last_message || ''}`.toLowerCase().includes(query);
  });
  if (items.length === 0) {
    dom.convList.append(
      el('div', { class: 'conv-empty', text: query ? '没有匹配的对话' : '还没有对话，点上方「新对话」开始。' }),
    );
    return;
  }
  for (const conversation of items) {
    const active = conversation.id === state.currentId;
    const item = el('button', {
      class: `conv-item${active ? ' active' : ''}`,
      type: 'button',
      onclick: () => openConversation(conversation.id),
    });
    item.append(
      el('div', { class: 'conv-title' }, icon('chat'), el('span', { text: conversation.title || '新对话' })),
      el('div', { class: 'conv-snippet', text: (conversation.last_message || '还没有消息').replace(/\s+/g, ' ').slice(0, 60) }),
      el(
        'div',
        { class: 'conv-meta' },
        el('span', { text: formatWhen(conversation.updated_at) }),
        conversation.run_count ? el('span', { class: 'run-count', text: `${conversation.run_count} 次运行` }) : null,
      ),
    );
    dom.convList.append(item);
  }
}

/* ── header / composer state ────────────────────────────── */

function updateHeader() {
  const conversation = state.currentConversation;
  const runs = runListForCurrent();
  const running = currentRunningRun();
  const latest = runs[0] || null;
  const done = latestDoneRun();

  dom.title.textContent = conversation?.title || '新对话';
  if (running) dom.subtitle.textContent = `正在检查 ${running.target}`;
  else if (latest) dom.subtitle.textContent = `最近一次：${STATUS_LABEL[latest.status] || latest.status} · ${latest.target}`;
  else dom.subtitle.textContent = '输入目标，跑一次只读自检';

  const display = running || latest;
  if (display) {
    dom.runStatus.classList.remove('hidden', 'done', 'failed', 'aborted');
    if (display.status === 'done') dom.runStatus.classList.add('done');
    else if (display.status === 'failed') dom.runStatus.classList.add('failed');
    else if (display.status === 'aborted') dom.runStatus.classList.add('aborted');
    dom.runStatus.textContent = STATUS_LABEL[display.status] || display.status;
  } else {
    dom.runStatus.classList.add('hidden');
  }

  dom.reportBtn.classList.toggle('hidden', !done);
}

function updateComposerState() {
  dom.send.disabled = state.sending || !dom.input.value.trim();
  const running = currentRunningRun();
  dom.stop.classList.toggle('hidden', !running);
  updateHeader();
}


function autoResize() {
  dom.input.style.height = 'auto';
  dom.input.style.height = `${Math.min(dom.input.scrollHeight, 220)}px`;
}

/* ── thread rendering ───────────────────────────────────── */

function renderThread(options = {}) {
  const near = isNearBottom();
  const previousTop = dom.thread.scrollTop;
  dom.thread.replaceChildren();
  const inner = el('div', { class: 'thread-inner' });

  if (state.messages.length === 0 && !state.sending) {
    inner.append(welcomeNode());
  } else {
    for (const message of state.messages) {
      if (message.role === 'user') inner.append(userMessageNode(message));
      else inner.append(agentMessageNode(message));
    }
  }
  if (state.sending) inner.append(typingNode());
  dom.thread.append(inner);

  if (options.forceBottom || near) scrollBottom(true);
  else dom.thread.scrollTop = previousTop;

  const running = currentRunningRun();
  if (running) subscribeRun(running);
}

function welcomeNode() {
  const suggestions = [
    {
      iconName: 'shield',
      title: '对本地靶场做一次只读自检',
      desc: 'http://127.0.0.1:8000 · 内置合成漏洞',
      onClick: () => sendMessage('对 http://127.0.0.1:8000 做一次只读自检'),
    },
    {
      iconName: 'spark',
      title: '你能做什么？',
      desc: '看看 agent 现在能跑哪些规则',
      onClick: () => sendMessage('你能做什么？'),
    },
    {
      iconName: 'file',
      title: '查看最近报告',
      desc: '汇总当前对话最近一次运行',
      onClick: () => sendMessage('查看最近报告'),
    },
    {
      iconName: 'terminal',
      title: '测一个公网只读目标',
      desc: '公开只读目标 · 自测模式',
      onClick: () => {
        dom.input.value = '对 https://example.com 做一次只读自检';
        autoResize();
        updateComposerState();
        dom.input.focus();
      },
    },
  ];

  const node = el(
    'div',
    { class: 'welcome' },
    el('div', { class: 'welcome-mark', text: 'P' }),
    el('h1', { text: '输入目标开始自检' }),
    el('p', { text: '只读扫描，不写目标数据。工具调用、证据和结论都留在这条对话里。' }),
    el(
      'div',
      { class: 'suggestions' },
      ...suggestions.map((item) =>
        el(
          'button',
          { class: 'suggestion', type: 'button', onclick: item.onClick },
          el('strong', {}, icon(item.iconName), item.title),
          el('span', { text: item.desc }),
        ),
      ),
    ),
  );
  return node;
}

function userMessageNode(message) {
  return el(
    'div',
    { class: 'msg msg-user' },
    el('div', { class: 'msg-user-label' }, icon('arrow-up'), '你'),
    el('div', { class: 'msg-user-text', text: message.content }),
  );
}

function agentMessageNode(message) {
  const main = el(
    'div',
    { class: 'msg-main' },
    el(
      'div',
      { class: 'msg-meta' },
      el('span', { class: 'msg-name', text: 'preflight agent' }),
      el('span', { class: 'msg-chip', text: 'tool calling · 只读' }),
      el('span', { class: 'msg-time', text: formatClock(message.created_at) }),
    ),
  );
  if (message.tool_calls && message.tool_calls.length > 0) main.append(toolCallsBlock(message.tool_calls));
  main.append(el('div', { class: 'msg-text', text: message.content }));

  if (message.run_key && message.kind === 'run_start') {
    const run = state.runs.get(message.run_key);
    if (run) main.append(runCard(run));
  }
  if (message.run_key && message.kind === 'report') {
    const run = state.runs.get(message.run_key);
    if (run) main.append(reportCard(run));
  }

  return el('div', { class: 'msg msg-agent' }, el('div', { class: 'msg-avatar', text: 'P' }), main);
}

function toolCallsBlock(calls) {
  const wrap = el('div', { class: 'tool-calls' });
  for (const call of calls) {
    const summary = call.result?.summary || call.summary || '';
    const status = call.status || call.result?.status || 'ok';
    wrap.append(
      el(
        'div',
        { class: 'tool-call' },
        icon('terminal'),
        el(
          'div',
          { class: 'tool-call-main' },
          el(
            'div',
            { class: 'tool-call-title' },
            TOOL_LABELS[call.name] || call.name,
            el('span', { class: 'agent-tool-code', text: call.name }),
          ),
          summary ? el('div', { class: 'tool-call-summary', text: summary }) : null,
        ),
        el('span', { class: `tool-call-status ${status === 'ok' ? 'ok' : 'error'}`, text: status === 'ok' ? '完成' : '失败' }),
      ),
    );
  }
  return wrap;
}

function typingNode() {
  return el(
    'div',
    { class: 'msg msg-agent' },
    el('div', { class: 'msg-avatar', text: 'P' }),
    el(
      'div',
      { class: 'msg-main' },
      el(
        'div',
        { class: 'agent-typing' },
        el('span', { class: 'typing-dots' }, el('i'), el('i'), el('i')),
        'agent 正在处理…',
      ),
    ),
  );
}

/* ── run card / activity ────────────────────────────────── */

function runCard(run) {
  const expanded = state.expandedRuns.has(run.key);
  const card = el('div', { class: 'run-card', 'data-run-block': run.key });
  const head = el(
    'div',
    { class: `run-head${expanded ? '' : ' clickable'}` },
    runStateNode(run),
    el('span', { class: 'run-target', text: run.target }),
    el('span', { class: 'run-spacer' }),
    el('span', { class: 'run-meta', text: runMetaText(run) }),
    runActions(run),
  );
  head.addEventListener('click', (event) => {
    if (event.target.closest('button, a')) return;
    toggleRun(run.key);
  });
  const body = el('div', { class: `run-body${expanded ? '' : ' collapsed'}`, 'data-run-body': run.key });
  card.append(head, body);
  if (expanded) {
    renderRunEvents(run.key, body);
    if (!state.runEvents.has(run.key)) loadRunEvents(run.key);
  }
  return card;
}

function runActions(run) {
  const actions = el('div', { class: 'run-actions' });
  if (run.status === 'running') {
    actions.append(
      el('button', { class: 'mini-btn', type: 'button', text: '停止', onclick: (event) => { event.stopPropagation(); sendMessage('停止'); } }),
    );
  }
  if (run.status === 'done') {
    actions.append(
      el('button', { class: 'mini-btn', type: 'button', text: '报告', onclick: (event) => { event.stopPropagation(); openReport(run.key); } }),
    );
  }
  return actions;
}

function toggleRun(runKey) {
  const card = dom.thread.querySelector(`[data-run-block="${runKey}"]`);
  if (!card) return;
  const body = card.querySelector(`[data-run-body="${runKey}"]`);
  const collapsed = body.classList.contains('collapsed');
  if (collapsed) {
    body.classList.remove('collapsed');
    state.expandedRuns.add(runKey);
    renderRunEvents(runKey, body);
    if (!state.runEvents.has(runKey)) loadRunEvents(runKey);
  } else {
    body.classList.add('collapsed');
    state.expandedRuns.delete(runKey);
  }
}

function renderRunEvents(runKey, body) {
  body.replaceChildren();
  const events = state.runEvents.get(runKey) || [];
  const hasPlan = events.some((event) => event.type === 'plan.created');
  const filtered = events.filter((event) => {
    if (!shouldShowActivity(event)) return false;
    if (hasPlan && (event.type === 'finding' || event.type === 'finding.created')) return false;
    return true;
  });
  if (filtered.length === 0) {
    const run = state.runs.get(runKey);
    body.append(
      el(
        'div',
        { class: 'ctx-empty' },
        run && run.status === 'running' ? '等待 agent 执行…' : '还没有执行记录。',
      ),
    );
    return;
  }
  for (const event of filtered) body.append(activityRow(event, runKey));
}

function shouldShowActivity(event) {
  if (event.type === 'run.started') return true;
  if (event.type === 'plan.created') return true;
  if (event.type === 'stage.done' && event.payload?.stage === 'baseline') return true;
  if (event.type === 'surface.done') return true;
  if (event.type === 'probe.verdict') return true;
  if (event.type === 'coverage.updated') return true;
  if (event.type === 'report.ready') return true;
  if (event.type === 'finding' || event.type === 'finding.created') return true;
  if (event.type === 'done' || event.type === 'run.failed' || event.type === 'run.aborted') return true;
  return false;
}

function shortPathLabel(path, max = 18) {
  const clean = String(path || '').split('?')[0];
  if (clean.length <= max) return clean;
  return `…${clean.slice(-(max - 1))}`;
}

function planStepsNode(steps) {
  return el(
    'ol',
    { class: 'plan-steps' },
    ...(steps || []).map((step) =>
      el('li', {}, el('strong', { text: step.title || step.id }), el('span', { text: step.detail || '' })),
    ),
  );
}

function endpointsBlock(endpoints) {
  const list = el('div', { class: 'ep-list' });
  for (const endpoint of endpoints.slice(0, 12)) {
    list.append(
      el(
        'div',
        { class: 'ep-row' },
        el('code', { text: endpoint.path }),
        el('span', { class: 'ep-src', text: (endpoint.sources || [endpoint.source || '']).join(' / ') }),
      ),
    );
  }
  if (endpoints.length > 12) {
    list.append(el('div', { class: 'ep-more', text: `其余 ${endpoints.length - 12} 个见覆盖账本` }));
  }
  return list;
}

function coverageBlock(items) {
  const pending = (items || []).filter((item) => item.status !== 'tested');
  if (pending.length === 0) return null;
  const rows = pending.map((item) =>
    el(
      'div',
      { class: 'cov-row' },
      el('code', { text: item.path }),
      el('span', { text: COVERAGE_REASON_LABEL[item.reason] || item.reason || item.status }),
    ),
  );
  return el('details', { class: 'cov-details' }, el('summary', { text: `查看 ${pending.length} 个未探测/缺失项` }), ...rows);
}

function activityRow(event, runKey) {
  const payload = event.payload || {};
  let title = '';
  let sub = '';
  let iconName = 'clock';
  let iconClass = 'info';
  let extra = null;
  const attrs = {};

  if (event.type === 'run.started') {
    title = payload.mode === 'vertical' ? '开始建面与匿名验证' : '开始执行';
    sub = payload.target || '';
    iconName = 'spark';
    iconClass = 'info';
  } else if (event.type === 'plan.created') {
    title = '执行计划';
    sub = (payload.steps || []).length ? `${payload.steps.length} 步 · ${payload.note || ''}` : '';
    iconName = 'spark';
    iconClass = 'info';
    extra = planStepsNode(payload.steps);
    attrs['data-focus'] = 'plan';
  } else if (event.type === 'stage.done' && payload.stage === 'baseline') {
    const baseline = payload.baseline || {};
    title = '对照基准已建立';
    sub = `状态码 ${baseline.status ?? '?'} · ${baseline.bytes ?? '?'} 字节 · ${baseline.templates ?? 0} 个模板`;
    iconName = 'check';
    iconClass = 'ok';
  } else if (event.type === 'surface.done') {
    const endpoints = (state.runEvents.get(runKey) || [])
      .filter((item) => item.type === 'surface.node')
      .map((item) => item.payload.endpoint);
    const bySource = Object.entries(payload.by_source || {})
      .map(([name, count]) => `${name} ${count}`)
      .join(' / ');
    title = '建面完成';
    sub = `发现 ${payload.total ?? endpoints.length} 个 endpoint${bySource ? ` · 来源 ${bySource}` : ''}`;
    iconName = 'terminal';
    iconClass = 'ok';
    extra = endpointsBlock(endpoints);
    attrs['data-focus'] = 'surface';
  } else if (event.type === 'probe.verdict') {
    const endpoint = payload.endpoint || {};
    const events = state.runEvents.get(runKey) || [];
    const evidenceEvents = events.filter(
      (item) => item.type === 'probe.evidence' && item.payload.probe_id === payload.probe_id,
    );
    const control = evidenceEvents.find((item) => item.payload.step === 'control')?.payload.evidence;
    const attack = evidenceEvents.find((item) => item.payload.step === 'attack')?.payload.evidence;
    title = `匿名访问 ${endpoint.path || payload.probe_id}`;
    sub = payload.reason || '';
    iconName = payload.verdict === 'not_vuln' ? 'check' : 'alert';
    iconClass = payload.verdict === 'confirmed' ? 'bad' : payload.verdict === 'inconclusive' ? 'warn' : 'ok';
    const buttons = [];
    for (const [label, evidence] of [['对照', control], ['重复', attack]]) {
      if (!evidence) continue;
      buttons.push(
        el('button', {
          class: 'mini-btn',
          type: 'button',
          text: `${label} ${evidence.status}`,
          onclick: () => showEvidence(runKey, evidence.id),
        }),
      );
    }
    extra = el('div', { class: 'activity-actions' }, verdictText(payload.verdict), ...buttons);
    attrs['data-probe-id'] = payload.probe_id;
    attrs['data-focus'] = `probe:${payload.probe_id}`;
  } else if (event.type === 'coverage.updated') {
    const summary = payload.summary || {};
    title = '覆盖账本';
    sub = `已测 ${summary.tested ?? 0} · 跳过 ${summary.skipped ?? 0} · 缺失 ${summary.missing ?? 0}`;
    iconName = 'file';
    iconClass = summary.missing ? 'warn' : 'ok';
    extra = coverageBlock(payload.items);
    attrs['data-focus'] = 'coverage';
  } else if (event.type === 'report.ready') {
    title = '报告已生成';
    sub = 'HTML / Markdown 都可以从对话或右侧「产出」打开';
    iconName = 'file';
    iconClass = 'ok';
    extra = el(
      'div',
      { class: 'activity-actions' },
      el('button', { class: 'mini-btn', type: 'button', text: '打开报告', onclick: () => openReport(runKey) }),
    );
    attrs['data-focus'] = 'report';
  } else if (event.type === 'finding' || event.type === 'finding.created') {
    const finding = payload.finding || {};
    title = finding.title || finding.rule || '检查结论';
    sub = finding.reason || '';
    iconName = finding.verdict === 'confirmed' ? 'alert' : finding.verdict === 'inconclusive' ? 'alert' : 'check';
    iconClass = finding.verdict === 'confirmed' ? 'bad' : finding.verdict === 'inconclusive' ? 'warn' : 'ok';
    extra = el(
      'div',
      { class: 'activity-actions' },
      sevBadge(finding.severity),
      verdictText(finding.verdict),
      finding.evidence_id
        ? el('button', {
            class: 'mini-btn',
            type: 'button',
            text: '证据',
            onclick: () => showEvidence(runKey, finding.evidence_id),
          })
        : null,
    );
  } else if (event.type === 'done') {
    const counts = payload.counts || {};
    const coverage = payload.coverage || {};
    title = '执行完成';
    sub = `确认 ${counts.confirmed || 0} · 待确认 ${counts.inconclusive || 0} · 正常 ${counts.not_vuln || 0}`;
    if (coverage.total) sub += ` · 建面 ${coverage.total} · 实测 ${coverage.tested || 0}`;
    iconName = 'check';
    iconClass = 'ok';
  } else if (event.type === 'run.failed') {
    title = '执行失败';
    sub = payload.message || '';
    iconName = 'alert';
    iconClass = 'bad';
  } else if (event.type === 'run.aborted') {
    title = '执行已停止';
    sub = payload.message || '';
    iconName = 'stop';
    iconClass = 'warn';
  } else {
    return el('div');
  }

  const main = el(
    'div',
    {},
    el('div', { class: 'activity-title', text: title }),
    sub ? el('div', { class: 'activity-sub', text: sub }) : null,
    extra,
  );
  return el(
    'div',
    { class: 'activity', ...attrs },
    el('div', { class: `activity-icon ${iconClass}` }, icon(iconName)),
    main,
    el('div', { class: 'activity-time', text: formatClock(event.ts) }),
  );
}

function reportCard(run) {
  return el(
    'div',
    { class: 'report-card' },
    icon('file'),
    el(
      'div',
      { class: 'report-card-main' },
      el('strong', { text: 'HTML 报告' }),
      el('small', { text: `${run.target} · 确认 ${run.counts.confirmed} 项` }),
    ),
    el('button', { class: 'report-link', type: 'button', text: '打开', onclick: () => openReport(run.key) }),
  );
}

/* ── run events / SSE ───────────────────────────────────── */

async function loadRunEvents(runKey) {
  if (state.runEvents.has(runKey)) return;
  try {
    const data = await api(`/api/runs/${encodeURIComponent(runKey)}/events`);
    const events = data.items || [];
    state.runEvents.set(runKey, events);
    state.seenEvents.set(runKey, new Set(events.map((event) => event.seq)));
    recomputeRunCounts(runKey);
    updateRunCardMeta(runKey);
    const body = dom.thread.querySelector(`[data-run-body="${runKey}"]`);
    if (body && !body.classList.contains('collapsed')) renderRunEvents(runKey, body);
    updateHeader();
    renderWorkflow();
  } catch (error) {
    console.warn('load run events failed', error);
    state.workflowFailed.add(runKey);
  }
}

function recomputeRunCounts(runKey) {
  const run = state.runs.get(runKey);
  if (!run) return;
  const counts = { confirmed: 0, inconclusive: 0, not_vuln: 0 };
  for (const event of state.runEvents.get(runKey) || []) {
    if (event.type !== 'finding' && event.type !== 'finding.created') continue;
    const verdict = event.payload?.finding?.verdict;
    if (verdict in counts) counts[verdict] += 1;
  }
  run.counts = counts;
}

async function subscribeRun(run) {
  if (!run || state.streams.has(run.key) || run.status !== 'running') return;
  await loadRunEvents(run.key);
  const latest = state.runs.get(run.key);
  if (!latest || latest.status !== 'running' || state.streams.has(run.key)) return;

  const source = new EventSource(`/api/runs/${encodeURIComponent(run.key)}/events`);
  state.streams.set(run.key, source);
  let finished = false;

  source.onmessage = (message) => {
    let event;
    try {
      event = JSON.parse(message.data);
    } catch {
      return;
    }
    if (typeof event.seq === 'number') {
      const seen = state.seenEvents.get(run.key) || new Set();
      if (seen.has(event.seq)) return;
      seen.add(event.seq);
      state.seenEvents.set(run.key, seen);
    }
    const cache = state.runEvents.get(run.key) || [];
    cache.push(event);
    state.runEvents.set(run.key, cache);
    recomputeRunCounts(run.key);

    if (event.type === 'done') {
      const current = state.runs.get(run.key);
      if (current) {
        current.status = 'done';
        current.counts = event.payload?.counts || current.counts;
        current.finished_at = new Date().toISOString();
      }
    } else if (event.type === 'run.failed') {
      const current = state.runs.get(run.key);
      if (current) current.status = 'failed';
    } else if (event.type === 'run.aborted') {
      const current = state.runs.get(run.key);
      if (current) current.status = 'aborted';
    }

    if (shouldShowActivity(event)) renderThread();
    updateHeader();
    renderWorkflow();

    if (['done', 'run.failed', 'run.aborted'].includes(event.type)) {
      finished = true;
      try { source.close(); } catch { /* ignore */ }
      state.streams.delete(run.key);
      state.expandedRuns.add(run.key);
      updateComposerState();
      updateContext();
      setTimeout(() => {
        refreshConversation();
        loadConversations();
      }, 350);
    }
  };

  source.onerror = () => {
    if (finished) return;
    // EventSource 会自动重连；这里不重复提示。
  };
}

/* ── sending ────────────────────────────────────────────── */

function startRunLookup(conversationId, beforeKeys) {
  let stopped = false;
  let timer = null;
  const stop = () => {
    if (stopped) return;
    stopped = true;
    if (timer) clearInterval(timer);
    if (state.runLookupStop === stop) state.runLookupStop = null;
  };
  const tick = async () => {
    if (stopped || state.currentId !== conversationId) return;
    try {
      const data = await api(`/api/conversations/${conversationId}/runs`);
      const fresh = (data.items || []).find((item) => !beforeKeys.has(item.key));
      if (!fresh) return;
      state.runs.set(fresh.key, fresh);
      state.activeRunKey = fresh.key;
      state.showHistoryGraph = false;
      state.expandedRuns.add(fresh.key);
      updateHeader();
      updateContext();
      if (fresh.status === 'running') subscribeRun(fresh);
      else loadRunEvents(fresh.key);
      stop();
    } catch {
      // 轮询失败不阻塞消息请求，SSE 兜底
    }
  };
  timer = setInterval(tick, 250);
  state.runLookupStop = stop;
  tick();
  setTimeout(stop, 60000);
  return stop;
}

async function sendMessage(override) {
  if (state.sending) return;
  const text = (override ?? dom.input.value).trim();
  if (!text) return;
  if (!state.currentId && text.replace(/\s/g, '') === '停止') {
    toast('当前没有运行中的扫描。');
    return;
  }

  const restore = dom.input.value;
  state.sending = true;
  if (override === undefined) dom.input.value = '';
  autoResize();
  updateComposerState();

  const temporary = {
    id: `temp-${Date.now()}`,
    role: 'user',
    content: text,
    kind: 'text',
    run_key: null,
    created_at: new Date().toISOString(),
  };
  state.messages.push(temporary);
  renderThread({ forceBottom: true });

  let stopLookup = null;
  try {
    const conversationId = await ensureConversation();
    state.scanIntent = Boolean(extractUrl(text) || /(靶场|自检|扫描|自测)/.test(text));
    if (state.scanIntent) {
      state.activeRunKey = null;
      state.showHistoryGraph = false;
      const beforeKeys = new Set(runListForCurrent().map((run) => run.key));
      stopLookup = startRunLookup(conversationId, beforeKeys);
      updateContext();
    }
    const result = await api(`/api/conversations/${conversationId}/messages`, {
      method: 'POST',
      body: JSON.stringify({ content: text }),
    });
    if (stopLookup) stopLookup();

    state.messages = state.messages.filter((message) => message.id !== temporary.id);
    const agentMessage = { ...result.agent_message, tool_calls: result.tool_calls || [] };
    state.messages.push(result.user_message, agentMessage);
    if (result.conversation) state.currentConversation = result.conversation;
    if (result.provider === 'fallback' && state.agentInfo && state.agentInfo.provider !== 'fallback') {
      toast('模型调用失败，已切到规则 fallback', true);
    }
    if (result.run) {
      state.runs.set(result.run.key, result.run);
      if (result.agent_message.kind === 'run_start') {
        state.expandedRuns.add(result.run.key);
        state.activeRunKey = result.run.key;
      }
    }
    state.scanIntent = false;
    state.sending = false;
    renderThread({ forceBottom: true });
    updateHeader();
    updateContext();
    updateComposerState();
    loadConversations();

    if (result.run && result.agent_message.kind === 'run_start') {
      subscribeRun(result.run);
    }

  } catch (error) {
    if (stopLookup) stopLookup();
    state.scanIntent = false;
    state.messages = state.messages.filter((message) => message.id !== temporary.id);
    state.sending = false;
    dom.input.value = restore;
    autoResize();
    renderThread({ forceBottom: true });
    updateContext();
    updateComposerState();
    toast(error.message, true);
  }
}

/* ── context panel ──────────────────────────────────────── */

function updateContext() {
  if (!dom.ctxEnv) return;
  renderWorkflow();
  renderEnv();
  renderProcesses();
  renderAgentRuntime();
  renderRules();
  renderOutput();
}

function ctxRow(iconName, label, value, dotClass = '') {
  return el(
    'div',
    { class: 'ctx-row' },
    icon(iconName),
    dotClass ? el('span', { class: `dot ${dotClass}` }) : null,
    el('span', { class: 'grow', text: label }),
    value ? el('span', { class: 'value', text: value }) : null,
  );
}

const WF_WIDTH = 292;
const WF_HEIGHT = 610;
const WF_Y = { goal: 6, plan: 54, baseline: 102, header: 150, ruleStart: 190, ruleStep: 34, judge: 516, report: 564 };
const WF_MAIN_X = 32;
const WF_MAIN_W = 228;
const WF_RULE_X = 56;
const WF_RULE_W = 204;

function workflowRun() {
  return currentRunningRun() || runListForCurrent()[0] || null;
}

function wfEdgeClass(status) {
  if (['done', 'confirmed', 'inconclusive', 'not_vuln'].includes(status)) return 'done';
  if (status === 'running') return 'running';
  if (status === 'failed' || status === 'aborted') return 'failed';
  return 'pending';
}

function deriveWorkflow(run) {
  const result = {
    goal: run ? 'done' : 'pending',
    plan: run ? 'done' : 'pending',
    baseline: 'pending',
    rules: new Map(),
    judge: 'pending',
    report: 'pending',
    rulesStatus: 'pending',
    completed: 0,
  };
  for (const rule of state.rules) result.rules.set(rule.id, { status: 'pending', finding: null });

  let sawFinding = false;
  for (const event of run ? state.runEvents.get(run.key) || [] : []) {
    const payload = event.payload || {};
    if (event.type === 'stage.started' && payload.stage === 'baseline') result.baseline = 'running';
    else if (event.type === 'stage.done' && payload.stage === 'baseline') result.baseline = 'done';
    else if (event.type === 'stage.started' && payload.stage === 'rule') {
      const rule = result.rules.get(payload.rule);
      if (rule && rule.status === 'pending') rule.status = 'running';
    } else if (event.type === 'finding') {
      const finding = payload.finding || {};
      const rule = result.rules.get(finding.rule);
      if (rule) {
        rule.status = finding.verdict || 'inconclusive';
        rule.finding = finding;
      }
      sawFinding = true;
    }
  }

  if (run) {
    if (run.status === 'done') {
      if (result.baseline === 'pending') result.baseline = 'done';
      result.report = 'done';
    } else if (run.status === 'failed') {
      result.report = 'failed';
    } else if (run.status === 'aborted') {
      result.report = 'aborted';
    } else if (result.baseline === 'pending') {
      result.baseline = 'running';
    }
  }

  const ruleStates = [...result.rules.values()];
  result.completed = ruleStates.filter((rule) => !['pending', 'running'].includes(rule.status)).length;
  if (run && !state.runEvents.has(run.key)) {
    result.rulesStatus = 'pending';
  } else if (ruleStates.some((rule) => rule.status === 'running')) {
    result.rulesStatus = 'running';
  } else if (ruleStates.length > 0 && result.completed === ruleStates.length) {
    result.rulesStatus = 'done';
  } else if (run && run.status !== 'running') {
    result.rulesStatus = run.status === 'done' ? 'done' : run.status;
  } else if (run) {
    result.rulesStatus = 'running';
  }

  result.judge = run?.status === 'done'
    ? 'done'
    : sawFinding
      ? run?.status === 'running' ? 'running' : 'done'
      : 'pending';
  return result;
}

function scrollToRun(run) {
  if (!run) return;
  const card = dom.thread.querySelector(`[data-run-block="${run.key}"]`);
  if (!card) return;
  try {
    card.scrollIntoView({ behavior: 'smooth', block: 'center' });
  } catch {
    const threadRect = dom.thread.getBoundingClientRect();
    const rect = card.getBoundingClientRect();
    dom.thread.scrollTop += rect.top - threadRect.top - 80;
  }
}

function wfNode({ y, x = WF_MAIN_X, w = WF_MAIN_W, h = 34, label, sub, status, iconName, rule = false, onClick, title, nodeId, extraClass = '' }) {
  const children = [];
  if (iconName) children.push(icon(iconName, 'wf-icon'));
  else children.push(el('span', { class: `wf-dot ${status}` }));
  children.push(el('span', { class: 'wf-label', text: label }));
  if (sub) children.push(el('span', { class: 'wf-sub', text: sub }));
  const node = el(
    'div',
    {
      class: `wf-node${rule ? ' rule' : ''} ${status}${onClick ? ' clickable' : ''}${extraClass ? ` ${extraClass}` : ''}`,
      style: `left:${x}px;top:${y}px;width:${w}px;height:${h}px`,
      title: title || label,
    },
    ...children,
  );
  if (nodeId) node.dataset.nodeId = nodeId;
  if (onClick) {
    node.setAttribute('role', 'button');
    node.setAttribute('tabindex', '0');
    node.addEventListener('keydown', (event) => {
      if (event.key === 'Enter' || event.key === ' ') {
        event.preventDefault();
        onClick();
      }
    });
    node.addEventListener('click', onClick);
  }
  return node;
}

function highlightNode(nodeId) {
  if (!nodeId || !dom.ctxWorkflow) return;
  const node = dom.ctxWorkflow.querySelector(`[data-node-id="${String(nodeId).replace(/"/g, '')}"]`);
  if (!node) return;
  node.classList.add('flash');
  setTimeout(() => node.classList.remove('flash'), 1400);
}

function focusThread(selector) {
  const node = dom.thread.querySelector(selector);
  if (!node) return false;
  try {
    node.scrollIntoView({ behavior: 'smooth', block: 'center' });
  } catch {
    const threadRect = dom.thread.getBoundingClientRect();
    const rect = node.getBoundingClientRect();
    dom.thread.scrollTop += rect.top - threadRect.top - 100;
  }
  node.classList.add('flash');
  setTimeout(() => node.classList.remove('flash'), 1400);
  return true;
}

function focusProbe(runKey, probeId) {
  if (!probeId) return;
  if (!focusThread(`[data-probe-id="${probeId}"]`)) {
    const run = state.runs.get(runKey);
    if (run) scrollToRun(run);
  }
}

function renderVerticalWorkflow(run, events) {
  const planEvent = events.find((event) => event.type === 'plan.created');
  const surfaceDone = events.find((event) => event.type === 'surface.done');
  const coverageEvent = [...events].reverse().find((event) => event.type === 'coverage.updated');
  const reportReady = events.some((event) => event.type === 'report.ready' || event.type === 'done' || event.type === 'run.failed');
  const endpoints = events.filter((event) => event.type === 'surface.node').map((event) => event.payload.endpoint);
  const coverage = coverageEvent?.payload || null;
  const coverageMap = new Map((coverage?.items || []).map((item) => [item.endpoint_id, item]));

  const probeById = new Map();
  for (const event of events) {
    const payload = event.payload || {};
    if (event.type === 'probe.started') {
      probeById.set(payload.probe_id, {
        probeId: payload.probe_id,
        endpoint: payload.endpoint || {},
        control: null,
        attack: null,
        verdict: '',
        reason: '',
      });
    } else if (event.type === 'probe.evidence') {
      const probe = probeById.get(payload.probe_id);
      if (probe) probe[payload.step] = payload.evidence;
    } else if (event.type === 'probe.verdict') {
      const probe = probeById.get(payload.probe_id);
      if (probe) {
        probe.verdict = payload.verdict || '';
        probe.reason = payload.reason || '';
      }
    }
  }
  const probeByEndpoint = new Map();
  for (const probe of probeById.values()) {
    if (probe.endpoint?.id) probeByEndpoint.set(probe.endpoint.id, probe);
  }

  const W = 292;
  const yGoal = 6;
  const yPlan = 48;
  const ySurface = 90;
  const yRows = 132;
  const rowH = 44;
  const rowHNode = 28;
  const factX = 6;
  const factW = 90;
  const ctrlX = 100;
  const evW = 58;
  const atkX = 161;
  const judgeX = 222;
  const judgeW = 66;
  const visible = endpoints.slice(0, 18);
  const hidden = endpoints.length - visible.length;
  const rowsBottom = yRows + visible.length * rowH + (hidden > 0 ? rowH : 0);
  const coverageY = rowsBottom + 14;
  const reportY = coverageY + 44;
  const H = reportY + 44;

  const isCurrentRun = state.activeRunKey === run.key;
  const doneLabel = run.status === 'failed' ? '失败' : run.status === 'aborted' ? '已停止' : '已完成';
  dom.wfBadge.textContent = run.status === 'running'
    ? '执行中 · 真实事件'
    : isCurrentRun
      ? `本次运行 · ${doneLabel}`
      : `上次运行 · ${doneLabel}`;
  const canvas = el('div', { class: 'wf-canvas', style: `height:${H}px` });
  const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  svg.setAttribute('class', 'wf-svg');
  svg.setAttribute('viewBox', `0 0 ${W} ${H}`);
  const addEdge = (d, status) => {
    const path = document.createElementNS('http://www.w3.org/2000/svg', 'path');
    path.setAttribute('d', d);
    path.setAttribute('class', `wf-edge ${wfEdgeClass(status)}`);
    svg.append(path);
  };
  const surfaceStatus = surfaceDone ? 'done' : run.status === 'running' ? 'running' : run.status;
  const planStatus = planEvent ? 'done' : 'pending';

  addEdge('M146 40 L146 48', planStatus);
  addEdge(`M146 82 L146 ${ySurface}`, surfaceStatus);

  const nodes = [
    wfNode({
      y: yGoal,
      label: '目标',
      sub: run.target,
      status: 'done',
      iconName: 'shield',
      title: run.target,
      onClick: () => scrollToRun(run),
    }),
    wfNode({
      y: yPlan,
      label: '执行计划',
      sub: `${(planEvent?.payload?.steps || []).length || 0} 步 · Agent`,
      status: planStatus,
      iconName: 'spark',
      title: planEvent?.payload?.note || 'Agent 生成的可执行计划',
      onClick: () => focusThread('[data-focus="plan"]'),
    }),
    wfNode({
      y: ySurface,
      label: '建面',
      sub: `发现 ${endpoints.length} 个 endpoint`,
      status: surfaceStatus,
      iconName: 'terminal',
      title: '首页 / 链接 / 表单 / 脚本 / robots / sitemap',
      onClick: () => focusThread('[data-focus="surface"]'),
    }),
  ];

  visible.forEach((endpoint, index) => {
    const y = yRows + index * rowH;
    const mid = y + rowHNode / 2;
    const item = coverageMap.get(endpoint.id);
    const skipped = item?.status === 'skipped';
    const probe = probeByEndpoint.get(endpoint.id);
    const rowStatus = skipped ? 'skipped' : probe?.verdict || (probe ? 'running' : 'done');
    addEdge(`M146 124 L146 ${mid} L${factX + factW} ${mid}`, rowStatus);

    const factSub = skipped
      ? `跳过 · ${COVERAGE_REASON_LABEL[item.reason] || item.reason}`
      : probe
        ? '已探测'
        : '已发现';
    nodes.push(
      wfNode({
        y,
        x: factX,
        w: factW,
        h: rowHNode,
        label: shortPathLabel(endpoint.path, 16),
        sub: factSub,
        status: rowStatus,
        extraClass: 'fact',
        nodeId: `fact:${endpoint.id}`,
        title: skipped
          ? `${endpoint.path} · 跳过：${COVERAGE_REASON_LABEL[item.reason] || item.reason}`
          : `${endpoint.path} · ${(endpoint.sources || []).join('/')}`,
        onClick: probe
          ? () => focusProbe(run.key, probe.probeId)
          : () => {
              const details = dom.thread.querySelector('.cov-details');
              if (details) details.open = true;
              focusThread('[data-focus="coverage"]');
            },
      }),
    );

    if (skipped) return;

    const controlStatus = probe?.control ? 'done' : probe ? 'running' : 'pending';
    const attackStatus = probe?.attack ? 'done' : probe ? 'running' : 'pending';
    addEdge(`M${factX + factW} ${mid} L${ctrlX} ${mid}`, controlStatus);
    addEdge(`M${ctrlX + evW} ${mid} L${atkX} ${mid}`, attackStatus);
    addEdge(`M${atkX + evW} ${mid} L${judgeX} ${mid}`, probe?.verdict || (probe ? 'running' : 'pending'));

    nodes.push(
      wfNode({
        y: y + 7,
        x: ctrlX,
        w: evW,
        h: rowHNode,
        label: probe?.control ? `对照 ${probe.control.status}` : '对照',
        sub: '',
        status: controlStatus,
        extraClass: 'ev',
        nodeId: probe?.control?.id,
        title: '匿名对照请求（control）',
        onClick: probe?.control ? () => showEvidence(run.key, probe.control.id) : null,
      }),
      wfNode({
        y: y + 7,
        x: atkX,
        w: evW,
        h: rowHNode,
        label: probe?.attack ? `重复 ${probe.attack.status}` : '重复',
        sub: '',
        status: attackStatus,
        extraClass: 'ev',
        nodeId: probe?.attack?.id,
        title: '重复匿名请求（attack）',
        onClick: probe?.attack ? () => showEvidence(run.key, probe.attack.id) : null,
      }),
      wfNode({
        y: y + 7,
        x: judgeX,
        w: judgeW,
        h: rowHNode,
        label: probe?.verdict ? WF_STATUS[probe.verdict] || probe.verdict : probe ? '判定中' : '待判定',
        sub: '',
        status: probe?.verdict || (probe ? 'running' : 'pending'),
        extraClass: 'ev',
        nodeId: probe ? `judge:${probe.probeId}` : null,
        title: probe?.reason || '',
        onClick: probe ? () => focusProbe(run.key, probe.probeId) : null,
      }),
    );
  });

  if (hidden > 0) {
    const y = yRows + visible.length * rowH;
    nodes.push(
      wfNode({
        y,
        x: 32,
        w: 228,
        h: rowHNode,
        label: `其余 ${hidden} 个 endpoint`,
        sub: '已写入覆盖账本',
        status: 'done',
        onClick: () => focusThread('[data-focus="coverage"]'),
      }),
    );
  }

  addEdge(`M146 ${rowsBottom - 8} L146 ${coverageY}`, coverage ? 'done' : 'running');
  addEdge(`M146 ${coverageY + 34} L146 ${reportY}`, reportReady ? 'done' : 'pending');
  const covSummary = coverage?.summary || {};
  nodes.push(
    wfNode({
      y: coverageY,
      label: '覆盖账本',
      sub: coverage ? `已测 ${covSummary.tested || 0} · 跳过 ${covSummary.skipped || 0}` : '等待探测',
      status: coverage ? 'done' : 'running',
      iconName: 'file',
      title: `已测 ${covSummary.tested || 0} · 跳过 ${covSummary.skipped || 0} · 缺失 ${covSummary.missing || 0}`,
      onClick: () => focusThread('[data-focus="coverage"]'),
    }),
    wfNode({
      y: reportY,
      label: '报告',
      sub: reportReady ? 'HTML / Markdown' : '等待完成',
      status: reportReady ? 'done' : 'pending',
      iconName: 'file',
      onClick: reportReady ? () => openReport(run.key) : () => scrollToRun(run),
    }),
  );

  canvas.append(svg, ...nodes);
  dom.ctxWorkflow.replaceChildren(canvas);
}

function historyWorkflowCard(run) {
  const counts = run.counts || {};
  const status = STATUS_LABEL[run.status] || run.status;
  return el(
    'div',
    { class: 'wf-history' },
    el(
      'div',
      { class: 'wf-history-head' },
      el('span', { class: `dot ${run.status === 'done' ? 'on' : 'off'}` }),
      el('strong', { text: '上次运行' }),
      el('span', { class: 'wf-history-status', text: status }),
    ),
    el('div', { class: 'wf-history-target', text: run.target }),
    el('div', { class: 'ctx-sub', text: `确认 ${counts.confirmed || 0} · 待确认 ${counts.inconclusive || 0} · 正常 ${counts.not_vuln || 0}` }),
    el('button', {
      class: 'ctx-action',
      type: 'button',
      text: '展开上次执行图',
      onclick: () => {
        state.showHistoryGraph = true;
        renderWorkflow();
      },
    }),
  );
}

function renderWorkflow() {
  if (!dom.ctxWorkflow) return;
  const active = state.activeRunKey ? state.runs.get(state.activeRunKey) : null;
  if (state.sending && state.scanIntent && !currentRunningRun() && !active) {
    dom.wfBadge.textContent = '准备中';
    dom.ctxWorkflow.replaceChildren(
      el(
        'div',
        { class: 'wf-waiting' },
        el('span', { class: 'spinner' }),
        el('div', { text: '正在准备本次运行…' }),
        el('div', { class: 'ctx-sub', text: 'run 创建后立即订阅事件，不等 agent 回复完' }),
      ),
    );
    return;
  }

  const run = workflowRun();
  if (run && run.status !== 'running' && state.activeRunKey !== run.key && !state.showHistoryGraph && !state.sending) {
    dom.wfBadge.textContent = '上次运行';
    dom.ctxWorkflow.replaceChildren(historyWorkflowCard(run));
    return;
  }
  if (run && !state.runEvents.has(run.key) && !state.workflowLoading.has(run.key) && !state.workflowFailed.has(run.key)) {
    state.workflowLoading.add(run.key);
    loadRunEvents(run.key).finally(() => {
      state.workflowLoading.delete(run.key);
      renderWorkflow();
    });
  }

  const runEvents = run ? state.runEvents.get(run.key) || [] : [];
  if (run && runEvents.some((event) => event.type === 'plan.created')) {
    renderVerticalWorkflow(run, runEvents);
    return;
  }

  const derived = deriveWorkflow(run);
  dom.wfBadge.textContent = run ? (run.status === 'running' ? '执行中' : '真实事件') : '等待目标';

  const canvas = el('div', { class: 'wf-canvas' });
  const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  svg.setAttribute('class', 'wf-svg');
  svg.setAttribute('viewBox', `0 0 ${WF_WIDTH} ${WF_HEIGHT}`);

  const addEdge = (d, status) => {
    const path = document.createElementNS('http://www.w3.org/2000/svg', 'path');
    path.setAttribute('d', d);
    path.setAttribute('class', `wf-edge ${wfEdgeClass(status)}`);
    svg.append(path);
  };

  addEdge(`M146 40 L146 ${WF_Y.plan}`, derived.plan);
  addEdge(`M146 88 L146 ${WF_Y.baseline}`, derived.baseline);
  addEdge(`M146 136 L146 ${WF_Y.header}`, derived.rulesStatus);
  addEdge(`M146 180 L146 184 L40 184`, derived.rulesStatus);
  addEdge(`M40 184 L40 477`, derived.rulesStatus);

  const ruleNodes = [];
  state.rules.forEach((rule, index) => {
    const y = WF_Y.ruleStart + index * WF_Y.ruleStep;
    const center = y + 15;
    const ruleState = derived.rules.get(rule.id) || { status: 'pending', finding: null };
    addEdge(`M40 ${center} L${WF_RULE_X} ${center}`, ruleState.status);
    addEdge(`M${WF_RULE_X + WF_RULE_W} ${center} L280 ${center}`, ruleState.status);
    const finding = ruleState.finding;
    const severityText = finding?.severity ? ` · ${SEVERITY_LABEL[finding.severity] || finding.severity}` : '';
    const sub = `${WF_STATUS[ruleState.status] || ruleState.status}${severityText}`;
    ruleNodes.push(
      wfNode({
        y,
        x: WF_RULE_X,
        w: WF_RULE_W,
        h: 30,
        label: WF_RULE_SHORT[rule.id] || rule.name.slice(0, 12),
        sub,
        status: ruleState.status,
        rule: true,
        title: `${rule.name} · ${sub}`,
        onClick: !run
          ? null
          : () => {
              if (finding?.evidence_id) showEvidence(run.key, finding.evidence_id);
              else scrollToRun(run);
            },
      }),
    );
  });

  addEdge(`M280 205 L280 477`, derived.judge);
  addEdge(`M280 477 L280 500 Q280 510 264 510 L146 510 L146 ${WF_Y.judge}`, derived.judge);
  addEdge(`M146 550 L146 ${WF_Y.report}`, derived.report);

  const openRun = run
    ? () => scrollToRun(run)
    : null;
  const mainNodes = [
    wfNode({
      y: WF_Y.goal,
      label: '任务目标',
      sub: run ? run.target : '等待目标',
      status: derived.goal,
      iconName: 'shield',
      title: run ? run.target : '等待目标',
      onClick: openRun,
    }),
    wfNode({
      y: WF_Y.plan,
      label: '规划',
      sub: 'Orchestrator · 确定性',
      status: derived.plan,
      iconName: 'spark',
      title: '确定性规划：解析目标并编排基线 / 规则 / 判定',
      onClick: openRun,
    }),
    wfNode({
      y: WF_Y.baseline,
      label: '基线',
      sub: 'Scout · 对照页',
      status: derived.baseline,
      iconName: 'terminal',
      onClick: openRun,
    }),
    wfNode({
      y: WF_Y.header,
      h: 30,
      label: '规则检查',
      sub: `Hunter · ${derived.completed}/${state.rules.length}`,
      status: derived.rulesStatus,
      iconName: 'shield',
      onClick: openRun,
    }),
    ...ruleNodes,
    wfNode({
      y: WF_Y.judge,
      label: '判定',
      sub: 'Judge · 规则引擎',
      status: derived.judge,
      iconName: 'check',
      onClick: openRun,
    }),
    wfNode({
      y: WF_Y.report,
      label: '报告',
      sub: 'Report · HTML',
      status: derived.report,
      iconName: 'file',
      onClick: run?.status === 'done' ? () => openReport(run.key) : openRun,
    }),
  ];

  canvas.append(svg, ...mainNodes);
  dom.ctxWorkflow.replaceChildren(canvas);
}

function renderEnv() {
  const apiOk = Boolean(state.health?.ok);
  const labOk = Boolean(state.lab?.up);
  dom.ctxEnv.replaceChildren(
    ctxRow('shield', '工作区', '本地'),
    ctxRow('terminal', 'API', apiOk ? '在线' : '离线', apiOk ? 'on' : 'off'),
    ctxRow('terminal', '本地靶场', labOk ? '在线' : '未启动', labOk ? 'on' : 'off'),
    ctxRow('clock', '监听', '127.0.0.1'),
  );
}

function renderProcesses() {
  dom.ctxProcesses.replaceChildren();
  const running = currentRunningRun();
  if (running) {
    const card = el(
      'div',
      { class: 'ctx-card' },
      el('div', { class: 'ctx-target', text: running.target }),
      el('div', { class: 'ctx-sub', text: `${STATUS_LABEL[running.status]} · 已运行 ${elapsedLabel(running.started_at || running.created_at)}` }),
      el('div', { class: 'ctx-sub', text: `确认 ${running.counts.confirmed} · 待确认 ${running.counts.inconclusive}` }),
      el('button', {
        class: 'ctx-action',
        type: 'button',
        text: '停止扫描',
        onclick: () => sendMessage('停止'),
      }),
    );
    dom.ctxProcesses.append(card);
  } else {
    dom.ctxProcesses.append(el('div', { class: 'ctx-empty', text: '没有运行中的扫描。' }));
  }
  dom.ctxProcesses.append(
    ctxRow('terminal', 'Fastify API', state.health?.ok ? '5090 · 运行中' : '离线', state.health?.ok ? 'on' : 'off'),
    ctxRow('shield', '本地靶场', state.lab?.up ? '8000 · 运行中' : '8000 · 未启动', state.lab?.up ? 'on' : 'off'),
  );
}

function renderAgentRuntime() {
  dom.ctxAgent.replaceChildren();
  const info = state.agentInfo;
  if (!info) {
    dom.ctxAgent.append(el('div', { class: 'ctx-empty', text: '加载中…' }));
    return;
  }
  dom.ctxAgent.append(
    ctxRow('spark', '提供方', providerLabel(info)),
    ctxRow('terminal', '模型', info.model),
    ctxRow('file', '来源', info.source === 'settings' ? '本地设置' : info.source === 'env' ? '环境变量' : '未配置'),
  );
  const tools = info.tools || [];
  const card = el('div', { class: 'ctx-card' });
  for (const tool of tools) {
    card.append(
      el(
        'div',
        { class: 'agent-tool-row', title: tool.description },
        icon('terminal'),
        el('span', { class: 'agent-tool-label', text: tool.label }),
        el('span', { class: 'agent-tool-code', text: tool.name }),
      ),
    );
  }
  dom.ctxAgent.append(card);
  dom.ctxAgent.append(
    el('div', { class: 'ctx-sub', text: `内置工具 ${tools.length} 个 · 调用记录在对话里` }),
    el('div', { class: 'agent-isolation' }, ...(info.isolation || []).map((rule) => el('span', { class: 'ctx-tag', text: rule }))),
    el('button', { class: 'ctx-action', type: 'button', text: '配置模型 API', onclick: showSettings }),
  );
}

function renderRules() {
  dom.ctxRules.replaceChildren();
  const count = state.rules.length;
  dom.ctxRules.append(
    el('div', { class: 'ctx-card' }, el('div', { class: 'ctx-rule-count', text: String(count) }), el('div', { class: 'ctx-rule-label', text: '条可执行只读规则' })),
  );
  const categories = [...new Set(state.rules.map((rule) => rule.category).filter(Boolean))];
  if (categories.length) {
    const tagMap = { authz: '鉴权', exposure: '暴露面', config: '配置', meta: '自检' };
    dom.ctxRules.append(
      el('div', { class: 'ctx-tags' }, ...categories.map((category) => el('span', { class: 'ctx-tag', text: tagMap[category] || category }))),
    );
  }
  dom.ctxRules.append(el('div', { class: 'ctx-sub', text: '全部为 R/P 档只读；不写目标数据。' }));
}

function renderOutput() {
  dom.ctxOutput.replaceChildren();
  const done = latestDoneRun();
  if (!done) {
    dom.ctxOutput.append(el('div', { class: 'ctx-empty', text: '还没有完成的扫描。' }));
    return;
  }
  const card = el(
    'div',
    { class: 'ctx-card' },
    el('div', { class: 'ctx-target', text: done.target }),
    el(
      'div',
      { class: 'ctx-sub' },
      `确认 ${done.counts.confirmed} · 待确认 ${done.counts.inconclusive} · 正常 ${done.counts.not_vuln}`,
    ),
    el('button', { class: 'ctx-action', type: 'button', text: '打开 HTML 报告', onclick: () => openReport(done.key) }),
  );
  dom.ctxOutput.append(card);

  const findings = state.findingsCache.get(done.key);
  if (!findings && !state.findingsLoading.has(done.key)) {
    state.findingsLoading.add(done.key);
    api(`/api/runs/${encodeURIComponent(done.key)}`)
      .then((data) => {
        state.findingsCache.set(done.key, data.findings || []);
      })
      .catch(() => {})
      .finally(() => {
        state.findingsLoading.delete(done.key);
        renderOutput();
      });
  }
  if (findings) {
    const confirmed = findings.filter((finding) => finding.verdict === 'confirmed').slice(0, 3);
    if (confirmed.length) {
      dom.ctxOutput.append(
        el(
          'div',
          { class: 'ctx-card' },
          ...confirmed.map((finding) =>
            el(
              'div',
              { class: 'ctx-finding' },
              sevBadge(finding.severity),
              el('span', { text: finding.title }),
            ),
          ),
        ),
      );
    } else {
      dom.ctxOutput.append(el('div', { class: 'ctx-empty', text: '没有确认成立的问题。' }));
    }
  } else if (state.findingsLoading.has(done.key)) {
    dom.ctxOutput.append(el('div', { class: 'ctx-empty', text: '加载结论…' }));
  }
}

/* ── settings ───────────────────────────────────────────── */

async function showSettings() {
  const existing = dom.modalRoot.querySelector('.modal');
  if (existing) existing.remove();

  const overlay = el('div', { class: 'modal' });
  const close = () => overlay.remove();
  overlay.addEventListener('click', (event) => {
    if (event.target === overlay) close();
  });

  const status = el('div', { class: 'settings-status' });
  const body = el('div', { class: 'modal-body' });
  overlay.append(
    el(
      'div',
      { class: 'modal-card settings-card' },
      el(
        'div',
        { class: 'modal-head' },
        el('h3', { text: '模型 API 配置' }),
        el('button', { class: 'icon-btn', type: 'button', onclick: close, title: '关闭' }, icon('x')),
      ),
      body,
    ),
  );
  dom.modalRoot.append(overlay);

  let current = null;
  try {
    current = await api('/api/settings/llm');
  } catch (error) {
    status.textContent = error.message;
    status.classList.add('bad');
  }

  const provider = el(
    'select',
    { class: 'input' },
    el('option', { value: 'deepseek', text: 'DeepSeek' }),
    el('option', { value: 'openai', text: 'OpenAI 兼容' }),
  );
  provider.value = current?.provider === 'openai' ? 'openai' : 'deepseek';
  const keyInput = el('input', {
    class: 'input',
    type: 'password',
    autocomplete: 'off',
    placeholder: current?.configured ? `已保存 ${current.key_masked}（留空保持不变）` : 'sk-...',
  });
  const baseInput = el('input', {
    class: 'input',
    placeholder: '默认 https://api.deepseek.com',
    value: current?.baseUrl || '',
  });
  const modelInput = el('input', {
    class: 'input',
    placeholder: '默认 deepseek-chat',
    value: current?.model || '',
  });

  const defaults = {
    deepseek: { base: 'https://api.deepseek.com', model: 'deepseek-chat' },
    openai: { base: 'https://api.openai.com/v1', model: 'gpt-4o-mini' },
  };
  const syncPlaceholders = () => {
    const preset = defaults[provider.value] || defaults.deepseek;
    baseInput.placeholder = `默认 ${preset.base}`;
    modelInput.placeholder = `默认 ${preset.model}`;
  };
  provider.addEventListener('change', syncPlaceholders);
  syncPlaceholders();

  const save = el('button', { class: 'btn btn-primary', type: 'button', text: '保存' });
  const test = el('button', { class: 'btn', type: 'button', text: '测试连接' });
  const clear = el('button', { class: 'btn', type: 'button', text: '清除配置' });
  const closeBtn = el('button', { class: 'btn', type: 'button', text: '关闭', onclick: close });
  const note = el('div', {
    class: 'settings-note',
    text: '只保存在本机 data/llm-config.json，不会回传浏览器；也可以通过 .env 配置。',
  });

  body.append(
    el('div', { class: 'settings-field' }, el('label', { text: '提供方' }), provider),
    el('div', { class: 'settings-field' }, el('label', { text: 'API Key' }), keyInput),
    el('div', { class: 'settings-field' }, el('label', { text: 'Base URL（可选）' }), baseInput),
    el('div', { class: 'settings-field' }, el('label', { text: '模型（可选）' }), modelInput),
    note,
    el('div', { class: 'settings-actions' }, save, test, clear, closeBtn),
    status,
  );

  if (current?.source === 'env') {
    note.textContent = '当前配置来自 .env / 环境变量；在这里保存会覆盖它。';
    clear.classList.add('hidden');
  }
  if (!current?.configured) clear.classList.add('hidden');

  save.addEventListener('click', async () => {
    status.className = 'settings-status';
    status.textContent = '保存中…';
    save.disabled = true;
    test.disabled = true;
    try {
      const result = await api('/api/settings/llm', {
        method: 'PUT',
        body: JSON.stringify({
          provider: provider.value,
          apiKey: keyInput.value,
          baseUrl: baseInput.value,
          model: modelInput.value,
        }),
      });
      status.textContent = `已保存（${result.key_masked}）`;
      status.classList.add('ok');
      keyInput.value = '';
      keyInput.placeholder = `已保存 ${result.key_masked}（留空保持不变）`;
      clear.classList.remove('hidden');
      await loadAgentInfo();
    } catch (error) {
      status.textContent = error.message;
      status.classList.add('bad');
    } finally {
      save.disabled = false;
      test.disabled = false;
    }
  });

  test.addEventListener('click', async () => {
    status.className = 'settings-status';
    status.textContent = '测试中…';
    save.disabled = true;
    test.disabled = true;
    try {
      const result = await api('/api/settings/llm/test', {
        method: 'POST',
        body: JSON.stringify({
          provider: provider.value,
          apiKey: keyInput.value,
          baseUrl: baseInput.value,
          model: modelInput.value,
        }),
      });
      status.textContent = `连接成功：${result.message}`;
      status.classList.add('ok');
    } catch (error) {
      status.textContent = error.message;
      status.classList.add('bad');
    } finally {
      save.disabled = false;
      test.disabled = false;
    }
  });

  clear.addEventListener('click', async () => {
    save.disabled = true;
    test.disabled = true;
    clear.disabled = true;
    try {
      await api('/api/settings/llm', { method: 'PUT', body: JSON.stringify({ clear: true }) });
      status.className = 'settings-status ok';
      status.textContent = '已清除，回到规则 fallback';
      keyInput.value = '';
      keyInput.placeholder = 'sk-...';
      clear.classList.add('hidden');
      await loadAgentInfo();
    } catch (error) {
      status.textContent = error.message;
      status.classList.add('bad');
    } finally {
      save.disabled = false;
      test.disabled = false;
      clear.disabled = false;
    }
  });
}

/* ── evidence modal ─────────────────────────────────────── */

async function showEvidence(runKey, evidenceId) {
  highlightNode(evidenceId);
  const overlay = el('div', { class: 'modal' });
  const close = () => overlay.remove();
  overlay.addEventListener('click', (event) => {
    if (event.target === overlay) close();
  });
  const body = el('div', { class: 'modal-body' }, el('div', { class: 'ctx-empty', text: '读取证据…' }));
  overlay.append(
    el(
      'div',
      { class: 'modal-card' },
      el(
        'div',
        { class: 'modal-head' },
        el('h3', { text: `证据 ${evidenceId}` }),
        el('button', { class: 'icon-btn', type: 'button', onclick: close, title: '关闭' }, icon('x')),
      ),
      body,
    ),
  );
  dom.modalRoot.append(overlay);

  try {
    const evidence = await api(`/api/runs/${encodeURIComponent(runKey)}/evidence/${encodeURIComponent(evidenceId)}`);
    const headers = Object.entries(evidence.resp_headers || {});
    body.replaceChildren(
      el(
        'dl',
        { class: 'kv' },
        el('dt', { text: '用途' }),
        el('dd', { text: evidence.label || evidence.kind || '' }),
        el('dt', { text: '请求' }),
        el('dd', {}, el('code', { text: `${evidence.method || 'GET'} ${evidence.url || ''}` })),
        el('dt', { text: '结果' }),
        el('dd', { text: `状态码 ${evidence.status || 0} · ${evidence.bytes || 0} 字节 · ${evidence.content_type || '未知类型'}` }),
        el('dt', { text: '响应指纹' }),
        el('dd', {}, el('code', { text: evidence.body_sha256 || '无' })),
        el('dt', { text: '说明' }),
        el('dd', { text: evidence.summary || '' }),
      ),
      el('h4', { text: '响应头' }),
      headers.length
        ? el(
            'table',
            { class: 'header-table' },
            el(
              'tbody',
              {},
              ...headers.map(([name, value]) =>
                el('tr', {}, el('td', {}, el('code', { text: name })), el('td', {}, el('code', { text: String(value) }))),
              ),
            ),
          )
        : el('div', { class: 'ctx-empty', text: '这次请求没有收到响应头。' }),
      el('h4', { text: '响应体预览' }),
      el('pre', { class: 'code', text: evidence.body_preview || '（空）' }),
    );
  } catch (error) {
    body.replaceChildren(el('div', { class: 'ctx-empty', text: error.message }));
  }
}

init();
