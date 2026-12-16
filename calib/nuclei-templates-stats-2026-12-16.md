# nuclei-templates YAML 快照统计（2026-12-16）

> 快照目录：`C:\Users\zhouy\nuclei-templates` ｜ 脚本：`scripts/nuclei_templates_stats.py` ｜ 只读扫描，不联网
> YAML 文件总数：**14520**（已排除 .github 等隐藏文件）｜ 解析失败：0 ｜ PRD v1.11 口径对照：全量 14,057 → 候选池 3,205（22.8%）→ 默认执行集约 800（规划估算）

## 1. 按顶层目录

| 目录 | 数量 | 占比 |
|---|---:|---:|
| `http` | 12098 | 83.3% |
| `cloud` | 663 | 4.6% |
| `file` | 447 | 3.1% |
| `code` | 306 | 2.1% |
| `network` | 293 | 2.0% |
| `dast` | 251 | 1.7% |
| `workflows` | 207 | 1.4% |
| `javascript` | 137 | 0.9% |
| `ssl` | 39 | 0.3% |
| `dns` | 31 | 0.2% |
| `headless` | 26 | 0.2% |
| `profiles` | 20 | 0.1% |
| `helpers` | 1 | 0.0% |
| `websocket` | 1 | 0.0% |

### http 子目录（前 20）

| 子目录 | 数量 |
|---|---:|
| `http/cves` | 4715 |
| `http/exposed-panels` | 1591 |
| `http/technologies` | 1178 |
| `http/osint` | 1078 |
| `http/misconfiguration` | 995 |
| `http/vulnerabilities` | 967 |
| `http/exposures` | 715 |
| `http/default-logins` | 339 |
| `http/token-spray` | 247 |
| `http/takeovers` | 73 |
| `http/iot` | 67 |
| `http/miscellaneous` | 55 |
| `http/cnvd` | 43 |
| `http/credential-stuffing` | 14 |
| `http/fuzzing` | 12 |
| `http/honeypot` | 5 |
| `http/global-matchers` | 3 |
| `http/javascript` | 1 |

## 2. 模板 severity（全量）

| severity | 数量 | 占比 |
|---|---:|---:|
| critical | 2157 | 14.9% |
| high | 3174 | 21.9% |
| medium | 2966 | 20.4% |
| low | 521 | 3.6% |
| info | 5414 | 37.3% |
| unknown | 288 | 2.0% |

## 3. PRD 三级口径核验（按目录 + tag 排除）

排除 tag：`blind, bruteforce, dos, fuzz, intrusive, spray`

| 口径 | 目录内 | 排除 tag 后 | 再去掉 info |
|---|---:|---:|---:|
| 工具注册表五目录 | 4143 | 3995 | 2224 |
| 内部清单五目录 | 3255 | 3104 | 2547 |

**工具注册表五目录（排除 tag 后）按目录分布**：{"dast": 246, "http/default-logins": 326, "http/exposed-panels": 1589, "http/misconfiguration": 961, "http/vulnerabilities": 873}

**内部清单五目录（排除 tag 后）按目录分布**：{"dast/vulnerabilities": 234, "http/default-logins": 326, "http/exposures": 710, "http/misconfiguration": 961, "http/vulnerabilities": 873}

## 4. 被排除 tag 命中

| tag | 模板数 |
|---|---:|
| `intrusive` | 703 |
| `fuzz` | 38 |
| `blind` | 14 |
| `dos` | 12 |
| `bruteforce` | 1 |

## 5. 说明

- 本机快照共 14520 个 YAML，与 PRD v1.11 的 14,057 不同源于快照时间差；口径比例以本次实测为准。
- `~800` 默认执行集是规划估算（还需按技术栈交叉筛选 exposed-panels），本次未执行 nuclei 引擎（本机无 nuclei 二进制）。
- 候选池用于可选扫描与新颖度反查，不直接等同默认执行集。
