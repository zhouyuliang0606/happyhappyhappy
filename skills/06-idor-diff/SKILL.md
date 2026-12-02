# 06 · idor-diff（越权差分）

> 用两个身份对同一资源发请求，靠「标识字段归属」判越权，不靠状态码。
>
> 属于 preflight 平台。规则库在 `rules/`，证据落 `runs/<run_id>/`。

## 边界与禁止（Agent 必读 · 违反即越界）

### 任务边界

- 必须有两个不同租户/角色的账号
- 每个资源最多枚举 3 个 ID（证明可批量化即可，不全量拉）
- 判定必须用**标识画像**（手机尾号/租户ID/内部 userId）

### 流程硬禁止

- 禁止批量拉取（>3 个 ID）
- 禁止只凭 `status == 200` 判越权
- 禁止把"空对象 200"判成 confirmed
- 禁止修改或删除他人资源

## 两层模型 + 运行模式

| 模式 | 输入 | 面从哪来 |
|---|---|---|
| `greybox` | URL + OpenAPI + 2 账号 | 规范解析 + 路由表差集 |
| `blackbox` | 只有 URL | 爬 + bundle 提取 + 有限枚举 |

默认 `greybox`。`blackbox` 下本 skill 的所有"推断类"结论必须标 `inferred`。

## 完成定义

- [ ] 双方标识画像已建立（A/B 各自的特征字段）
- [ ] 每条候选都有 A 请求 A 资源 / A 请求 B 资源 的成对证据
- [ ] `similarity` 已计算
- [ ] 空对象/错误页已判 inconclusive

## 脚本与门禁

| 门禁 | 何时 | 做什么 |
|---|---|---|
| G1 输入门 | 开跑前 | 校验 scope 台账 + 前置条件（见本节末） |
| G2 面门 | 本 skill 结束 | 产出非空、无 source 的已标 `inferred`、口径一致 |

前置条件：两个跨租户账号 + 标识画像（手机尾号/租户ID/userId 至少一项）

## 工具与输出约束

| 约束 | 说明 |
|---|---|
| 大文件 | >100KB 的 `index-*.js` **禁止** Read/grep 进上下文，用脚本批处理 |
| grep 输出 | 必须 `\| head -20`，对话只保留 path 摘要 |
| 校验 | 用 `wc -l` / `ls \| wc -l`，禁止 Read 整个目录 |
| 中间产物 | 一律写 `runs/<run_id>/06-idor-diff/`，不贴进对话 |
| 请求上限 | 单接口 ≤ 3 次；全 skill ≤ 60 次 |

## 执行路线图

| Phase | 做什么 | 产出 |
|---|---|---|
| 0 | 建立标识画像（从各自 profile 接口取特征字段） | `id_profile.json` |
| 1 | 采 A 自己的资源作基线 | `baseline_a.json` |
| 2 | A 请求 B 的资源（3 个 ID × 4 种方法） | `cross.json` |
| 3 | 归属判定：响应里是否出现 B 的标识 | `judge.json` |
| 4 | 可批量化验证（3 个 ID 都成立） | `scale.json` |

## 产出表

| 文件 | 内容 |
|---|---|---|
| `id_profile.json` | A/B 标识特征 |
| `baseline_a.json` | 正常访问基线 |
| `cross.json` | 跨身份请求结果 |
| `judge.json` | 归属判定 + similarity |
| `hits.json` | 最终 finding |

## 附加资源

- `refs/ownership-judge.md` —— 归属判定的字段选择（待写）
- `refs/empty-object.md` —— 200 空对象 vs 真数据的区分（待写）

---
