import crypto from 'node:crypto';
import { RULE_CATALOG, RULE_IDS } from './rules.js';
import * as store from './db.js';
import * as runner from './runner.js';

const FORBIDDEN_HOSTS = new Set([
  '169.254.169.254',
  'metadata.google.internal',
  'metadata.azure.internal',
  '100.100.100.200',
  'fd00:ec2::254',
]);

export class RunRequestError extends Error {
  constructor(
    public statusCode: number,
    public code: string,
    message: string,
  ) {
    super(message);
  }
}

export interface StartRunBody {
  target?: unknown;
  profile?: unknown;
  intensity?: unknown;
  rules?: unknown;
  auth_path?: unknown;
  acknowledge_authorized?: unknown;
  mode?: unknown;
}

export interface StartRunHooks {
  onDone?: (runKey: string, payload: Record<string, unknown>) => void;
}

function makeRunKey(): string {
  const now = new Date();
  const pad = (value: number) => String(value).padStart(2, '0');
  return [
    `${now.getFullYear()}${pad(now.getMonth() + 1)}${pad(now.getDate())}`,
    `${pad(now.getHours())}${pad(now.getMinutes())}${pad(now.getSeconds())}`,
    crypto.randomBytes(2).toString('hex'),
  ].join('-');
}

export function startRunRequest(body: StartRunBody, hooks: StartRunHooks = {}): store.RunRecord {
  const target = typeof body.target === 'string' ? body.target.trim() : '';
  if (!target) throw new RunRequestError(422, 'missing_target', '请填写目标 URL');
  if (target.length > 2048) throw new RunRequestError(422, 'invalid_target', '目标 URL 太长');

  let parsed: URL;
  try {
    parsed = new URL(target);
  } catch {
    throw new RunRequestError(422, 'invalid_target', '目标地址不是合法的 URL');
  }
  if (!['http:', 'https:'].includes(parsed.protocol)) {
    throw new RunRequestError(422, 'invalid_target', '只支持 http:// 或 https:// 目标');
  }
  if (parsed.username || parsed.password) {
    throw new RunRequestError(422, 'invalid_target', '目标 URL 里不要携带账号密码');
  }

  const host = parsed.hostname.toLowerCase();
  const bareHost = host.replace(/^\[|\]$/g, '');
  if (FORBIDDEN_HOSTS.has(bareHost)) {
    throw new RunRequestError(422, 'forbidden_target', '不允许访问云元数据地址');
  }
  if (body.profile === 'bounty') {
    throw new RunRequestError(422, 'not_implemented', '原型暂未实现赏金模式（授权台账）');
  }
  if (body.intensity === 'redteam') {
    throw new RunRequestError(422, 'not_implemented', '原型暂未实现 redteam 强度');
  }
  const profile = 'selfcheck';
  const intensity = body.intensity === 'standard' ? 'standard' : 'safe';
  const mode = body.mode === 'vertical' ? 'vertical' : 'rules';

  let rules = Array.isArray(body.rules) ? body.rules.filter((item): item is string => typeof item === 'string') : [];
  rules = [...new Set(rules)];
  if (mode === 'vertical') {
    rules = [];
  } else {
    if (rules.length === 0) rules = RULE_CATALOG.map((rule) => rule.id);
    const unknownRules = rules.filter((id) => !RULE_IDS.has(id));
    if (unknownRules.length > 0) {
      throw new RunRequestError(422, 'unknown_rules', `存在不可执行的规则：${unknownRules.join(', ')}`);
    }
  }
  if (store.hasRunningRun()) {
    throw new RunRequestError(409, 'run_in_progress', '已有扫描在运行，原型一次只允许一个');
  }

  const authPath = typeof body.auth_path === 'string' && body.auth_path.trim() ? body.auth_path.trim() : null;
  const key = makeRunKey();
  const run = store.createRun({ key, target, profile, intensity, rules, auth_path: authPath });
  runner.startRun({ key, target, rules, authPath, mode, onDone: hooks.onDone });
  return run;
}
