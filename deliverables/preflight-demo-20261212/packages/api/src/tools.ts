import http from 'node:http';
import type { LLMToolDefinition } from './llm.js';
import * as store from './db.js';
import * as runner from './runner.js';
import { RunRequestError, startRunRequest } from './runs-service.js';

export interface ToolContext {
  conversationId: number;
  authorizePublic: boolean;
  onRunDone: (runKey: string, payload: Record<string, unknown>) => void;
}

export interface ToolExecution {
  status: 'ok' | 'error';
  summary: string;
  data: Record<string, unknown>;
  runKey?: string;
}

export interface ToolCallTrace {
  name: string;
  arguments: Record<string, unknown>;
  status: string;
  summary: string;
  data: Record<string, unknown>;
}

export interface ToolInfo {
  name: string;
  label: string;
  description: string;
  effect: 'read' | 'probe';
}

export interface ToolDefinition {
  info: ToolInfo;
  definition: LLMToolDefinition;
}

const LAB_URL = 'http://127.0.0.1:8000';

export const TOOL_DEFS: ToolDefinition[] = [
  {
    info: {
      name: 'scan_target',
      label: '启动只读自检',
      description: '对操作者自有或已授权目标启动一次只读自检：自动建面并做匿名访问验证（GET/HEAD，不写目标数据）。',
      effect: 'probe',
    },
    definition: {
      type: 'function',
      function: {
        name: 'scan_target',
        description:
          '对操作者自有或已授权目标启动一次只读自检：先自动发现接口，再对发现的接口做匿名 control/attack 验证并产出证据与覆盖账本。只发 GET/HEAD，不写目标数据；不要尝试绕过只读与同源 scope。',
        parameters: {
          type: 'object',
          properties: {
            target: { type: 'string', description: 'http:// 或 https:// 目标 URL' },
          },
          required: ['target'],
          additionalProperties: false,
        },
      },
    },
  },
  {
    info: {
      name: 'stop_scan',
      label: '停止扫描',
      description: '停止当前对话或全局正在运行的扫描；已产生的证据保留。',
      effect: 'probe',
    },
    definition: {
      type: 'function',
      function: {
        name: 'stop_scan',
        description: '停止当前正在运行的只读扫描。没有运行中的扫描时返回提示。',
        parameters: { type: 'object', properties: {}, additionalProperties: false },
      },
    },
  },
  {
    info: {
      name: 'get_run_status',
      label: '查询运行状态',
      description: '读取当前对话最近一次扫描的状态、目标和三态计数。',
      effect: 'read',
    },
    definition: {
      type: 'function',
      function: {
        name: 'get_run_status',
        description: '读取当前对话最近一次扫描的状态和确认/待确认/正常计数。',
        parameters: { type: 'object', properties: {}, additionalProperties: false },
      },
    },
  },
  {
    info: {
      name: 'list_findings',
      label: '读取结论',
      description: '读取最近一次扫描的结论摘要（最多 10 条，不含原始报文）。',
      effect: 'read',
    },
    definition: {
      type: 'function',
      function: {
        name: 'list_findings',
        description: '读取当前对话最近一次扫描的结论列表，只返回标题、等级、三态和简短理由，不返回原始报文。',
        parameters: { type: 'object', properties: {}, additionalProperties: false },
      },
    },
  },
  {
    info: {
      name: 'get_report',
      label: '获取报告',
      description: '获取最近一次已完成扫描的 HTML / Markdown 报告链接。',
      effect: 'read',
    },
    definition: {
      type: 'function',
      function: {
        name: 'get_report',
        description: '获取当前对话最近一次已完成扫描的 HTML 和 Markdown 报告链接。',
        parameters: { type: 'object', properties: {}, additionalProperties: false },
      },
    },
  },
  {
    info: {
      name: 'check_lab',
      label: '检查本地靶场',
      description: '检查 http://127.0.0.1:8000 是否在线。',
      effect: 'read',
    },
    definition: {
      type: 'function',
      function: {
        name: 'check_lab',
        description: '检查本地演示靶场 127.0.0.1:8000 是否在线，用于判断能否跑本地自检。',
        parameters: { type: 'object', properties: {}, additionalProperties: false },
      },
    },
  },
];

export const TOOL_CATALOG: ToolInfo[] = TOOL_DEFS.map((tool) => tool.info);
export const LLM_TOOLS: LLMToolDefinition[] = TOOL_DEFS.map((tool) => tool.definition);

export const ISOLATION_RULES = [
  '工具白名单：模型只能调用上面列出的函数',
  '无 shell / 任意命令 / 文件读写',
  '目标校验 + 云元数据拦截 + 自测模式',
  '只读 R/P 规则，不发 POST/PUT/DELETE',
  '单目标单并发；stop 只作用于当前运行',
  'LLM Key 只在服务端环境变量，不下发前端',
];

