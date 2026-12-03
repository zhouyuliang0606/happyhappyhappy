# Demo 之后 · 20 目标真实校准报告

> 对应文档：[docs/demo之后.md](../docs/demo之后.md)
> 原始日志：[calib/run_v1.log](run_v1.log)（校准前）、[calib/run_v2.log](run_v2.log)（校准后）

---

## 一、三个核心数字（校准前 → 校准后）

| 指标 | v1（校准前） | v2（校准后） | 变化说明 |
|---|---:|---:|---|
| **误报 / 静默漏判数** | **6**（2 HSTS 误报 + 4 WAF 静默判安全） | **0**（WAF/503/重定向均已修正） | `sqlite.org` 503 HSTS 误报消除；4 处 WAF 拦截从 `not_vuln` 改判 `inconclusive` |
| **超时 / 不可达 / 被封率** | 6 / 20（30%，其中 4 处被静默判 `not_vuln`） | 6 / 20（30%，**6/6 均正确判 `inconclusive`**） | `pku.edu.cn` 重试后恢复；`info.cern.ch` 不可达；4 处 WAF 显式标出 |
| **基线命中率（`.git`）** | 11 / 20（55%） | 12 / 20（60%） | 12 个目标与随机路径基线同 `status + sha256` |

---

## 二、20 目标完整校准表（v2 实测）

| # | 目标 | 类别 | HSTS（v2） | `.git`（v2） | 耗时 | 备注 / 人工核验 |
|---:|---|---|---|---|---:|---|
| 1 | `https://github.com` | 大厂 | `not_vuln` | 404(基线)→`not_vuln` | 4.42s | 正确 |
| 2 | `https://www.aliyun.com` | 大厂 | `confirmed` | 424(WAF)→`inconclusive` | 10.07s | 302→`alibabacloud.com`，最终页确实无 HSTS（真阳性）；`.git` 被 ESA 拦截 |
| 3 | `https://www.cloudflare.com` | 大厂 | `not_vuln` | 403(WAF)→`inconclusive` | 7.93s | v1 误判 `not_vuln`，v2 正确识别 Cloudflare WAF |
| 4 | `https://www.apple.com` | 大厂 | `not_vuln` | 403(WAF)→`inconclusive` | 3.31s | v1 误判 `not_vuln`，v2 正确识别 Shield UI |
| 5 | `https://www.microsoft.com` | 大厂 | `confirmed` | 200(非git)→`inconclusive` | 14.21s | 根路径 AkamaiNetStorage 响应确实无 HSTS（404 边车页有 HSTS） |
| 6 | `https://www.tsinghua.edu.cn` | 中小/高校 | `confirmed` | 404(基线)→`not_vuln` | 1.99s | 真阳性：响应头无 HSTS |
| 7 | `https://www.pku.edu.cn` | 中小/高校 | `not_vuln` | 404(基线)→`not_vuln` | 2.29s | v1 `.git` 不可达，v2 加重试后恢复正常 |
| 8 | `https://www.sqlite.org` | 中小/开源 | `inconclusive` | 503(WAF)→`inconclusive` | 5.04s | v1 因 503 无 HSTS 误报 `confirmed`，v2 正确判 `inconclusive` |
| 9 | `https://www.lua.org` | 中小/开源 | `not_vuln` | 404(基线)→`not_vuln` | 6.24s | 正确 |
| 10 | `https://www.gnu.org` | 中小/开源 | `not_vuln` | 404→`not_vuln` | 4.90s | 正确 |
| 11 | `https://example.com` | 已知测试站 | `confirmed` | 404(基线)→`not_vuln` | 3.78s | 真阳性（标准答案） |
| 12 | `https://info.cern.ch` | 已知测试站 | `inconclusive` | `inconclusive` | 7.93s | 仅支持 HTTP / HTTPS 不可达，正确判 `inconclusive` |
| 13 | `https://badssl.com` | 已知测试站 | `confirmed` | 404(基线)→`not_vuln` | 5.71s | 真阳性（标准答案） |
| 14 | `https://hsts.badssl.com` | 已知测试站 | `not_vuln` | 404(基线)→`not_vuln` | 5.76s | 反向验证通过（标准答案） |
| 15 | `https://httpbin.org` | 已知测试站 | `confirmed` | 404(基线)→`not_vuln` | 4.52s | 真阳性 |
| 16 | `http://example.com` | 特殊（HTTP） | `not_vuln` | 404(基线)→`not_vuln` | 2.60s | 非 HTTPS，HSTS 前置条件生效 |
| 17 | `http://neverssl.com` | 特殊（HTTP） | `not_vuln` | 404(基线)→`not_vuln` | 78.97s | 慢站（重试+超时后成功），验证超时分支 |
| 18 | `https://httpbin.org/redirect/1` | 特殊（跳转） | `confirmed` | 404(基线)→`not_vuln` | 5.59s | 验证 `follow_redirects=True` 与路径解析 |
| 19 | `https://httpbin.org/delay/12` | 特殊（延迟） | `confirmed` | 404(基线)→`not_vuln` | 5.44s | 服务端返回 400（上限 10s），验证不错误拼接 `/` |
| 20 | `https://www.bytedance.com` | 特殊（大厂） | `not_vuln` | 404→`not_vuln` | 6.31s | 正确 |

