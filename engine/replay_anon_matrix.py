"""回放验证：用规则逻辑重判 anon-matrix.json，与人工分类比对。

目的：量化"规则能不能复现人工判定" —— 这就是回归集要的一致率。
零风险：不发包，只用历史响应样本。

用法:
    python engine/replay_anon_matrix.py [matrix.json]
"""
import json, collections, sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(errors="replace")

P = (
    sys.argv[1]
    if len(sys.argv) > 1
    else r"D:\我的文档\deepseek-harness\default-workspace\runs\anon-matrix.json"
)
rows = json.load(open(P, encoding="utf-8"))

# 基线：X 类（未部署）的典型字节数，取众数
bytes_mode = collections.Counter(r["bytes"] for r in rows).most_common(1)[0][0]
print(f"records={len(rows)}  baseline_bytes(mode)={bytes_mode}\n")


def classify_v1(r):
    """v1：4 类（我原来的规则）"""
    err = (r.get("errorMessage") or "").strip()
    ok = r.get("success")
    cnt = r.get("count")
    cnt = int(cnt) if str(cnt).isdigit() else 0
    if r["bytes"] == bytes_mode:
        return "X"
    if ok is False:
        return "C0"
    if ok is True and cnt > 0:
        return "A1"
    if ok is True and cnt == 0:
        return "A0"
    return "?"


def classify_v2(r):
    """v2：8 类（对齐人工分类的二维体系）"""
    err = (r.get("errorMessage") or "").strip()
    ok = r.get("success")
    cnt = r.get("count")
    cnt = int(cnt) if str(cnt).isdigit() else 0
    path = r["path"].lower()

    # 1) 未部署
    if r["bytes"] == bytes_mode:
        return "X"

    # 2) 有副作用：上传类
    if "upload" in path:
        # 落地成功（返回 attId/url）vs 未落地（file_path:null）
        note = (r.get("note") or "")
        if "attId" in note or "url" in note and "null" not in note:
            return "B1"
        return "B0"

    # 3) 被挡：区分验证码/频控类
    if ok is False:
        if any(k in err for k in ("验证码", "频繁", "次数", "限制")):
            return "C2"
        return "C0"

    # 4) 有数据：区分业务数据 vs 配置展示数据
    if ok is True and cnt > 0:
        if path.count("/") >= 2 and not any(
            k in path for k in ("banner", "category", "dict", "config", "advert")
        ):
            return "A1"
        return "A2"

    return "A0"


def score(fn, name):
    agree = 0
    detail = []
    for r in rows:
        got = fn(r)
        want = r.get("cls")
        if got == want:
            agree += 1
        else:
            detail.append((r["path"][:46], want, got, r.get("note", "")[:40]))
    rate = agree / len(rows) * 100
    print(f"{name}: 一致 {agree}/{len(rows)} = {rate:.1f}%")
    return rate, detail


r1, d1 = score(classify_v1, "v1（4 类，我原来的规则）")
print()
r2, d2 = score(classify_v2, "v2（8 类，对齐你的二维体系）")
print()

# 混淆矩阵（v2）
print("=== v2 混淆（人工 → 规则）===")
conf = collections.Counter((r.get("cls"), classify_v2(r)) for r in rows)
for (want, got), n in sorted(conf.items(), key=lambda x: -x[1]):
    mark = "  " if want == got else "[X]"
    print(f"{mark} {want:3s} → {got:3s}  {n}")

print("\n=== v1 主要误差来源 ===")
c1 = collections.Counter((w, g) for _, w, g, _ in d1)
for (w, g), n in c1.most_common(8):
    print(f"  {w:3s} → {g:3s}  {n}")

print("\n=== v2 剩余误差（前 6 条）===")
for p, w, g, note in d2[:6]:
    print(f"  {p:46s} 人工={w:3s} 规则={g:3s}  {note}")
