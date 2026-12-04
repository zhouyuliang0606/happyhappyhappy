# reference/payloads-all-the-things/ —— Payload 知识库

## 来源

| 项 | 值 |
|---|---|
| 仓库 | `github.com/swisskyrepo/PayloadsAllTheThings` |
| Stars | 83,209 |
| 许可 | **MIT**（可自由使用、修改、分发，保留版权声明） |
| 原仓库体积 | 21 MB / 452 文件 / 67 类 |
| 本项目保留 | **11 MB / 22 类**（README 全部完整；3 类丢了少量辅助文件） |

## 为什么需要它

**ARTEX 的 kb 里没有通用 payload 字典**——它 `kind=payload` 的 341 条全是"针对具体目标的尝试记录"（如"某站管理面鉴权绕过尝试集"）。

而我们的 agent 要走"LLM 自由发挥"路线，缺的正是**知识**：

| ARTEX prompt 说什么 | 但没说具体怎么做 | PAT 给什么 |
|---|---|---|
| 「初次受阻不等于探透，换编码/换方法/换参数」 | 换哪些？ | **19 种绕过技巧**（空格/换行/制表/`$@`/`$()`/通配符/大小写…） |
| 「类型混淆」 | 怎么构造？ | Type Juggling 整篇 |
| 「批量赋值」 | 试哪些字段？ | Mass Assignment 整篇 |
| 「竞态条件」 | 怎么并发？ | Race Condition 整篇 |

## 保留的 22 类

| 组 | 目录 | 对应我们的规则类型 |
|---|---|---|
| **越权/认证**（核心） | Insecure Direct Object References | `idor.*` |
| | Mass Assignment | `logic.massassign`（待建） |
| | Type Juggling | `logic.typejuggle`（待建） |
| | Hidden Parameters | `recon.hidden_param`（待建） |
| | Insecure Management Interface | `authz.role.escalation` |
| | JSON Web Token | `authz.jwt.*` |
| | OAuth Misconfiguration | 待建 |
| **注入** | SQL Injection（8 种数据库子文件） | `sqli.*` |
| | NoSQL Injection | `sqli.nosql` |
| | Command Injection | `cmdi.*` |
| | Server Side Template Injection | `ssti` |
| | XXE Injection | `xxe` |
| | XSS Injection | 待建 |
| | GraphQL Injection | 待建 |
| **文件** | File Inclusion | `exposure.lfi` |
| | Directory Traversal | `exposure.traversal` |
| | Upload Insecure Files（按扩展名/配置/图片分 17 小节） | `upload.*` |
| **逻辑/绕过** | Race Condition | `logic.race` |
| | Business Logic Errors | `logic.*` |
| **反序列化** | Insecure Deserialization | `deser.*` |
| **SSRF** | Server Side Request Forgery | `ssrf` |
| **绕过基础** | Encoding Transformations | 全局（绕 WAF 用） |

## 删掉的 45 类（及原因）

| 类别 | 原因 |
|---|---|
| `CVE Exploits` | 归 nuclei，不归 refs |
| `API Key Leaks` | 我们有自己的 secret 扫描规则 |
| `Cross-Site Request Forgery` / `Clickjacking` / `Tabnabbing` | 自测场景不用，白帽也难以过审 |
| `Denial of Service` | 明确不做 |
| `Dependency Confusion` / `Java RMI` / `LDAP` / `LaTeX` / `SAML` / `XSLT` | 超出 Web 应用范围 |
| `Prototype Pollution` / `DOM Clobbering` / `XS-Leak` | 前端专属，需浏览器深度交互 |
| `Web Cache Deception` / `Request Smuggling` / `CRLF` | 高价值但需要专门环境，二期再看 |
| `Brute Force Rate Limit` | 会锁账号，不做 |
| `_LEARNING_AND_SOCIALS` / `_template_vuln` / `.github` | 非内容 |

## 怎么用（关键：不要塞进 prompt）

**这些是 `refs`，不是 system prompt。**

```
skills/02-authz-matrix/
  SKILL.md          ← 只放索引：什么时候读哪个 ref
  refs/
    idor.md         ← 从 PAT 的 Insecure Direct Object References 转
    mass-assignment.md
    type-juggling.md
```

**SKILL.md 里写的是"路由"，不是内容：**

```markdown
## refs 索引
- 测 IDOR（A 读 B）→ refs/idor.md
- 测批量赋值 → refs/mass-assignment.md（往 body 里塞 role/isAdmin/tenantId）
- 测类型混淆 → refs/type-juggling.md（id=1 → id[]=1 / id={"$ne":null}）
- payload 被过滤 → refs/encoding-transformations.md
- 无回显 → refs/cmdi.md#data-exfiltration（时间盲 / DNS 外带）
```

**LLM 按需 `read`，不塞满上下文**——和 noa 的"指针 + 按需读"是同一原则。

## 转换时必须做的三件事

| # | 做什么 | 为什么 |
|---|---|---|
| **1** | 删掉 `## Tools` / `## Labs` / `## References` 三节 | 外部工具链接、靶场、参考文献——占体积无价值 |
| **2** | **剔除 D 档 payload** | PAT 里有 `curl -d @/etc/passwd`（数据外传）、`wget shell.sh`（落地）、`nc -e /bin/sh`（反弹）；这些违反我们的"证明即止" |
| **3** | 保留 `## Methodology` / `## Bypasses` / `## Polyglot` / `## Exfiltration` | 这才是价值所在 |

**第 2 条尤其重要**：PAT 是给"真攻击"用的，我们是"证明存在"。原样喂给 LLM 会有风险。

## 与 nuclei 的分工

| | PAT（本目录） | nuclei-templates |
|---|---|---|
| 是什么 | 手测方法论 + payload 清单 | 检测模板（指纹匹配） |
| 给谁用 | **LLM 读着用** | **工具跑一遍** |
| 覆盖 | 22 类，每类 5-20 种技巧 | 3,205 个模板（精选） |
| 输出 | 指导怎么试 | 直接产出候选 |

**互补：nuclei 打底（60% 已知模式），PAT 补 LLM 的发挥能力（40% 业务逻辑）。**

## 已知的不完整

3 类只拷了部分文件（Windows 路径/权限问题）：

| 目录 | 丢了什么 | 影响 |
|---|---|---|
| `File Inclusion` | 2 个 .py 脚本（`phpinfolfi.py`、`LFI-to-RCE.md`） | 无 —— README 和 Wrappers.md 都在 |
| `SQL Injection` | 部分图片 | 无 |
| `Upload Insecure Files` | 部分图片/CVE 目录 | 无 |

**22 类的 README.md 全部完整，主要内容无缺失。**
