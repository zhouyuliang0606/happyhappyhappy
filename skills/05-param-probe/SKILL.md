# 05 · param-probe（参数注入）

> 对可疑参数做零破坏探测，命中就停，不扩大。
>
> 属于 preflight 平台。规则库在 `rules/`，证据落 `runs/<run_id>/`。

## 边界与禁止（Agent 必读 · 违反即越界）

### 任务边界

- 参数优先级：含 `file/path/template/url/callback/cmd` 语义 → P0；普通业务字段 → P2
- 每个参数最多 3 种 payload × 2 个位置
- 只用算术/只读命令验证，不写文件、不建连接

### 流程硬禁止

- 禁止 `--os-shell`、反弹 shell、下载执行
- 禁止对同一参数连续发 >10 个 payload（会触发 WAF）
- 禁止在 `blackbox` 模式下对未知参数做全量 fuzz
- 禁止把"返回 500"当成注入证据（必须看到特征串或带外回连）

## 两层模型 + 运行模式

| 模式 | 输入 | 面从哪来 |
|---|---|---|
| `greybox` | URL + OpenAPI + 2 账号 | 规范解析 + 路由表差集 |
| `blackbox` | 只有 URL | 爬 + bundle 提取 + 有限枚举 |

默认 `greybox`。`blackbox` 下本 skill 的所有"推断类"结论必须标 `inferred`。

## 完成定义

- [ ] 目标参数已按语义排优先级（P0 先跑）
- [ ] 每条命中都有 baseline 对比
- [ ] E3 类（时间盲）已 2 次复现
- [ ] 带外类（OAST）已确认回连 token 对应关系

## 脚本与门禁

| 门禁 | 何时 | 做什么 |
|---|---|---|
| G1 输入门 | 开跑前 | 校验 scope 台账 + 前置条件（见本节末） |
| G2 面门 | 本 skill 结束 | 产出非空、无 source 的已标 `inferred`、口径一致 |

前置条件：参数清单（来自 `01`）+ 至少一个可达的参数位置

## 工具与输出约束

| 约束 | 说明 |
|---|---|
| 大文件 | >100KB 的 `index-*.js` **禁止** Read/grep 进上下文，用脚本批处理 |
| grep 输出 | 必须 `\| head -20`，对话只保留 path 摘要 |
| 校验 | 用 `wc -l` / `ls \| wc -l`，禁止 Read 整个目录 |
| 中间产物 | 一律写 `runs/<run_id>/05-param-probe/`，不贴进对话 |
| 请求上限 | 单接口 ≤ 10 次；全 skill ≤ 120 次 |

## 执行路线图

| Phase | 做什么 | 产出 |
|---|---|---|
| 0 | 参数筛选与排序（语义 + 位置 + 类型） | `targets.json` |
| 1 | 采 baseline（同接口不带 payload） | `baseline/` |
| 2 | 报错型探测（`'` `"` `)`) | `error_based.json` |
| 3 | 算术型探测（SSTI `${7*7}` / `{{7*7}}`） | `ssti.json` |
| 4 | 命令型探测（`;id` `\|id` `$(id)`） | `cmdi.json` |
| 5 | 布尔/时间型（无回显时） | `blind.json` |
| 6 | 汇总判定 | `hits.json` |

## 产出表

| 文件 | 内容 |
|---|---|
| `targets.json` | 参数优先级清单 |
| `baseline/` | 基线响应 |
| `*_based.json` `ssti.json` `cmdi.json` `blind.json` | 分类结果 |
| `hits.json` | 汇总 |

## 附加资源

- `refs/sqli.md` —— 报错/布尔/时间 的判定与升级路径
- `refs/ssti.md` —— 各模板引擎的探测语法
- `refs/cmdi.md` —— 命令注入的位置与编码变体
- `refs/xxe.md` —— XXE 入口识别与无害读取

---
