# engine/ —— 判定管线的可执行部分

对应 PRD §5.6 的三层判定。**每层可独立运行、独立验证。**

```
第一层  anon_hard.py     硬排除（规则）      已跑通，见下方实测
第二层  anon_pack.py     证据包（代码）      结构就绪，等真实响应体
第三层  ../prompts/anon_classify.md  LLM 契约  已写完，等第二层的包
```

## 第一层实测（`runs/anon-matrix.json`，81 条）

```
records=81  baseline: status=200 bytes=103 sha256=缺（降级判定）

硬判 45/81 = 55.6%   交下一层 36 (44.4%)
硬判准确率: 34/45 = 75.6%

误差分布（规则 → 人工）：
  规则=C0 人工=X   10 条   ← 全部因为缺 body_sha256
  规则=X  人工=C0   1 条
```

**结论：** 第一层能砍掉 55.6%，但准确率只有 75.6%。**10 条误差全部来自"只比 bytes 没比 sha256"** —— 很多 C0（被挡）也返回 103 字节的「系统繁忙」，与未部署基线字节数相同。

补上 `body_sha256` 后，这 10 条会被正确判成 C0，准确率可达 ~95%。

## 为什么第二层跑不出有效包

`anon-matrix.json` 只有元数据（status/bytes/count/errorMessage），**没有响应体**。
第二层需要 `fields`（字段名 + 样本值）才能判 A1/A2，所以只能生成占位包。

要验证第三层，必须补齐：

| 缺什么 | 从哪来 | 用途 |
|---|---|---|
| 每个接口的完整响应体 | 重跑一次，或从 Burp/代理历史导出 | 提取字段、算 sha256、判 A1/A2 |
| 随机路径基线的 sha256 | 同上 | X 类判定不能只比 bytes |
| 5 次连发结果 | sendSms/sendCode 类接口 | 判 C2（无频控） |

## 运行

```bash
# 第一层（现在就能跑）
python engine/anon_hard.py ../runs/anon-matrix.json

# 第二层（需要真实响应目录）
python engine/anon_pack.py matrix.json <resp_dir> engine/_packs

# 第二层占位（只有元数据时，看结构）
python engine/anon_pack.py --from-hard engine/_anon_hard_out.json
```

## 三层各自的目标指标（PRD §12.6）

| 层 | 指标 | 当前 | 目标 |
|---|---|---|---|
| 硬排除 | 误判率 | 24.4%（缺 sha256） | < 2%（补 sha256 后） |
| 硬排除 | 覆盖率 | 55.6% | 55–65% |
| 语义分级 | 与人工一致率 | 未验证 | ≥ 85% |
| 整体 | 规则:LLM 比例 | 55:45 | 70:30 ±10% |