function probeLab(): Promise<boolean> {
  return new Promise((resolve) => {
    const request = http.get(`${LAB_URL}/`, { timeout: 900 }, (response) => {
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

function latestRun(ctx: ToolContext): store.RunRecord | null {
  return store.latestConversationRun(ctx.conversationId);
}

function runningRun(ctx: ToolContext): store.RunRecord | null {
  return store
    .listConversationRuns(ctx.conversationId)
    .find((run) => run.status === 'running') || store.listRuns().find((run) => run.status === 'running') || null;
}

function humanizeRunError(error: RunRequestError): string {
  if (error.code === 'run_in_progress') return '已经有一个扫描在跑了，先等它结束或先停止它。';
  if (error.code === 'forbidden_target') return '这个地址属于云元数据端点，不允许访问。';
  return error.message;
}

export async function executeTool(name: string, args: Record<string, unknown>, ctx: ToolContext): Promise<ToolExecution> {
  if (!TOOL_CATALOG.some((tool) => tool.name === name)) {
    return { status: 'error', summary: `工具 ${name} 不在白名单里`, data: { error: 'unknown_tool' } };
  }

  if (name === 'scan_target') {
    const target = typeof args.target === 'string' ? args.target.trim() : '';
    if (!target) return { status: 'error', summary: '缺少目标 URL', data: { error: 'missing_target' } };
    try {
      const run = startRunRequest(
        { target, acknowledge_authorized: ctx.authorizePublic, mode: 'vertical' },
        { onDone: ctx.onRunDone },
      );
      store.linkRun(ctx.conversationId, run.key);
      const conversation = store.getConversation(ctx.conversationId);
      if (conversation?.title === '新对话') {
        try {
          store.setConversationTitle(ctx.conversationId, `自检 ${new URL(target).host}`);
        } catch {
          store.setConversationTitle(ctx.conversationId, `自检 ${target}`.slice(0, 60));
        }
      }
      return {
        status: 'ok',
        summary: `已启动对 ${run.target} 的只读建面与匿名访问自检`,
        data: { run_key: run.key, target: run.target, status: run.status, mode: 'vertical' },
        runKey: run.key,
      };
    } catch (error) {
      if (error instanceof RunRequestError) {
        return { status: 'error', summary: humanizeRunError(error), data: { error: error.code } };
      }
      throw error;
    }
  }

  if (name === 'stop_scan') {
    const run = runningRun(ctx);
    if (!run) return { status: 'ok', summary: '当前没有运行中的扫描', data: { stopped: false } };
    runner.stopRun(run.key);
    return { status: 'ok', summary: '已发送停止指令，已产生的证据会保留', data: { stopped: true, run_key: run.key }, runKey: run.key };
  }

  if (name === 'get_run_status') {
    const run = latestRun(ctx);
    if (!run) return { status: 'error', summary: '这个对话里还没有跑过扫描', data: { error: 'no_run' } };
    const counts = run.counts;
    const statusText = run.status === 'running' ? '扫描还在跑' : run.status === 'done' ? '扫描已完成' : run.status === 'aborted' ? '扫描已停止' : '扫描失败';
    return {
      status: 'ok',
      summary: `${statusText}：确认 ${counts.confirmed}、待确认 ${counts.inconclusive}、正常 ${counts.not_vuln}`,
      data: { run_key: run.key, target: run.target, status: run.status, counts },
      runKey: run.key,
    };
  }

  if (name === 'list_findings') {
    const run = latestRun(ctx);
    if (!run) return { status: 'error', summary: '这个对话里还没有跑过扫描', data: { error: 'no_run' } };
    const findings = store.listFindings(run.key);
    const items = findings.slice(0, 10).map((finding) => ({
      title: finding.title,
      severity: finding.severity,
      verdict: finding.verdict,
      evidence_id: finding.evidence_id,
      reason: finding.reason.slice(0, 240),
    }));
    return {
      status: 'ok',
      summary: `读取到 ${findings.length} 条结论：确认 ${run.counts.confirmed}、待确认 ${run.counts.inconclusive}、正常 ${run.counts.not_vuln}`,
      data: { run_key: run.key, counts: run.counts, items },
      runKey: run.key,
    };
  }

  if (name === 'get_report') {
    const run = latestRun(ctx);
    if (!run || run.status !== 'done') {
      return { status: 'error', summary: '还没有已完成的扫描报告', data: { error: 'no_report' } };
    }
    return {
      status: 'ok',
      summary: 'HTML / Markdown 报告已生成',
      data: {
        run_key: run.key,
        html_url: `/api/runs/${encodeURIComponent(run.key)}/report?format=html`,
        md_url: `/api/runs/${encodeURIComponent(run.key)}/report?format=md`,
      },
      runKey: run.key,
    };
  }

  if (name === 'check_lab') {
    const up = await probeLab();
    return {
      status: 'ok',
      summary: up ? '本地靶场在线' : '本地靶场未启动',
      data: { url: LAB_URL, up },
    };
  }

  return { status: 'error', summary: `工具 ${name} 没有实现`, data: { error: 'not_implemented' } };
}
