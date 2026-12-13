import { app, BrowserWindow, Menu, dialog, session, shell } from 'electron';
import { spawn, spawnSync } from 'node:child_process';
import fs from 'node:fs';
import http from 'node:http';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const REPO_ROOT = path.resolve(__dirname, '..', '..');
const API_DIR = path.join(REPO_ROOT, 'packages', 'api');
const API_PORT = Number(process.env.PREFLIGHT_DESKTOP_PORT || 5090);
const LAB_PORT = Number(process.env.PREFLIGHT_LAB_PORT || 8000);
const API_ORIGIN = `http://127.0.0.1:${API_PORT}`;
const LAB_ORIGIN = `http://127.0.0.1:${LAB_PORT}`;
const LOG_FILE = path.join(REPO_ROOT, 'data', 'desktop.log');
const DEV = process.argv.includes('--dev');

app.setName('preflight');
app.setAppUserModelId('com.preflight.desktop');

fs.mkdirSync(path.dirname(LOG_FILE), { recursive: true });

let mainWindow = null;
let apiChild = null;
let labChild = null;
let cleanedUp = false;

function log(message) {
  const line = `${new Date().toISOString()} ${message}`;
  console.log(line);
  try {
    fs.appendFileSync(LOG_FILE, `${line}\n`);
  } catch {
    // 日志写失败不影响主流程
  }
}

function delay(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

function probe(url, timeoutMs = 900) {
  return new Promise((resolve) => {
    const request = http.get(url, { timeout: timeoutMs }, (response) => {
      response.resume();
      resolve(response.statusCode >= 200 && response.statusCode < 500);
    });
    request.on('timeout', () => {
      request.destroy();
      resolve(false);
    });
    request.on('error', () => resolve(false));
  });
}

async function waitFor(url, timeoutMs, label) {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    if (await probe(url)) return true;
    await delay(300);
  }
  log(`[desktop] timeout waiting for ${label}: ${url}`);
  return false;
}

function pipeLogs(child, prefix) {
  child.stdout?.on('data', (chunk) => log(`${prefix} ${chunk.toString().trimEnd()}`));
  child.stderr?.on('data', (chunk) => log(`${prefix} ${chunk.toString().trimEnd()}`));
  child.on('exit', (code, signal) => log(`${prefix} exited code=${code} signal=${signal}`));
}

async function ensureApi() {
  if (await probe(`${API_ORIGIN}/api/health`)) {
    log('[desktop] reuse existing API');
    return;
  }
  const entry = path.join(API_DIR, 'dist', 'server.js');
  if (!fs.existsSync(entry)) {
    throw new Error('API 尚未编译：请先在 packages/api 运行 npm run build');
  }
  const nodeBin = process.env.PREFLIGHT_NODE || 'node';
  log(`[desktop] starting API via ${nodeBin} on port ${API_PORT}`);
  apiChild = spawn(nodeBin, [entry], {
    cwd: API_DIR,
    env: { ...process.env, PORT: String(API_PORT), PYTHONIOENCODING: 'utf-8', PYTHONUTF8: '1' },
    windowsHide: true,
    stdio: ['ignore', 'pipe', 'pipe'],
  });
  pipeLogs(apiChild, '[api]');
  apiChild.on('exit', () => {
    apiChild = null;
  });
  const ok = await waitFor(`${API_ORIGIN}/api/health`, 20000, 'API');
  if (!ok) throw new Error(`API 未能在 20 秒内启动（端口 ${API_PORT}）`);
}

async function ensureLab() {
  if (process.env.PREFLIGHT_NO_LAB === '1') {
    log('[desktop] local lab disabled by PREFLIGHT_NO_LAB=1');
    return;
  }
  if (await probe(`${LAB_ORIGIN}/`)) {
    log('[desktop] reuse existing local lab');
    return;
  }
  const pythonBin = process.env.PREFLIGHT_PYTHON || 'python';
  const script = path.join(REPO_ROOT, 'labs', 'vuln-site', 'server.py');
  log(`[desktop] starting local lab via ${pythonBin} on port ${LAB_PORT}`);
  labChild = spawn(pythonBin, [script, '--port', String(LAB_PORT)], {
    cwd: REPO_ROOT,
    env: { ...process.env, PYTHONIOENCODING: 'utf-8', PYTHONUTF8: '1' },
    windowsHide: true,
    stdio: ['ignore', 'pipe', 'pipe'],
  });
  pipeLogs(labChild, '[lab]');
  labChild.on('exit', () => {
    labChild = null;
  });
  const ok = await waitFor(`${LAB_ORIGIN}/`, 8000, '本地靶场');
  if (!ok) log('[desktop] local lab unavailable; public targets still available');
}