---

## 三、v1 暴露并已修复的 5 处设计缺陷

1. **WAF / 403 / 424 / 503 静默判 `not_vuln`（最危险）**
   - `cloudflare.com`（403）、`apple.com`（403）、`aliyun.com`（424）、`sqlite.org`（503）全部被 v1 误判为 `not_vuln`。
   - **修复**：新增 `is_waf_or_block()`（状态码 `403/424/429/503/5xx` + WAF 特征词），命中一律判 `inconclusive`。
2. **重定向未跟随（`follow_redirects=False`）**
   - `aliyun.com` 302 跳转未跟随，直接在 302 空响应上判 HSTS。
   - **修复**：显式开启 `follow_redirects=True`，证据记录 `final_url`，并在 `final_url` 上检查协议与响应头。
3. **单一 Demo UA 触发风控 + 无重试**
   - `pku.edu.cn` 单次请求失败直接丢弃。
   - **修复**：引入浏览器 `UA_POOL`，超时调至 `15s`，`fetch()` 支持 `retries=2`。
4. **URL 路径拼接错误**
   - 传入带路径 URL（如 `/delay/12`）时，`check_hsts` 多拼了 `/`，`check_git` 和 `take_baseline` 拼到了子路径下。
   - **修复**：拆出 `ctx.origin = f"{scheme}://{netloc}"`，基线与 `.git` 固定打到站点根路径。
5. **动态错误页长度近似未兜底**
   - 新增 `is_baseline_near()`（与基线长度差 `< 10%` 判 `inconclusive`），避免带时间戳/nonce 的软 404 硬判出错。

---

## 四、回答三个问题（对应 `docs/demo之后.md` §第 3 步）

1. **基线到底多大用？**
   - 本轮 20 个目标中，12 个目标（60%）直接命中精确基线；另有 1 个（`microsoft.com`）因 `.git` 路由与随机路径不同而返回 200，被内容特征 + `inconclusive` 兜底。结论：采集阶段**必须强制存 baseline**（含 `body_sha256` 与 `bytes`）。
2. **报告能不能给人看？**
   - 示例报告：[runs/20261203-035841/report.md](../runs/20261203-035841/report.md)（含 confirmed + inconclusive）与 [runs/20261203-035916/report.md](../runs/20261203-035916/report.md)（含 confirmed + not_vuln）。
   - **待人工确认**：建议发给至少 1 位同事阅读，收集"哪里看不懂 / 信不信"的具体反馈。
3. **哪些抽象多余？**
   - 当前 [demo/preflight.py](../demo/preflight.py) 约 300 行，所有函数均被调用，无多余抽象；暂不引入 YAML 解析、数据库、LLM 与 UI。

---

## 五、阶段验收检查（6 条）

- [x] 20 个目标跑完，统计表填完整
- [x] 大厂目标核验完成（`github`/`cloudflare`/`apple`/`bytedance` HSTS 全为 `not_vuln`；`aliyun`/`microsoft` 经原始响应头核验为真实无 HSTS，非代码误报）
- [x] 至少 1 个真阳性且人工确认过（`tsinghua.edu.cn`、`example.com`、`badssl.com`、`alibabacloud.com` 均已核验原始响应头）
- [x] 误报 ≤ 2 个（v2 为 **0**）
- [x] 超时/被封均判 `inconclusive` 而非 `not_vuln`（6/6 全部正确判 `inconclusive`）
- [ ] **待你完成**：把任一份 `report.md` 给至少 1 个人看过，记录"哪里看不懂"的具体反馈
