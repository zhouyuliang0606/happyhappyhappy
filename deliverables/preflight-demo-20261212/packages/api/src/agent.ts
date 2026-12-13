import { chatWithTools, getLLMConfig, getLLMInfo, type LLMMessage } from './llm.js';
import { executeTool, LLM_TOOLS, type ToolCallTrace, type ToolContext } from './tools.js';
import * as store from './db.js';

const URL_RE = /https?:\/\/[^\s<>"'`，。；;、]+/i;
const STOP_RE = /(停止|停下|停掉|取消|stop|abort)/i;
const REPORT_RE = /(报告|结果|结论|发现了什么|有什么发现|summary)/i;
const HELP_RE = /(能做什么|会做什么|帮助|怎么用|你是谁|介绍一下|help)/i;
const API_RE = /(api|key|密钥|模型|配置|deepseek|openai)/i;
const LAB_RE = /(本地靶场|靶场|demo|127\.0\.0\.1:8000|localhost:8000)/i;
const SCAN_INTENT_RE = /(自检|扫描|扫一下|测一下|测试|scan)/i;

const SEVERITY_CN: Record<string, string> = {
  critical: '严重',
  high: '高危',
  medium: '中危',
  low: '低危',
};

export type AgentMessageKind = 'text' | 'run_start' | 'report';

export interface AgentReply {
  text: string;
  runKey?: string;
  kind?: AgentMessageKind;
  toolCalls: ToolCallTrace[];
  provider: string;
}

export interface HandleOptions {
  acknowledgeAuthorized?: boolean;
}

function trimTarget(raw: string): string {
  return raw.replace(/[)\]}>.,;:!?，。；：！？]+$/g, '');
}

function startText(target: string): string {
  return [
    `我会对 ${target} 做一次只读自检：`,
    '1. 建面：抓首页、同源链接、表单和脚本，提取接口；',
    '2. 对照：随机访问不存在的路径，建立“软 404”基准；',
    '3. 验证：对发现的接口做匿名 control / attack，判断能否直接读到业务数据；',
    '4. 判定：能证实的绑定证据，证不了的标待确认；最后输出覆盖账本和报告。',
    '',
    '全程只发 GET/HEAD，不写目标数据。执行会实时出现在下面；要停就说「停止」。',
  ].join('\n');
}

function helpText(): string {
  return [
    '我现在是一个只读自检 agent 原型，能：',
    '· 只给一个 URL，就自动建面（首页/链接/表单/脚本/robots/sitemap）；',
    '· 对发现的接口做匿名 control / attack，判断能否直接读到业务数据；',
    '· 每条结论绑定原始响应证据，并写清 tested / skipped / missing；',
    '· 生成 HTML / Markdown 报告。',
    '',
    '内置工具：启动自检、停止扫描、查询状态、读取结论、获取报告、检查本地靶场。',
    '所有工具都是白名单，没有 shell / 任意命令 / 文件读写。',
    '给我一个 URL 就能开始，例如：对 http://127.0.0.1:8000 做一次只读自检。',
  ].join('\n');
}

function apiHelpText(): string {
  const info = getLLMInfo();
  const entry = '点输入框左下角的「配置模型」或左侧「API 设置」';
  if (info.provider === 'fallback') {
    return `当前还没有配置模型 API，我在用规则 fallback。${entry}，填 DeepSeek / OpenAI 的 Key，保存后下一条消息就会走模型 tool calling。不配也能继续用工具。`;
  }
  return `当前模型 API 已配置为 ${info.provider} / ${info.model}。${entry} 可以修改或清除；也可以通过 .env 配置。`;
}

function fallbackText(): string {
  return [
    '把目标 URL 发给我就行，例如：',
    '对 http://127.0.0.1:8000 做一次只读自检',
    '',
    '也可以说「你能做什么」「查看最近报告」「停止」。',
  ].join('\n');
}

function coverageText(runKey: string): string {
  const events = store.listEvents(runKey);
  for (let index = events.length - 1; index >= 0; index -= 1) {
    const event = events[index];
    if (event.type !== 'coverage.updated') continue;
    const summary = (event.payload.summary || {}) as Record<string, unknown>;
    const total = Number(summary.total || 0);
    const tested = Number(summary.tested || 0);
    const skipped = Number(summary.skipped || 0);
    const missing = Number(summary.missing || 0);
    if (total === 0 && missing > 0) {
      return `本次未能完成建面：首页不可达或抓取失败（缺失 ${missing} 项，见覆盖账本）。`;
    }
    if (total === 0) return '';
    return `本次建面发现 ${total} 个 endpoint，实测 ${tested} 个，跳过 ${skipped} 个（跳过原因见覆盖账本）。`;
  }
  return '';
}

