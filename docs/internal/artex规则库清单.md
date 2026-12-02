# ARTEX 的规则库：三层结构与取用建议

> 结论先行：**它没有"判定规则"，有三层"检测资产"** —— nuclei 模板 14,057 / POC 9,580 / CVE 213,274。
> 区别：我们的规则带 `judge`（confirmed/inconclusive/not_vuln），它的模板只带 `matchers`（命中/不命中），
> 判定由 agent 现场做。**这正是它误报高的根源，也是我们不该照抄的地方。**
> 但它的三份数据里有 42% 是越权/未授权类，**恰好是我们规则库最缺的部分**，值得取用。

---

## 一、三层总览

| 层 | 位置 | 规模 | 形态 | 可取用性 |
|---|---|---:|---|---|
| **模板层** | `nuclei-templates/` | 14,057 个 YAML | Nuclei 模板（request + matchers + extractors） | **可直接用（MIT）** |
| **POC 层** | `redteam/knowledge.db` → `poc` 表 | 9,580 条 | POC 代码/文档/脚本 | 可参考，不可直接用（含真实数据） |
| **CVE 层** | `redteam/cve.db` → `cve` 表 | 213,274 条 | 元数据（year/vendor/products/desc/refs） | **可用作新颖度判断** |

---

## 二、POC 层：9,580 条的分布（这是最有信息量的）

### 2.1 按类别

| 类别 | 条数 | 占比 |
|---|---:|---:|
| `info-leak` | 2,325 | 24.3% |
| **`auth-bypass`** | **2,177** | **22.7%** |
| **`unauthorized`** | **1,859** | **19.4%** |
| `recon` | 572 | 6.0% |
| `methodology` | 431 | 4.5% |
| `app-audit` | 405 | 4.2% |
| `weak-password` | 356 | 3.7% |
| `file-upload` | 217 | 2.3% |
| `waf` | 217 | 2.3% |
| `ssrf` | 192 | 2.0% |
| `sqli` | 175 | 1.8% |
| `rce` | 132 | 1.4% |
| `protocol` | 120 | 1.3% |
| `frontend-reverse` | 115 | 1.2% |
| `env` | 95 | 1.0% |

**关键洞察：`auth-bypass` + `unauthorized` = 4,036 条，占 42%。**

这说明两件事：
1. 它的实战重心是**越权/未授权**，不是 CVE 扫描——这跟我们规则库的重心一致
2. **只有 172 条带 CVE 编号**（1.8%）——98% 是"非 CVE 的实战洞"，即真实项目里最常见的那类

对照我们的 29 条规则：authz 类 7 条（idor×2、anonymous、role、duplicate、bypass.route、action_authz、vector），**方向对了，但数量差 400 倍**。

### 2.2 按形态与语言

| kind | 条数 | | language | 条数 |
|---|---:|---|---|---:|
| `poc` | 7,190 | | `markdown` | 4,452 |
| `script` | 904 | | `bash` | 1,731 |
| `template` | 424 | | `python` | 1,433 |
| `exp` | 346 | | `http` | 480 |
| `payload` | 341 | | `php` | 50 |
| `methodology` | 336 | | 空 | 1,355 |

**`markdown` 占 46%** —— 说明它的"POC"一半是**文字描述**（复现步骤/分析），不是可执行代码。真正可执行的是 bash 1,731 + python 1,433 + http 480。

### 2.3 验证状态

```
verified=1   9,411  (98.2%)
verified=0     169  (1.8%)
```

98% 标"已验证"——但这只是作者自评，没有复验机制。**不能当可信度用。**

---

## 三、模板层：14,057 个的分布与取用

### 3.1 按目录

| 目录 | 数量 | 取用 | 理由 |
|---|---:|---|---|
| `http/cves` | 4,353 | **砍** | 版本匹配噪音最大，需精确指纹才准 |
| `http/exposed-panels` | 1,581 | 部分 | 只留常见中间件面板 |
| `http/technologies` | 1,158 | 砍 | 指纹用 httpx 做，跑模板太慢 |
| `http/osint` | 1,078 | 砍 | 与本项目无关 |
| **`http/misconfiguration`** | **986** | **留** | 配置类，误报低 |
| **`http/vulnerabilities`** | **962** | **留** | 通用漏洞检查 |
| **`http/exposures`** | **711** | **留** | 敏感文件/目录泄露 |
| `http/default-logins` | 307 | 留（限流） | 只试 3 个以内的常见口令 |
| `http/token-spray` | 247 | **砍** | 会锁账号、触发风控 |
| **`dast/vulnerabilities`** | **239** | **留** | DAST 类，直接对应本项目场景 |
| `http/takeovers` | 73 | 可选 | 只有做子域劫持才需要 |
| `http/iot` | 67 | 砍 | 与本项目无关 |
| `cloud/*` | 566 | 砍 | 云配置检查，非应用层 |
| `file/malware` | 190 | 砍 | 样本识别 |
| `file/keys` | 156 | 砍 | 私钥识别（`04-secret-scan` 自己做） |
| `network/*` `code/*` | 150+ | 砍 | 非 HTTP 应用层 |

