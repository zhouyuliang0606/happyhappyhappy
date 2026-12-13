import { spawn, type ChildProcessWithoutNullStreams } from 'node:child_process';
import readline from 'node:readline';
import { PYTHON_BIN, REPO_ROOT, RUNS_ROOT } from './config.js';
import * as store from './db.js';

export interface StartOptions {
  key: string;
  target: string;
  rules: string[];
  mode?: 'rules' | 'vertical';
  authPath?: string | null;
  onDone?: (runKey: string, payload: Record<string, unknown>) => void;
}

type Listener = (event: store.CoreEvent) => void;

const children = new Map<string, ChildProcessWithoutNullStreams>();
const stopRequested = new Set<string>();
const subscribers = new Map<string, Set<Listener>>();

export function subscribe(key: string, listener: Listener): () => void {
  const set = subscribers.get(key) || new Set<Listener>();
  set.add(listener);
  subscribers.set(key, set);
  return () => {
    set.delete(listener);
    if (set.size === 0) subscribers.delete(key);
  };
}

function broadcast(key: string, event: store.CoreEvent): void {
  for (const listener of subscribers.get(key) || []) {
    try {
      listener(event);
    } catch {
      // 单个 SSE 连接写失败不应影响扫描
    }
  }
}

function emitSynthetic(key: string, type: string, payload: Record<string, unknown>): store.CoreEvent {
  const event: store.CoreEvent = {
    seq: store.lastEventSeq(key) + 1,
    ts: new Date().toISOString(),
    run_id: key,
    type,
    payload,
  };
  store.appendEvent(key, event);
  broadcast(key, event);
  return event;
}

export function isRunning(key: string): boolean {
  return children.has(key);
}

export function startRun(options: StartOptions): void {
  const args = [
    '-m', 'core.run',
    '--url', options.target,
    '--jsonl',
    '--run-id', options.key,
    '--runs-root', RUNS_ROOT,
  ];
  if (options.mode === 'vertical') args.push('--mode', 'vertical');
  if (options.rules.length > 0) args.push('--rules', options.rules.join(','));
  if (options.authPath) args.push('--auth-path', options.authPath);
  if (process.env.PREFLIGHT_RULE_DELAY_MS) {
    args.push('--delay-ms', process.env.PREFLIGHT_RULE_DELAY_MS);
  }

  const child = spawn(PYTHON_BIN, args, {
    cwd: REPO_ROOT,
    env: { ...process.env, PYTHONIOENCODING: 'utf-8', PYTHONUTF8: '1' },
    windowsHide: true,
  });
  children.set(options.key, child);

  let stderrTail = '';
  let finalized = false;

  child.stderr.on('data', (chunk: Buffer) => {
    const text = chunk.toString('utf-8');
    stderrTail = (stderrTail + text).slice(-4000);
    process.stderr.write(`[core:${options.key}] ${text}`);
  });

  const lines = readline.createInterface({ input: child.stdout });
  lines.on('line', (line) => {
    const trimmed = line.trim();
    if (!trimmed) return;
    let raw: Record<string, unknown>;
    try {
      raw = JSON.parse(trimmed) as Record<string, unknown>;
    } catch {
      console.warn(`[core:${options.key}] 非 JSON 输出: ${trimmed.slice(0, 200)}`);
      return;
    }
    const type = typeof raw.type === 'string' ? raw.type : '';
    if (!type) return;
    const seq = typeof raw.seq === 'number' ? raw.seq : store.lastEventSeq(options.key) + 1;
    const event: store.CoreEvent = {
      seq,
      ts: typeof raw.ts === 'string' ? raw.ts : new Date().toISOString(),
      run_id: options.key,
      type,
      payload: (raw.payload as Record<string, unknown>) || {},
    };
    if (!store.appendEvent(options.key, event)) return;

    if ((type === 'finding' || type === 'finding.created') && event.payload.finding) {
      store.upsertFinding(options.key, event.payload.finding as Record<string, unknown>);
    }
    if (type === 'done') {
      store.finishRun(options.key, event.payload);
      try {
        options.onDone?.(options.key, event.payload);
      } catch (error) {
        console.warn(`[runner:${options.key}] onDone failed: ${error instanceof Error ? error.message : String(error)}`);
      }
    }
    broadcast(options.key, event);
  });

  const finalize = (reason: 'exit' | 'error', message: string) => {
    if (finalized) return;
    finalized = true;
    lines.close();
    children.delete(options.key);
    const run = store.getRun(options.key);
    if (run?.status !== 'running') {
      stopRequested.delete(options.key);
      return;
    }
    if (stopRequested.has(options.key)) {
      store.abortRun(options.key);
      emitSynthetic(options.key, 'run.aborted', { message: '用户停止，已保留本次证据' });
    } else {
      store.failRun(options.key, message);
      emitSynthetic(options.key, 'run.failed', { message });
    }
    stopRequested.delete(options.key);
    console.warn(`[run:${options.key}] ${reason}: ${message}`);
  };

  child.on('error', (error) => {
    finalize('error', `无法启动扫描进程：${error.message}`);
  });

  child.on('close', (code, signal) => {
    const tail = stderrTail.trim().split('\n').filter(Boolean).slice(-3).join(' | ');
    const message = tail
      ? `扫描进程退出（code=${code ?? 'null'}, signal=${signal ?? 'null'}）：${tail}`
      : `扫描进程退出（code=${code ?? 'null'}, signal=${signal ?? 'null'}）`;
    finalize('exit', message);
  });
}

export function stopRun(key: string): boolean {
  const child = children.get(key);
  if (!child) return false;
  stopRequested.add(key);
  child.kill();
  return true;
}

export function shutdown(): void {
  for (const child of children.values()) {
    try {
      child.kill();
    } catch {
      // 退出阶段尽力而为
    }
  }
  children.clear();
}