function summarizeRun(run: store.RunRecord): string {
  const counts = run.counts;
  if (run.status === 'running') {
    return `扫描还在跑：目前确认 ${counts.confirmed} 项、待人工确认 ${counts.inconclusive} 项。执行记录在对话里，结束后我会给出完整结论。`;
  }
  if (run.status === 'failed') {
    return `这次扫描失败了：${run.error || '进程异常退出'}。你可以重新发一次目标 URL。`;
  }
  if (run.status === 'aborted') {
    return `扫描已停止。已产生的证据保留在本次运行里，当前确认 ${counts.confirmed} 项。`;
  }
  const findings = store.listFindings(run.key);
  const confirmed = findings.filter((finding) => finding.verdict === 'confirmed');
  const top = confirmed.slice(0, 4).map((finding) => `· ${finding.title}（${SEVERITY_CN[finding.severity] || finding.severity}）`);
  return [
    `检查完成：${counts.confirmed} 项确认成立、${counts.inconclusive} 项待人工确认、${counts.not_vuln} 项未发现问题。`,
    coverageText(run.key),
    top.length ? `\n优先看：\n${top.join('\n')}` : '',
    '\n报告和证据可以在右侧「产出」里打开，也可以继续问我某一条结论的依据。',
  ].filter(Boolean).join('\n');
}

export function onRunDone(runKey: string, _payload: Record<string, unknown>): void {
  const run = store.getRun(runKey);
  if (!run) return;
  const text = summarizeRun(run);
  for (const conversationId of store.conversationsForRun(runKey)) {
    store.addMessage(conversationId, 'agent', text, { kind: 'run_summary', runKey });
  }
}

function buildSystemPrompt(): string {
  return [
    '你是 preflight，一个授权安全自测 agent。',
    '你只能使用提供的白名单工具；不要尝试执行 shell、任意命令、文件读写或网络请求以外的能力。',
    '所有扫描都是只读的：只允许 GET/HEAD，不写目标数据，不做利用。',
    '当前是自测模式：操作者负责确认目标为自有或已授权；不要逐目标索要授权，也不要自行假设目标属于第三方。',
    '不要编造工具结果；工具返回什么就基于什么回答。',
    '回答用中文，先给结论，再给下一步。用户要扫描时调用 scan_target；它会自动建面并做匿名访问验证。要停止时调用 stop_scan；问结果时调用 get_run_status / list_findings；要报告时调用 get_report。',
  ].join('\n');
}

function buildHistory(conversationId: number): LLMMessage[] {
  const messages = store
    .listMessages(conversationId)
    .filter((message) => message.kind !== 'placeholder')
    .slice(-12);
  return messages.map((message) => ({
    role: message.role === 'user' ? 'user' : 'assistant',
    content: message.content.slice(0, 3000),
  }));
}

function toolTrace(name: string, args: Record<string, unknown>, execution: Awaited<ReturnType<typeof executeTool>>): ToolCallTrace {
  return {
    name,
    arguments: args,
    status: execution.status,
    summary: execution.summary,
    data: execution.data,
  };
}

