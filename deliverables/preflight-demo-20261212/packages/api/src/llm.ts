import { readLLMSettings } from './settings.js';

export interface LLMConfig {
  provider: 'deepseek' | 'openai';
  apiKey: string;
  baseUrl: string;
  model: string;
}

export interface LLMToolDefinition {
  type: 'function';
  function: {
    name: string;
    description: string;
    parameters: Record<string, unknown>;
  };
}

export interface LLMToolCall {
  id: string;
  name: string;
  arguments: Record<string, unknown>;
}

export interface LLMReply {
  content: string;
  toolCalls: LLMToolCall[];
}

export type LLMMessage =
  | { role: 'system' | 'user' | 'assistant'; content: string; tool_calls?: unknown[] }
  | { role: 'tool'; content: string; tool_call_id: string };

function normalizeBaseUrl(raw: string): string {
  return raw.replace(/\/+$/, '');
}

export function getLLMConfig(): LLMConfig | null {
  const stored = readLLMSettings();
  if (stored) return stored;
  if (process.env.DEEPSEEK_API_KEY) {
    return {
      provider: 'deepseek',
      apiKey: process.env.DEEPSEEK_API_KEY,
      baseUrl: normalizeBaseUrl(process.env.DEEPSEEK_BASE_URL || 'https://api.deepseek.com'),
      model: process.env.DEEPSEEK_MODEL || 'deepseek-chat',
    };
  }
  if (process.env.OPENAI_API_KEY) {
    return {
      provider: 'openai',
      apiKey: process.env.OPENAI_API_KEY,
      baseUrl: normalizeBaseUrl(process.env.OPENAI_BASE_URL || 'https://api.openai.com/v1'),
      model: process.env.OPENAI_MODEL || 'gpt-4o-mini',
    };
  }
  return null;
}

export function getLLMInfo(): { provider: string; model: string; source: 'settings' | 'env' | 'none'; baseUrl: string } {
  const stored = readLLMSettings();
  if (stored) return { provider: stored.provider, model: stored.model, source: 'settings', baseUrl: stored.baseUrl };
  if (process.env.DEEPSEEK_API_KEY) {
    return {
      provider: 'deepseek',
      model: process.env.DEEPSEEK_MODEL || 'deepseek-chat',
      source: 'env',
      baseUrl: normalizeBaseUrl(process.env.DEEPSEEK_BASE_URL || 'https://api.deepseek.com'),
    };
  }
  if (process.env.OPENAI_API_KEY) {
    return {
      provider: 'openai',
      model: process.env.OPENAI_MODEL || 'gpt-4o-mini',
      source: 'env',
      baseUrl: normalizeBaseUrl(process.env.OPENAI_BASE_URL || 'https://api.openai.com/v1'),
    };
  }
  return { provider: 'fallback', model: 'deterministic-router', source: 'none', baseUrl: '' };
}

export async function chatWithTools(
  config: LLMConfig,
  messages: LLMMessage[],
  tools: LLMToolDefinition[],
): Promise<LLMReply> {
  const body: Record<string, unknown> = {
    model: config.model,
    messages,
    temperature: 0.2,
    max_tokens: 1400,
  };
  if (tools.length > 0) {
    body.tools = tools;
    body.tool_choice = 'auto';
  }

  const response = await fetch(`${config.baseUrl}/chat/completions`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      Authorization: `Bearer ${config.apiKey}`,
    },
    body: JSON.stringify(body),
    signal: AbortSignal.timeout(60000),
  });

  if (!response.ok) {
    const detail = (await response.text()).slice(0, 500);
    throw new Error(`LLM 请求失败（${response.status}）：${detail}`);
  }

  const payload = (await response.json()) as {
    choices?: Array<{ message?: { content?: string | null; tool_calls?: Array<{ id?: string; function?: { name?: string; arguments?: string } }> } }>;
  };
  const message = payload.choices?.[0]?.message;
  const content = typeof message?.content === 'string' ? message.content : '';
  const toolCalls: LLMToolCall[] = [];
  for (const call of message?.tool_calls || []) {
    const name = call.function?.name || '';
    if (!name) continue;
    let args: Record<string, unknown> = {};
    try {
      args = call.function?.arguments ? (JSON.parse(call.function.arguments) as Record<string, unknown>) : {};
    } catch {
      args = {};
    }
    toolCalls.push({ id: call.id || `call-${toolCalls.length}`, name, arguments: args });
  }
  return { content, toolCalls };
}

export async function testLLM(config: LLMConfig): Promise<string> {
  const reply = await chatWithTools(config, [{ role: 'user', content: '只回复 OK' }], []);
  return reply.content.trim() || '(空响应)';
}