function stopChild(child) {
  if (!child || child.killed) return;
  try {
    if (process.platform === 'win32' && child.pid) {
      spawnSync('taskkill', ['/PID', String(child.pid), '/T', '/F'], { windowsHide: true });
    } else {
      child.kill('SIGTERM');
    }
  } catch (error) {
    log(`[desktop] failed to stop child: ${error.message}`);
  }
}

function createWindow() {
  mainWindow = new BrowserWindow({
    width: 1280,
    height: 860,
    minWidth: 980,
    minHeight: 680,
    show: false,
    title: 'preflight',
    backgroundColor: '#f4f6fb',
    autoHideMenuBar: true,
    webPreferences: {
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: true,
      spellcheck: false,
    },
  });

  mainWindow.setMenuBarVisibility(false);
  mainWindow.once('ready-to-show', () => mainWindow?.show());
  mainWindow.on('closed', () => {
    mainWindow = null;
  });

  mainWindow.loadFile(path.join(__dirname, 'loading.html'));

  mainWindow.webContents.setWindowOpenHandler(({ url }) => {
    try {
      const target = new URL(url);
      if (target.origin === API_ORIGIN) {
        return {
          action: 'allow',
          overrideBrowserWindowOptions: {
            width: 1100,
            height: 820,
            autoHideMenuBar: true,
            backgroundColor: '#ffffff',
            webPreferences: { contextIsolation: true, nodeIntegration: false, sandbox: true },
          },
        };
      }
    } catch {
      // 解析失败时按外部链接处理
    }
    shell.openExternal(url).catch(() => {});
    return { action: 'deny' };
  });

  mainWindow.webContents.on('will-navigate', (event, url) => {
    try {
      if (new URL(url).origin !== API_ORIGIN) {
        event.preventDefault();
        shell.openExternal(url).catch(() => {});
      }
    } catch {
      event.preventDefault();
    }
  });

  mainWindow.webContents.on('did-fail-load', (_event, errorCode, errorDescription) => {
    log(`[desktop] page load failed: ${errorCode} ${errorDescription}`);
  });

  if (DEV) mainWindow.webContents.openDevTools({ mode: 'detach' });
}

async function bootstrap() {
  log('[desktop] starting preflight desktop');
  session.defaultSession.setPermissionRequestHandler((_webContents, _permission, callback) => callback(false));
  Menu.setApplicationMenu(null);
  createWindow();

  try {
    await ensureApi();
    await ensureLab();
    if (!mainWindow) return;
    if (process.env.PREFLIGHT_DESKTOP_SCREENSHOT) {
      mainWindow.webContents.once('did-finish-load', async () => {
        await delay(1500);
        try {
          const image = await mainWindow.webContents.capturePage();
          fs.writeFileSync(path.resolve(process.env.PREFLIGHT_DESKTOP_SCREENSHOT), image.toPNG());
          log(`[desktop] screenshot saved: ${process.env.PREFLIGHT_DESKTOP_SCREENSHOT}`);
        } catch (error) {
          log(`[desktop] screenshot failed: ${error.message}`);
        }
      });
    }
    await mainWindow.loadURL(API_ORIGIN);
    mainWindow.show();
  } catch (error) {
    const message = error instanceof Error ? error.message : String(error);
    log(`[desktop] startup failed: ${message}`);
    dialog.showErrorBox('preflight 启动失败', `${message}\n\n日志：${LOG_FILE}`);
    app.quit();
  }
}

const gotLock = app.requestSingleInstanceLock();
if (!gotLock) {
  app.quit();
} else {
  app.on('second-instance', () => {
    if (!mainWindow) return;
    if (mainWindow.isMinimized()) mainWindow.restore();
    mainWindow.focus();
  });

  function cleanup() {
    if (cleanedUp) return;
    cleanedUp = true;
    stopChild(apiChild);
    stopChild(labChild);
    log('[desktop] stopped');
  }

  app.on('window-all-closed', () => {
    cleanup();
    app.exit(0);
  });

  app.on('before-quit', cleanup);

  app.whenReady().then(bootstrap).catch((error) => {
    dialog.showErrorBox('preflight 启动失败', error instanceof Error ? error.message : String(error));
    app.quit();
  });
}