async function deterministicReply(conversationId: number, text: string, ctx: ToolContext, provider: string): Promise<AgentReply> {
  const toolCalls: ToolCallTrace[] = [];
  const urlMatch = text.match(URL_RE);
  const target = urlMatch ? trimTarget(urlMatch[0]) : LAB_RE.test(text) ? 'http://127.0.0.1:8000' : null;

  if (!target && STOP_RE.test(text)) {
    const execution = await executeTool('stop_scan', {}, ctx);
    toolCalls.push(toolTrace('stop_scan', {}, execution));
    return { text: execution.summary, runKey: execution.runKey, toolCalls, provider };
  }

  if (target) {
    const execution = await executeTool('scan_target', { target }, ctx);
    toolCalls.push(toolTrace('scan_target', { target }, execution));
    if (execution.status === 'ok') {
      return { text: startText(target), runKey: execution.runKey, kind: 'run_start', toolCalls, provider };
    }
    return { text: execution.summary, toolCalls, provider };
  }

  if (REPORT_RE.test(text)) {
    const status = await executeTool('get_run_status', {}, ctx);
    toolCalls.push(toolTrace('get_run_status', {}, status));
    if (status.status !== 'ok') return { text: status.summary, toolCalls, provider };
    const findings = await executeTool('list_findings', {}, ctx);
    toolCalls.push(toolTrace('list_findings', {}, findings));
    const report = await executeTool('get_report', {}, ctx);
    toolCalls.push(toolTrace('get_report', {}, report));
    const run = store.latestConversationRun(conversationId);
    const textOut = run ? summarizeRun(run) : `${status.summary}\n\n${findings.summary}`;
    return {
      text: report.status === 'ok' ? `${textOut}\n\n${report.summary}` : textOut,
      runKey: run?.key || status.runKey,
      kind: report.status === 'ok' ? 'report' : 'text',
      toolCalls,
      provider,
    };
  }

  if (HELP_RE.test(text)) return { text: helpText(), toolCalls, provider };
  if (API_RE.test(text)) return { text: apiHelpText(), toolCalls, provider };
  if (/^(你好|hi|hello|在吗)/i.test(text)) return { text: '在。把目标 URL 发给我，我就开始做只读自检。', toolCalls, provider };
  return { text: fallbackText(), toolCalls, provider };
}

export async function handleMessage(conversationId: number, rawText: string, options: HandleOptions = {}): Promise<AgentReply> {
  const conversation = store.getConversation(conversationId);
  if (!conversation) throw new Error('conversation not found');
  const text = rawText.trim();

  const ctx: ToolContext = {
    conversationId,
    authorizePublic: true,
    onRunDone,
  };

  if (URL_RE.test(text) && SCAN_INTENT_RE.test(text)) {
    return deterministicReply(conversationId, text, ctx, 'deterministic');
  }

  const config = getLLMConfig();
  if (!config) {
    return deterministicReply(conversationId, text, ctx, 'fallback');
  }

  const toolCalls: ToolCallTrace[] = [];
  let runKey: string | undefined;
  let kind: AgentMessageKind | undefined;
  let finalText = '';
  let startedTarget = '';

  try {
    const messages: LLMMessage[] = [{ role: 'system', content: buildSystemPrompt() }, ...buildHistory(conversationId)];
    for (let turn = 0; turn < 4; turn += 1) {
      const reply = await chatWithTools(config, messages, LLM_TOOLS);
      if (reply.content.trim()) finalText = reply.content.trim();
      if (reply.toolCalls.length === 0) break;

      messages.push({
        role: 'assistant',
        content: reply.content || '',
        tool_calls: reply.toolCalls.map((call) => ({
          id: call.id,
          type: 'function',
          function: { name: call.name, arguments: JSON.stringify(call.arguments) },
        })),
      });

      for (const call of reply.toolCalls) {
        if (toolCalls.length >= 8) break;
        const execution = await executeTool(call.name, call.arguments, ctx);
        toolCalls.push(toolTrace(call.name, call.arguments, execution));
        if (execution.runKey) runKey = execution.runKey;
        if (call.name === 'scan_target' && execution.status === 'ok') {
          kind = 'run_start';
          startedTarget = typeof call.arguments.target === 'string' ? call.arguments.target : '';
        }
        if (call.name === 'get_report' && execution.status === 'ok') kind = 'report';
        messages.push({
          role: 'tool',
          tool_call_id: call.id,
          content: JSON.stringify({ status: execution.status, summary: execution.summary, data: execution.data }).slice(0, 2000),
        });
      }
    }

    const textOut = finalText || (startedTarget ? startText(startedTarget) : toolCalls.map((call) => call.summary).join('\n')) || fallbackText();
    return { text: textOut, runKey, kind: kind || (runKey ? 'text' : undefined), toolCalls, provider: config.provider };
  } catch (error) {
    const message = error instanceof Error ? error.message : String(error);
    console.warn(`[agent] LLM failed, fallback to tools: ${message}`);
    if (toolCalls.length > 0) {
      return {
        text: `模型调用中断，但已经执行了这些工具：\n${toolCalls.map((call) => `· ${call.summary}`).join('\n')}`,
        runKey,
        kind,
        toolCalls,
        provider: 'fallback',
      };
    }
    const fallback = await deterministicReply(conversationId, text, ctx, 'fallback');
    return { ...fallback, text: `模型暂时不可用，已使用规则 fallback。\n\n${fallback.text}` };
  }
}
