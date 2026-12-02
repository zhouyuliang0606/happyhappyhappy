"""第二层 · 证据包生成（代码，零成本）

把第一层剩下的 PENDING 候选，整理成 LLM 可判的结构化证据包。
对应 PRD §5.6 第二层。

设计要点：
  - 只做"提取与对比"，不做任何判断
  - 每个包必须包含 baseline 对比，否则 LLM 无法排除"这本来就公开"
  - 字段列表要带样本值（前 3 条），否则 LLM 判不出"业务数据 vs 展示数据"

用法：
    python engine/anon_pack.py <matrix.json> <resp_dir> <out_dir>
    python engine/anon_pack.py --from-hard engine/_anon_hard_out.json
"""
import json, os, sys, hashlib, argparse


def digest(b):
    return hashlib.sha256(b).hexdigest()[:16]


def extract_fields(body_text, limit=30):
    """从响应体里抽字段名 + 样本值。真实实现用 JSON 解析；这里兼容纯文本。"""
    fields = {}
    try:
        obj = json.loads(body_text)
    except Exception:
        # 非 JSON：只记长度和是否含关键词
        return {"_raw_len": len(body_text),
                "_has_sql": any(k in body_text for k in ("SQL", "syntax", "ORA-")),
                "_has_stack": any(k in body_text for k in ("at com.", "Traceback", "goroutine"))}
    def walk(o, prefix=""):
        if len(fields) >= limit:
            return
        if isinstance(o, dict):
            for k, v in o.items():
                if isinstance(v, (dict, list)):
                    walk(v, f"{prefix}{k}.")
                else:
                    fields[f"{prefix}{k}"] = str(v)[:60]
        elif isinstance(o, list) and o:
            walk(o[0], prefix.rstrip(".") + "[].")
    walk(obj)
    return fields


def build_pack(row, baseline, resp_body):
    """生成一个判定包。"""
    body = resp_body or ""
    return {
        # ── 接口身份 ───────────────────────────────────────────
        "endpoint": row["path"],
        "method": row.get("method"),
        "params": row.get("params"),
        "probe": row.get("probe"),

        # ── 响应事实（不做判断）────────────────────────────────
        "resp": {
            "status": row.get("status"),
            "bytes": row.get("bytes"),
            "sha256": digest(body.encode()) if body else None,
            "success": row.get("success"),
            "count": row.get("count"),
            "resultObject": row.get("resultObject"),
            "errorMessage": row.get("errorMessage"),
        },

        # ── baseline 对比（LLM 判定 X / C0 的关键）──────────────
        "baseline_diff": {
            "baseline_status": baseline["status"],
            "baseline_bytes": baseline["bytes"],
            "bytes_delta": (row.get("bytes") or 0) - (baseline["bytes"] or 0),
            "same_sha256": None if not body else (digest(body.encode()) == baseline.get("sha256")),
        },

        # ── 数据样本（判 A1/A2 的关键）─────────────────────────
        "fields": extract_fields(body) if body else {},

        # ── 上下文信号（辅助，不参与判定）──────────────────────
        "signals": {
            "is_upload": any(k in row["path"].lower() for k in ("upload", "save", "create", "import")),
            "is_send": any(k in row["path"].lower() for k in ("sms", "code", "send")),
            "path_depth": row["path"].count("/"),
        },
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("matrix", nargs="?")
    ap.add_argument("resp_dir", nargs="?")
    ap.add_argument("out_dir", nargs="?", default="engine/_packs")
    ap.add_argument("--from-hard", help="直接用第一层输出，只处理 PENDING")
    a = ap.parse_args()

    os.makedirs(a.out_dir, exist_ok=True)

    if a.from_hard:
        hard = json.load(open(a.from_hard, encoding="utf-8"))
        pend = [x for x in hard if not x["hard_cls"]]
        print(f"从第一层输出读取：PENDING {len(pend)} 条")
        # 无原始响应时，用空 body 生成占位包（标注缺响应）
        baseline = {"status": 200, "bytes": 103, "sha256": None}
        for x in pend:
            row = {"path": x["path"], "method": "?", "params": "-",
                   "status": 200, "bytes": 0, "success": None, "count": None,
                   "resultObject": None, "errorMessage": None, "probe": "unknown"}
            pack = build_pack(row, baseline, "")
            pack["_missing"] = "无原始响应体，需真实运行时补齐"
            fn = os.path.join(a.out_dir, x["path"].replace("/", "_") + ".json")
            json.dump(pack, open(fn, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print(f"生成 {len(pend)} 个占位包 → {a.out_dir}")
        print("说明：占位包缺 fields 和 sha256，无法判 A1/A2。真实运行时会补齐。")
        return

    rows = json.load(open(a.matrix, encoding="utf-8"))
    print(f"records={len(rows)}  resp_dir={a.resp_dir}")
    print("本模式需要真实响应体目录，样本缺失时请用 --from-hard 看占位包结构。")


if __name__ == "__main__":
    main()
