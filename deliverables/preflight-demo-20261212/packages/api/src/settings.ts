import fs from 'node:fs';
import path from 'node:path';
import { DATA_DIR } from './config.js';

export type LLMProvider = 'deepseek' | 'openai';

export interface LLMSettings {
  provider: LLMProvider;
  apiKey: string;
  baseUrl: string;
  model: string;
}

const SETTINGS_FILE = path.join(DATA_DIR, 'llm-config.json');
const FORBIDDEN_HOSTS = new Set([
  '169.254.169.254',
  'metadata.google.internal',
  'metadata.azure.internal',
  '100.100.100.200',
  'fd00:ec2::254',
]);

export function defaultBaseUrl(provider: LLMProvider): string {
  return provider === 'openai' ? 'https://api.openai.com/v1' : 'https://api.deepseek.com';
}

export function defaultModel(provider: LLMProvider): string {
  return provider === 'openai' ? 'gpt-4o-mini' : 'deepseek-chat';
}

export function normalizeProvider(raw: unknown): LLMProvider {
  const value = typeof raw === 'string' ? raw.trim().toLowerCase() : '';
  if (value === 'openai') return 'openai';
  return 'deepseek';
}

export function normalizeBaseUrl(raw: unknown, provider: LLMProvider): string {
  const fallback = defaultBaseUrl(provider);
  const value = typeof raw === 'string' && raw.trim() ? raw.trim() : fallback;
  let parsed: URL;
  try {
    parsed = new URL(value);
  } catch {
    throw new Error('Base URL 不是合法的 URL');
  }
  if (!['http:', 'https:'].includes(parsed.protocol)) throw new Error('Base URL 只支持 http/https');
  const host = parsed.hostname.toLowerCase().replace(/^\[|\]$/g, '');
  if (FORBIDDEN_HOSTS.has(host)) throw new Error('Base URL 不允许指向云元数据地址');
  return value.replace(/\/+$/, '');
}

export function readLLMSettings(): LLMSettings | null {
  if (!fs.existsSync(SETTINGS_FILE)) return null;
  try {
    const raw = JSON.parse(fs.readFileSync(SETTINGS_FILE, 'utf8')) as Partial<LLMSettings>;
    if (!raw || typeof raw.apiKey !== 'string' || !raw.apiKey) return null;
    const provider = normalizeProvider(raw.provider);
    return {
      provider,
      apiKey: raw.apiKey,
      baseUrl: normalizeBaseUrl(raw.baseUrl, provider),
      model: typeof raw.model === 'string' && raw.model.trim() ? raw.model.trim() : defaultModel(provider),
    };
  } catch {
    return null;
  }
}

export function saveLLMSettings(input: {
  provider?: unknown;
  apiKey?: unknown;
  baseUrl?: unknown;
  model?: unknown;
}): LLMSettings {
  const provider = normalizeProvider(input.provider);
  const existing = readLLMSettings();
  const apiKey = typeof input.apiKey === 'string' && input.apiKey.trim() ? input.apiKey.trim() : existing?.apiKey || '';
  if (!apiKey) throw new Error('请填写 API Key');
  const settings: LLMSettings = {
    provider,
    apiKey,
    baseUrl: normalizeBaseUrl(input.baseUrl, provider),
    model:
      typeof input.model === 'string' && input.model.trim()
        ? input.model.trim()
        : provider === existing?.provider
          ? existing?.model || defaultModel(provider)
          : defaultModel(provider),
  };
  fs.mkdirSync(DATA_DIR, { recursive: true });
  const temp = `${SETTINGS_FILE}.tmp`;
  fs.writeFileSync(temp, JSON.stringify(settings, null, 2), { encoding: 'utf8', mode: 0o600 });
  fs.renameSync(temp, SETTINGS_FILE);
  return settings;
}

export function clearLLMSettings(): void {
  fs.rmSync(SETTINGS_FILE, { force: true });
}

export function maskKey(key: string): string {
  if (!key) return '';
  if (key.length <= 8) return '****';
  return `${key.slice(0, 4)}****${key.slice(-4)}`;
}
