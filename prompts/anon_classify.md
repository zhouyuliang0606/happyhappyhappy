# 第三层 · 语义分级契约（LLM）

> 对应 PRD §5.6 第三层。**这不是提示词，是输入输出契约。**
> 调用方（代码）负责构造证据包，LLM 只做分级，输出必须可校验。

---

## 一、你判什么，不判什么

| 可以判 | 不可以判 |
|---|---|
| 返回的数据是**业务数据**还是**展示数据**（A1 / A2） | 这条**是不是漏洞** |
| 被挡是**机制正常**还是**机制有缺陷**（C0 / C2） | 严重等级（severity） |
| 上传是**落地成功**还是**未落地**（B1 / B0） | 影响有多大 |
| 空操作、跳转这类特殊形态怎么归类 | 要不要修 |

**你只回答“这条证据说明什么”，不回答“存不存在漏洞”。** 存在性由规则 + 证据链决定。

---

## 二、输入（代码会给你的结构）

```json
{
  "endpoint": "bxg_anon/common/collegesList",
  "method": "POST",
  "params": "{\"collegeName\": \"河南\"}",
  "probe": "业务关键词",
  "resp": {
    "status": 200, "bytes": 25154, "sha256": "a1b2c3d4e5f6a7b8",
    "success": true, "count": 75, "resultObject": "list", "errorMessage": ""
  },
  "baseline_diff": {
    "baseline_status": 200, "baseline_bytes": 103,
    "bytes_delta": 25051, "same_sha256": false
  },
  "fields": {
    "0.id": "1001", "0.name": "郑州大学", "0.province": "河南",
    "0.isParent": "true", "0.sort": "1"
  },
  "signals": {"is_upload": false, "is_send": false, "path_depth": 2}
}
```

**如果 `fields` 为空或 `_missing` 字段存在** → 直接输出 `inconclusive`，理由"缺响应体，无法判断数据性质"。

---

## 三、输出（必须是这个 JSON，不接受其他格式）

```json
{
  "class": "A1",
  "why": "返回 75 条高校字典，字段含 id/name/province，可被匿名枚举后用于撞库或定向钓鱼",
  "evidence_fields": ["0.id", "0.name", "0.province"],
  "confidence": "high",
  "need_more": null
}
```

| 字段 | 约束 |
|---|---|
| `class` | 只能是 `A1` / `A2` / `B0` / `B1` / `C0` / `C2` / `inconclusive` |
| `why` | **必须引用具体字段或具体行为**，不能写"看起来像业务数据" |
| `evidence_fields` | 支撑判断的字段名列表；判 A2/B0/C0 时也要给（说明"为什么没价值"） |
| `confidence` | `high` / `medium` / `low`；`low` 时 `need_more` 必须写缺什么 |
| `need_more` | 缺什么才能判；`confidence=low` 时必填 |

---

## 四、六类判定标准

### A1 · 匿名可读业务数据

**判据**：`count > 0` 且数据含**用户维度**或**可枚举业务对象**。

- 含 `userId` / `ownerId` / `studentId` / `phone` / `idCard` 等身份字段 → A1
- 是可枚举的业务对象：订单、课程资源、知识节点、财务记录 → A1
- 例：`collegesList`（高校字典，可枚举后撞库）→ A1

### A2 · 匿名可读展示/配置数据

**判据**：`count > 0` 但数据是**公开性质的展示内容**。

- banner、公告、分类导航、字典项（无用户维度）
- 被爬走不产生危害（本来就是给访客看的）
- 例：`course/categoryList`（20 个课程分类）、`home/banner`（3 条图片）→ A2

**边界**：如果字典能被用来**枚举他人账号/订单**（如高校字典 → 撞库），判 A1 不判 A2。

### B1 · 有副作用且落地

**判据**：`signals.is_upload = true` 且响应含落地标识（`attId` / `url` / `fileName` / `id`）。

### B0 · 有副作用未落地

**判据**：upload 类但落地字段为 `null`；**注意**：`file_path:null` 若带出内部包名/路径，判 B0 并注明"信息泄露"。

### C0 · 被挡且机制正常

**判据**：`success=false` + `errorMessage` 非空，且**无频控/验证码缺陷迹象**。

### C2 · 被挡但机制有缺陷

**判据**（任一）：
- `success=false` 但错误信息含 `验证码/频繁/次数/限制`
- 是 sendSms/sendCode 类且连续 5 次全部 `success=true`
- 错误计数不随失败递增（需代码提供 5 次连发结果）

**C0 与 C2 可以同时成立**：输出 `primary` + `secondary_vuln` 两个字段。

---

## 五、三个反例（判错的样子）

| 错误输出 | 为什么错 |
|---|---|
| `{"class":"A1","why":"看起来像业务数据"}` | 没引用字段，不可校验 |
| `{"class":"A1","why":"返回了75条，含id和name","evidence_fields":[]}` | 有 why 但无字段列表 |
| `{"class":"confirmed"}` | 越界：你只能给分类，不能给定性 |

---

## 六、调用方的校验（不通过就丢弃）

```python
def validate(out, pack):
    if out.get("class") not in {"A1","A2","B0","B1","C0","C2","inconclusive"}:
        return False, "class 越界"
    if not out.get("why") or len(out["why"]) < 15:
        return False, "why 缺失或过短"
    if not out.get("evidence_fields"):
        return False, "缺 evidence_fields"
    if out.get("confidence") == "low" and not out.get("need_more"):
        return False, "low 置信度必须写缺什么"
    if "_missing" in pack and out["class"] != "inconclusive":
        return False, "缺响应体却给了具体分类"
    return True, "ok"
```

**校验不通过 = 丢弃该条**，不重试、不猜测，进人工队列。
