#!/usr/bin/env node
/**
 * 安装 API 依赖，并为 better-sqlite3 放好官方预编译二进制。
 * 本机没有 Visual Studio 时，npm 直接 install 会触发 node-gyp 编译失败；
 * 这里统一用 --ignore-scripts 安装 JS 依赖，再按当前 Node ABI 下载预编译包。
 */
import { spawnSync } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const repoRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const apiDir = path.join(repoRoot, 'packages', 'api');
const sqliteDir = path.join(apiDir, 'node_modules', 'better-sqlite3');
const binaryPath = path.join(sqliteDir, 'build', 'Release', 'better_sqlite3.node');
const lockPath = path.join(sqliteDir, 'build', '.preflight-prebuild.json');

function run(command, args, options = {}) {
  console.log(`[setup] ${command} ${args.join(' ')}`);
  const result = spawnSync(command, args, { cwd: apiDir, stdio: 'inherit', shell: false, ...options });
  if (result.error) throw result.error;
  if (result.status !== 0) throw new Error(`${command} 退出码 ${result.status}`);
}

async function download(url, destination) {
  let lastError;
  for (let attempt = 1; attempt <= 3; attempt += 1) {
    try {
      console.log(`[setup] download ${url} (attempt ${attempt}/3)`);
      const response = await fetch(url, {
        redirect: 'follow',
        headers: { Accept: 'application/octet-stream' },
        cache: 'no-store',
      });
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      const buffer = Buffer.from(await response.arrayBuffer());
      if (buffer.length < 50_000) throw new Error(`文件过小（${buffer.length} bytes），可能是错误页`);
      fs.writeFileSync(destination, buffer);
      const listing = spawnSync('tar', ['-tzf', destination], { encoding: 'utf8' });
      if (listing.status !== 0 || !listing.stdout.includes('build/Release/better_sqlite3.node')) {
        throw new Error('预编译包不完整或缺少 better_sqlite3.node');
      }
      return;
    } catch (error) {
      lastError = error;
      if (attempt < 3) await new Promise((resolve) => setTimeout(resolve, attempt * 2000));
    }
  }
  throw lastError;
}

async function downloadWithCurl(url, destination) {
  console.log(`[setup] fallback to curl: ${url}`);
  const result = spawnSync(
    'curl',
    ['-sL', '--retry', '5', '--retry-all-errors', '--retry-delay', '2', '--connect-timeout', '20', '-o', destination, url],
    { stdio: 'inherit', shell: false },
  );
  if (result.error) throw result.error;
  if (result.status !== 0) throw new Error(`curl 退出码 ${result.status}`);
  const listing = spawnSync('tar', ['-tzf', destination], { encoding: 'utf8' });
  if (listing.status !== 0 || !listing.stdout.includes('build/Release/better_sqlite3.node')) {
    throw new Error('curl 下载的预编译包不完整');
  }
}

async function main() {
  if (!fs.existsSync(apiDir)) throw new Error(`找不到 ${apiDir}`);

  if (!fs.existsSync(path.join(apiDir, 'node_modules'))) {
    run('npm', ['install', '--ignore-scripts', '--no-audit', '--no-fund', '--registry=https://registry.npmjs.org']);
  }

  if (!fs.existsSync(path.join(sqliteDir, 'package.json'))) {
    throw new Error('better-sqlite3 未安装，请先检查 npm install 输出');
  }

  const sqlitePackage = JSON.parse(fs.readFileSync(path.join(sqliteDir, 'package.json'), 'utf8'));
  const expected = {
    version: sqlitePackage.version,
    abi: String(process.versions.modules),
    platform: process.platform,
    arch: process.arch,
  };
  let lock = null;
  try {
    lock = JSON.parse(fs.readFileSync(lockPath, 'utf8'));
  } catch {
    lock = null;
  }
  const needsBinary =
    !fs.existsSync(binaryPath) ||
    !lock ||
    lock.version !== expected.version ||
    String(lock.abi) !== expected.abi ||
    lock.platform !== expected.platform ||
    lock.arch !== expected.arch;

  if (needsBinary) {
    const defaultUrl = `https://github.com/WiseLibs/better-sqlite3/releases/download/v${sqlitePackage.version}/better-sqlite3-v${sqlitePackage.version}-node-v${expected.abi}-${expected.platform}-${expected.arch}.tar.gz`;
    const url = process.env.PREFLIGHT_BETTER_SQLITE3_URL || defaultUrl;
    const archive = path.join(apiDir, '.better-sqlite3-prebuild.tar.gz');

    console.log(`[setup] fetching better-sqlite3 prebuild (Node ABI ${expected.abi})`);
    try {
      await download(url, archive);
    } catch (error) {
      console.warn(`[setup] fetch failed: ${error.message}`);
      await downloadWithCurl(url, archive);
    }
    try {
      fs.rmSync(path.join(sqliteDir, 'build'), { recursive: true, force: true });
    } catch (error) {
      throw new Error(`无法替换 better-sqlite3 二进制（${error.code || error.message}）：请先关闭桌面应用或 API`);
    }
    fs.mkdirSync(path.join(sqliteDir, 'build'), { recursive: true });
    run('tar', ['-xzf', archive, '-C', sqliteDir]);
    fs.rmSync(archive, { force: true });
    fs.writeFileSync(lockPath, JSON.stringify({ ...expected, url }, null, 2));
  } else {
    console.log(`[setup] better-sqlite3 prebuild up to date (Node ABI ${expected.abi})`);
  }

  const verify = spawnSync(
    process.execPath,
    ['-e', "const D=require('better-sqlite3');const d=new D(':memory:');const v=d.prepare('select 1 as x').get().x;d.close();if(v!==1)process.exit(2)"],
    { cwd: apiDir, stdio: 'inherit', shell: false },
  );
  if (verify.status !== 0) throw new Error('better-sqlite3 预编译二进制验证失败');
  console.log('[setup] API dependencies ready');
}

main().catch((error) => {
  console.error(`[setup] failed: ${error.message}`);
  console.error('[setup] 如果 GitHub 下载失败，可设置 PREFLIGHT_BETTER_SQLITE3_URL 指向可访问的预编译包。');
  process.exit(1);
});
