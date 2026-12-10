# Payload 资产（设计稿）

> 目的：把 PayloadsAllTheThings 当**原料库**，只保留“证明存在”所需的安全 payload；不做利用、不导入 webshell/RCE/DoS。
>
> 状态：**P0 已抽取 6 族 / 40 条**；P1 未抽取。`families.yaml` 是 `payload_family` 的种子清单。

## 1. 来源与许可

- 上游：`https://github.com/swisskyrepo/PayloadsAllTheThings`
- 许可：**MIT**，Copyright (c) 2019 Swissky；本仓库已保留上游 `LICENSE`。
- 本地 vendored：主仓库提交 `14b07c3`（2026-12-04），路径 `reference/payloads-all-the-things/`。
- 引用/分发时必须保留 LICENSE 与来源说明，详见 [SOURCE.md](SOURCE.md)。

## 2. 目录结构

```text
payloads/
  README.md              本文件：原则、布局、流程
  SOURCE.md              上游来源、版本、许可与未导入清单
  families.yaml          payload_family 种子清单（元数据）
  curated/
    README.md            curated/*.txt 的格式约定
    sqli.error.txt       后续生成：一行一个 payload
    sqli.boolean.txt
    ...
```

## 3. 硬规则

1. **只存证明所需的最小 payload**：报错/布尔/时间/OAST/算术求值；不存写文件、反连 shell、webshell、DoS、拖库。
2. **原文不进 LLM 上下文**：模型只看到 `family/context/encoding/signal/risk_tier/safe_marker`；payload 原文由探针编译器按需读取。
3. **每个 family 必须有**：`context`、`encoding`、`signal`、`risk_tier`、`safe_marker`、`source`、`license`。
4. **风险档**：`R/P` 默认可用；`W` 必须显式开启并声明回滚；`D` 永不导入。
5. **对照与真值**：payload 只是输入；确认仍由 [证明标准-v1](../docs/证明标准-v1.md) 的 control/attack/truth 规则判定。
6. **取数上限**：每参数 ≤10 请求（selfcheck 10 / bounty 50）；不批量导出。
7. **无 PII/Token/密钥**：payload 文件里不允许出现真实凭据。

## 4.  curation 规则

| 处理 | 类别 | 原因 |
|---|---|---|
| **导入（P0/P1）** | SQLi 报错/布尔/时间、SSTI 算术、命令注入 benign、XXE 本地文件、NoSQL 布尔、LFI 已知文件、SSRF OAST、GraphQL introspection | 只证明信号，不扩大影响 |
| **裁剪后导入** | File Inclusion 文件列表、Directory Traversal 列表、SSTI/CMDi 大列表 | 只留只读/benign 条目，去掉 RCE/写文件 |
| **不导入** | Upload Insecure Files（webshell/php/py/swf）、Insecure Deserialization（利用链）、XSS 批量、SSRF-Cloud-Instances（metadata）、Billion Laugh（DoS）、LFI2RCE.py、SQLmap（外部工具） | 超出“证明”定位，或风险过高 |

## 5. 初始范围

- **P0（6 个 family，已抽取 40 条）**：`sqli.error` / `sqli.boolean` / `sqli.time` / `ssti.arithmetic` / `cmdi.benign` / `xxe.classic`。
- **P1（4 个 family，未抽取）**：`nosql.boolean` / `lfi.knownfile` / `ssrf.oast` / `graphql.introspection`。
- 其余类别先只保留方法论，不生成 payload。

## 6. 接入方式

```text
families.yaml
  → payload_family 表（只存元数据）
  → payload_search 按 context/signal/risk 查族
  → 探针编译器读取 curated/<family>.txt
  → 生成 probe（control/attack/truth）
  → judge 按证明标准判定
```

`families.yaml` 里的 `also_contexts` / `also_encodings` / `include` / `exclude` 是设计扩展字段；种子加载器只读 `payload_family` 已有列，扩展字段用于人工审查与后续展开。

## 7. 新增一条 payload 的检查单

- [ ] 来源文件、行号/小节已记录
- [ ] MIT 许可与 attribution 已保留
- [ ] 风险档不是 D；W 有回滚说明
- [ ] 有 safe_marker（随机串/算术/唯一 token）
- [ ] 有 control 与 truth 方案
- [ ] 在靶场验证过“不会造成副作用”
- [ ] `families.yaml` 与 `curated/<family>.txt` 同步更新
