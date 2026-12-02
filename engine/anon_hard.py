"""第一层 · 硬排除（规则，零成本，必须 100% 可复现）

只判"可枚举的否定条件"，判不了的一律标 PENDING 交给第二层。
本文件对应 PRD §5.6 第一层 + rules/recon.anon.classify.yaml 的 judge 前半部分。

用法：
    python engine/anon_hard.py <matrix.json> [--baseline-bytes N]

输出：
    逐条分类（X/A0/C0/PENDING）+ 统计 + 与人工标注的一致率
"""
import json, sys, argparse, collections

THROTTLE_KW = ("验证码", "频繁", "次数", "限制", "稍后", "冷却")
UPLOAD_KW = ("upload", "save", "create", "import")


def load_baseline(rows, hint=None):
    """基线：未部署路径的响应特征。

    真实实现必须用 body_sha256。样本缺 sha256，这里降级为 status+bytes，
    并在每条判定里标注降级，避免把降级结果当成硬结论。
    """
    if hint:
        return {"status": 200, "bytes": hint, "sha256": None}
    mode = collections.Counter(r["bytes"] for r in rows).most_common(1)[0][0]
    return {"status": 200, "bytes": mode, "sha256": None}


def hard_classify(r, bl):
    """返回 (cls, reason, degraded)。cls=None 表示交给下一层。"""
    err = (r.get("errorMessage") or "").strip()
    ok = r.get("success")
    raw = r.get("count")
    cnt = int(raw) if str(raw).strip().isdigit() else None
    path = (r.get("path") or "").lower()
    degraded = False

    # ── 1) X 未部署：与基线同响应 ──────────────────────────────────
    if r["status"] == bl["status"] and r["bytes"] == bl["bytes"]:
        degraded = bl["sha256"] is None
        return "X", f"status={r['status']} bytes={r['bytes']} 与基线全等", degraded

    # ── 2) B 类优先排除出硬判（需要判断副作用是否落地）────────────
    if any(k in path for k in UPLOAD_KW):
        return None, "upload/save 类，需判断副作用是否落地", False

    # ── 3) A0 空列表 ────────────────────────────────────────────
    if ok is True and cnt == 0 and str(r.get("resultObject")) == "list":
        return "A0", "success=true count=0 resultObject=list", False

    # ── 4) C0 被挡（且不含频控关键词，否则可能是 C2）─────────────
    if ok is False and err:
        if any(k in err for k in THROTTLE_KW):
            return None, f"疑似 C2（频控/验证码类）: {err[:20]}", False
        return "C0", f"success=false + errorMessage={err[:20]}", False

    # ── 5) 其余交给语义层 ───────────────────────────────────────
    return None, "需语义判断（A1/A2 / B0/B1 / C0/C2）", False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("matrix")
    ap.add_argument("--baseline-bytes", type=int)
    a = ap.parse_args()

    rows = json.load(open(a.matrix, encoding="utf-8"))
    bl = load_baseline(rows, a.baseline_bytes)
    print(f"records={len(rows)}  baseline: status={bl['status']} bytes={bl['bytes']} "
          f"sha256={'有' if bl['sha256'] else '缺（降级判定）'}\n")

    out = []
    for r in rows:
        cls, reason, deg = hard_classify(r, bl)
        out.append({"path": r["path"], "hard_cls": cls, "reason": reason,
                    "degraded": deg, "human_cls": r.get("cls")})

    hard = [x for x in out if x["hard_cls"]]
    pend = [x for x in out if not x["hard_cls"]]

    # 一致率：只看硬判部分
    agree = sum(1 for x in hard if x["hard_cls"] == x["human_cls"])
    print(f"=== 第一层结果 ===")
    print(f"硬判 {len(hard)}/{len(out)} = {len(hard)/len(out)*100:.1f}%  "
          f"交下一层 {len(pend)} ({len(pend)/len(out)*100:.1f}%)")
    print(f"硬判准确率: {agree}/{len(hard)} = {agree/len(hard)*100:.1f}%\n")

    print("=== 硬判分布（规则 → 人工对比）===")
    for (h, m), n in sorted(collections.Counter(
            (x["hard_cls"], x["human_cls"]) for x in hard).items(), key=lambda z: -z[1]):
        mark = "  " if h == m else "XX"
        print(f"{mark} 规则={h:3s} 人工={m:3s}  {n}")

    print(f"\n=== 交给语义层的 {len(pend)} 条（前 12）===")
    for x in pend[:12]:
        print(f"  {x['path'][:42]:42s} 人工={x['human_cls']:3s}  {x['reason']}")

    if any(x["degraded"] for x in hard):
        n = sum(1 for x in hard if x["degraded"])
        print(f"\n[WARN] {n} 条 X 类判定是降级的（缺 body_sha256）。"
              f"真实实现必须补 sha256，否则 bytes 相同的 C0 会被误判为 X。")

    json.dump(out, open("engine/_anon_hard_out.json", "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    print(f"\n明细写入 engine/_anon_hard_out.json")


if __name__ == "__main__":
    main()
