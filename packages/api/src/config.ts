import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

export const REPO_ROOT = fileURLToPath(new URL('../../..', import.meta.url));

function loadEnvFile(): void {
  const file = path.join(REPO_ROOT, '.env');
  if (!fs.existsSync(file)) return;
  for (const line of fs.readFileSync(file, 'utf8').split(/\r?\n/)) {
    const trimmed = line.trim();
    if (!trimmed || trimmed.startsWith('#')) continue;
    const eq = trimmed.indexOf('=');
    if (eq <= 0) continue;
    const key = trimmed.slice(0, eq).trim();
    let value = trimmed.slice(eq + 1).trim();
    if (
      (value.startsWith('"') && value.endsWith('"')) ||
      (value.startsWith("'") && value.endsWith("'"))
    ) {
      value = value.slice(1, -1);
    }
    if (!(key in process.env)) process.env[key] = value;
  }
}

loadEnvFile();

export const RUNS_ROOT = path.resolve(process.env.PREFLIGHT_RUNS_ROOT || path.join(REPO_ROOT, 'runs'));
export const DATA_DIR = path.join(REPO_ROOT, 'data');
export const DB_PATH = process.env.PREFLIGHT_DB || path.join(DATA_DIR, 'preflight.db');
export const RULES_DIR = path.join(REPO_ROOT, 'rules');
export const PUBLIC_DIR = path.join(REPO_ROOT, 'packages', 'api', 'public');
export const HOST = '127.0.0.1';
export const PORT = Number(process.env.PORT || 5090);
export const PYTHON_BIN = process.env.PREFLIGHT_PYTHON || 'python';
export const VERSION = '0.1.0-prototype';