**留存合计：986 + 962 + 711 + 307 + 239 = 3,205 个（22.8%）**

### 3.2 按 severity

| severity | 数量 |
|---|---:|
| info | 5,379 (38%) |
| high | 3,024 |
| medium | 2,862 |
| critical | 1,985 |
| low | 519 |

**info 占 38%** —— 这些主要是技术指纹/面板发现，对我们的 finding 没有价值（只进 surface，不进 finding）。建议在跑的时候加 `-severity low,medium,high,critical` 直接过滤掉。

### 3.3 精确的取用命令

```bash
nuclei -u "$TARGET" \
  -t nuclei-templates/http/misconfiguration/ \
  -t nuclei-templates/http/vulnerabilities/ \
  -t nuclei-templates/http/exposures/ \
  -t nuclei-templates/http/default-logins/ \
  -t nuclei-templates/dast/vulnerabilities/ \
  -severity low,medium,high,critical \
  -etags intrusive,bruteforce,fuzz,dos,spray,blind \
  -rl 10 -timeout 10 -jsonl
```

`-etags` 那一行是关键：**用 tag 排除破坏性模板，比手工挑目录可靠**。它要排除的 tag 在 14k 模板里出现频次：

| tag | 数量 | 排除理由 |
|---|---:|---|
| `token-spray` | 247 | 锁账号 |
| `bruteforce` / `fuzz` | — | 触发 WAF |
| `dos` | — | 破坏性 |
| `intrusive` | — | 写操作 |

---

## 四、CVE 层：213,274 条怎么用

字段：`id / year / vendor / products / published / desc / refs` + FTS5 全文索引。

**它不是用来"检测"的，是用来判断"新颖度"的** —— 这正是我们 `submittable` 评分缺的那一项：

```
新颖度 = 拿 (vendor, product, version) 查 cve 表
  查不到 → 1.0（真新颖，赏金高）
  查到但 desc 不含当前漏洞类型 → 0.6
  查到且类型一致且公开 POC 存在 → 0.4（大概率判重复）
```

实现：

```sql
SELECT id, desc FROM cve_fts
WHERE cve_fts MATCH '{vendor} {product}'
ORDER BY year DESC LIMIT 5;
```

**注意**：213,274 条是 2026-11 的快照，会过时。生产环境要定期更新（NVD API），或者至少标注"库版本时间"。

---

## 五、取用结论

| 层 | 拿什么 | 怎么拿 | 成本 |
|---|---|---|---|
| 模板 | **3,205 个**（misconfiguration/vulnerabilities/exposures/default-logins/dast） | 直接从官方 nuclei-templates 拉，按目录 + tag 筛 | 0 |
| POC | **只拿"类别分布"这个信息**，不拿内容 | 已统计（42% 是越权类）→ 用来指导规则库建设优先级 | 0 |
| CVE | **213,274 条元数据** | 换成 NVD 定期更新的版本；只用作新颖度判断 | 低 |

**不拿的**：
- POC 的 9,580 条代码内容（含真实目标数据，法务风险）
- `http/cves` 的 4,353 个版本匹配模板（噪音源）
- `token-spray` / `fuzz` / `bruteforce` 类（破坏性）

---

## 六、对我们规则库的直接启示

它的 POC 分布给了三个可执行的建设优先级：

| 优先级 | 该补什么 | 依据 |
|---|---|---|
| **P0** | 越权/未授权类规则（现有 7 条 → 目标 40 条） | 它 42% 的 POC 在这类，说明实战高频 |
| **P1** | 信息泄露类（现有 6 条 → 目标 25 条） | 它 24% 的 POC 在这类 |
| **P2** | 上传/SSRF/SQLi（现有 5 条 → 目标 15 条） | 各占 2% 左右，但危害高 |

**不要照着它的分布比例建**（那会得到 400 条越权规则），而是**用它的分布验证我们的方向**：越权+未授权确实是主战场，占 42%，这跟我们实战 9 个案例里 5 个是越权类完全吻合。

---

## 七、一句话

**它有三层检测资产但没有判定层；模板层能拿 3,205 个（22.8%），POC 层只拿"分布信息"不拿内容，CVE 层拿来算新颖度。它的分布证明了一件事：越权/未授权占实战 42%，这跟我们自己 9 个案例的结构一致——所以规则库该往这个方向堆量，而不是堆 CVE。**
