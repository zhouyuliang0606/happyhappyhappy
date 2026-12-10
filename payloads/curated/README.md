# curated/ 格式约定

本目录存放从 `reference/payloads-all-the-things/` 抽取的**安全 payload 原文**，一行一个 payload。

## 命名

```text
curated/
  sqli.error.txt
  sqli.boolean.txt
  sqli.time.txt
  ssti.arithmetic.txt
  cmdi.benign.txt
  xxe.classic.txt
  nosql.boolean.txt
  lfi.knownfile.txt
  ssrf.oast.txt
  graphql.introspection.txt
```

文件名必须与 `payloads/families.yaml` 的 `family` 一致。

## 行格式

- 一行一个 payload，不做 CSV/JSON 包装。
- 注释行以 **`# `（井号 + 空格）** 开头；`#{7*7}` 这类以 `#` 开头的是 **payload**，不是注释。
- 不允许空行夹杂 payload；空行仅用于分组。
- 不允许真实凭据、Token、PII。
- OAST 类 payload 用 `<TOKEN>` / `{OAST}` 占位，由探针编译器替换为一次性 token。

## 示例

```text
# source: SQL Injection/README.md#Error Based Injection
'
"
') --
```

## 生成方式（后续）

1. 按 `families.yaml` 的 `include` 定位上游文件/小节。
2. 人工筛掉 `exclude` 里的条目。
3. 去重、去编码变体（编码由探针层生成，不重复存）。
4. 补 `# source:` 注释。
5. 用靶场跑一遍，确认无副作用。
6. 更新 `families.yaml` 的 `enabled` / `note`。

## 当前状态

P0 已抽取 6 族 / 40 条：

| family | 条数 |
|---|---:|
| sqli.error | 7 |
| sqli.boolean | 7 |
| sqli.time | 5 |
| ssti.arithmetic | 8 |
| cmdi.benign | 8 |
| xxe.classic | 5 |

P1（`nosql.boolean` / `lfi.knownfile` / `ssrf.oast` / `graphql.introspection`）尚未抽取。
