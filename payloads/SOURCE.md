# Payload 来源说明

## 上游

- 仓库：`https://github.com/swisskyrepo/PayloadsAllTheThings`
- 作者：Swissky 及贡献者
- 许可：**MIT License**，Copyright (c) 2019 Swissky
- 本地 vendored：`reference/payloads-all-the-things/`，随主仓库提交 `14b07c3`（2026-12-04）引入

## 许可文本

完整许可见 `reference/payloads-all-the-things/LICENSE`。任何引用、复制、分发都必须保留该版权声明与许可文本。

## 我们用了什么

- 只参考/抽取**payload 列表与测试思路**（报错、布尔、时间、OAST、算术、只读文件、introspection）。
- 保留来源路径与小节名，便于逐条回溯。
- 抽取后放在 `payloads/curated/`，一行一个 payload，不包含图片、zip、脚本。

## 我们明确没有导入什么

| 内容 | 原因 |
|---|---|
| Upload Insecure Files 的 webshell/php/py/swf | 超出“证明存在”定位，破坏性 |
| Insecure Deserialization 利用链 | RCE/利用，风险过高 |
| XSS 批量 payload | 浏览器侧、噪音大，服务端不直接使用 |
| SSRF-Cloud-Instances 的 metadata 端点 | 可能读取云凭据，D 档 |
| Billion Laugh / DoS payload | 破坏性 |
| LFI2RCE.py / ip.py 等脚本 | 可执行利用代码，不导入 |
| SQLmap | 外部工具，不是 payload；单独评估 |
| 图片、zip、avi、swf、svg | 非 payload 或文档素材 |

## attribution 建议

在报告或分发物中出现本资产时，保留：

> Payloads sourced from PayloadsAllTheThings (MIT, Copyright 2019 Swissky), https://github.com/swisskyrepo/PayloadsAllTheThings
