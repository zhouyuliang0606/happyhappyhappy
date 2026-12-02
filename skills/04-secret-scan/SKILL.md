# 04 · secret-scan（密钥）

> 在前端 bundle、响应体、错误页里找真密钥，且必须过 allowlist + entropy 双门槛。
>
> 属于 preflight 平台。规则库在 `rules/`，证据落 `runs/<run_id>/`。

## 边界与禁止（Agent 必读 · 违反即越界）

### 任务边界

- 只扫描已获取的内容（bundle / 响应 / 错误页），不额外发请求
- 命中必须过两道门槛：格式匹配 + entropy ≥ 3.5
- 命中后必须查 allowlist（占位符/示例/文档值）

### 流程硬禁止

- 禁止把命中值原文写进报告（只留前后各 4 字符 + 长度）
- 禁止用命中的密钥去调用任何服务（不做验证性使用）
- 禁止扫描 `node_modules` 或第三方库源码（只看业务 bundle）

## 两层模型 + 运行模式

| 模式 | 输入 | 面从哪来 |
|---|---|---|
| `greybox` | URL + OpenAPI + 2 账号 | 规范解析 + 路由表差集 |
| `blackbox` | 只有 URL | 爬 + bundle 提取 + 有限枚举 |

默认 `greybox`。`blackbox` 下本 skill 的所有"推断类"结论必须标 `inferred`。

## 完成定义

- [ ] 所有 bundle + 首页响应 + 错误页已扫过
- [ ] 每个命中都有 `file:line` 和 entropy 值
- [ ] allowlist 已生效（AKIA...EXAMPLE / ghp_xxxx / PROBE 类已排除）
- [ ] 报告中的密钥已脱敏

## 脚本与门禁

| 门禁 | 何时 | 做什么 |
|---|---|---|
| G1 输入门 | 开跑前 | 校验 scope 台账 + 前置条件（见本节末） |
| G2 面门 | 本 skill 结束 | 产出非空、无 source 的已标 `inferred`、口径一致 |

前置条件：`01-recon-surface` 已产出 `js/`；或已有响应样本

## 工具与输出约束

| 约束 | 说明 |
|---|---|
| 大文件 | >100KB 的 `index-*.js` **禁止** Read/grep 进上下文，用脚本批处理 |
| grep 输出 | 必须 `\| head -20`，对话只保留 path 摘要 |
| 校验 | 用 `wc -l` / `ls \| wc -l`，禁止 Read 整个目录 |
| 中间产物 | 一律写 `runs/<run_id>/04-secret-scan/`，不贴进对话 |
| 请求上限 | 单接口 ≤ 0 次；全 skill ≤ 0（纯离线扫描） 次 |

## 执行路线图

| Phase | 做什么 | 产出 |
|---|---|---|
| 0 | 收集待扫内容（bundle 列表 + 响应样本） | `targets.txt` |
| 1 | regex 扫描（AWS/GitHub/Slack/OpenAI/阿里云/腾讯云/私钥/JWT） | `raw_hits.json` |
| 2 | entropy 过滤 + allowlist 过滤 | `filtered.json` |
| 3 | 分类定级（哪类密钥、能干什么） | `hits.json` |

## 产出表

| 文件 | 内容 |
|---|---|
| `targets.txt` | 待扫文件清单 |
| `raw_hits.json` | 原始命中（含上下文） |
| `filtered.json` | 过滤后 |
| `hits.json` | 定级后，可直接进 finding |

## 附加资源

- `refs/secret-patterns.md` —— 各家密钥的正则与特征（待写）
- `refs/allowlist.md` —— 常见占位符清单（待写）

---
