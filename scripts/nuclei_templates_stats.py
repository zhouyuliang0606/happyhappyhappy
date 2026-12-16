#!/usr/bin/env python3
"""统计 nuclei-templates YAML 快照，核对 PRD v1.11 的模板三级口径。

用法:
    python scripts/nuclei_templates_stats.py --root C:\\Users\\zhouy\\nuclei-templates
只读扫描本地目录，不联网、不执行模板。
"""
from __future__ import annotations

import argparse
import json
import os
from collections import Counter
from datetime import datetime
from pathlib import Path

import yaml

try:
    LOADER = yaml.CSafeLoader
except AttributeError:
    LOADER = yaml.SafeLoader

EXCLUDE_TAGS = {"intrusive", "bruteforce", "fuzz", "dos", "spray", "blind"}
SEVERITIES = ["critical", "high", "medium", "low", "info", "unknown"]
REGISTRY_DIRS = [
    "http/misconfiguration",
    "http/vulnerabilities",
    "http/default-logins",
    "http/exposed-panels",
    "dast",
]
INTERNAL_DIRS = [
    "http/misconfiguration",
    "http/vulnerabilities",
    "http/exposures",
    "http/default-logins",
    "dast/vulnerabilities",
]


def normalize_tags(raw: object) -> set[str]:
    if raw is None:
        return set()
    if isinstance(raw, str):
        raw = raw.replace(",", " ").split()
    if isinstance(raw, (list, tuple, set)):
        return {str(item).strip().lower() for item in raw if str(item).strip()}
    return set()


def load_meta(path: Path) -> dict:
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
        data = yaml.load(text, Loader=LOADER)
    except Exception as exc:  # noqa: BLE001 - 统计脚本需要跳过坏文件
        return {"error": str(exc)[:120]}
    if not isinstance(data, dict):
        return {"error": "not-a-mapping"}
    info = data.get("info") if isinstance(data.get("info"), dict) else {}
    return {
        "id": data.get("id"),
        "severity": str(info.get("severity") or "unknown").strip().lower(),
        "tags": normalize_tags(info.get("tags")),
    }


def in_dirs(rel: str, dirs: list[str]) -> bool:
    return any(rel == d or rel.startswith(d + "/") for d in dirs)


def summarize(root: Path) -> dict:
    yaml_files = sorted(
        p for p in root.rglob("*")
        if p.is_file()
        and p.suffix.lower() in (".yaml", ".yml")
        and not any(part.startswith(".") for part in p.relative_to(root).parts)
    )
    top_counts: Counter = Counter()
    http_sub_counts: Counter = Counter()
    dast_sub_counts: Counter = Counter()
    severity_counts: Counter = Counter()
    tag_counts: Counter = Counter()
    excluded_tag_counts: Counter = Counter()
    parse_errors: list[dict] = []
    records: list[dict] = []

    for path in yaml_files:
        rel = path.relative_to(root).as_posix()
        parts = rel.split("/")
        top_counts[parts[0]] += 1
        if parts[0] == "http" and len(parts) > 2:
            http_sub_counts[parts[1]] += 1
        if parts[0] == "dast" and len(parts) > 2:
            dast_sub_counts[parts[1]] += 1
        meta = load_meta(path)
        if "error" in meta:
            parse_errors.append({"path": rel, "error": meta["error"]})
            severity_counts["unknown"] += 1
            continue
        severity_counts[meta["severity"]] += 1
        for tag in meta["tags"]:
            tag_counts[tag] += 1
            if tag in EXCLUDE_TAGS:
                excluded_tag_counts[tag] += 1
        records.append({
            "rel": rel,
            "severity": meta["severity"],
            "tags": sorted(meta["tags"]),
        })

    def filter_stats(dirs: list[str], dirs_name: str) -> dict:
        in_scope = [r for r in records if in_dirs(r["rel"], dirs)]
        no_tags = [r for r in in_scope if not (set(r["tags"]) & EXCLUDE_TAGS)]
        low_plus = [r for r in no_tags if r["severity"] in ("critical", "high", "medium", "low")]
        return {
            "dirs": dirs,
            "dirs_name": dirs_name,
            "in_dirs": len(in_scope),
            "after_exclude_tags": len(no_tags),
            "after_exclude_tags_and_info": len(low_plus),
            "by_dir": dict(sorted(Counter(
                next((d for d in dirs if r["rel"] == d or r["rel"].startswith(d + "/")), "other")
                for r in no_tags
            ).items())),
            "severity_after_exclude_tags": dict(sorted(Counter(r["severity"] for r in no_tags).items())),
        }

    total = len(yaml_files)
    registry = filter_stats(REGISTRY_DIRS, "工具注册表目录口径（含 exposed-panels + 全部 dast）")
    internal = filter_stats(INTERNAL_DIRS, "docs/internal 目录口径（含 exposures + dast/vulnerabilities）")

    return {
        "root": str(root),
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "total_yaml_files": total,
        "parse_errors": len(parse_errors),
        "parse_error_samples": parse_errors[:5],
        "by_top_dir": dict(sorted(top_counts.items(), key=lambda kv: -kv[1])),
        "http_subdirs": dict(sorted(http_sub_counts.items(), key=lambda kv: -kv[1])),
        "dast_subdirs": dict(sorted(dast_sub_counts.items(), key=lambda kv: -kv[1])),
        "severity_all": {s: severity_counts.get(s, 0) for s in SEVERITIES if severity_counts.get(s, 0)},
        "excluded_tag_hits": dict(sorted(excluded_tag_counts.items(), key=lambda kv: -kv[1])),
        "top_tags": dict(tag_counts.most_common(20)),
        "filters": {"registry_dirs": registry, "internal_dirs": internal},
    }


def build_md(data: dict) -> str:
    reg = data["filters"]["registry_dirs"]
    internal = data["filters"]["internal_dirs"]
    total = data["total_yaml_files"]
    lines = [
        f"# nuclei-templates YAML 快照统计（{data['generated_at'][:10]}）",
        "",
        f"> 快照目录：`{data['root']}` ｜ 脚本：`scripts/nuclei_templates_stats.py` ｜ 只读扫描，不联网",
        f"> YAML 文件总数：**{total}**（已排除 .github 等隐藏文件）｜ 解析失败：{data['parse_errors']} ｜ "
        f"PRD v1.11 口径对照：全量 14,057 → 候选池 3,205（22.8%）→ 默认执行集约 800（规划估算）",
        "",
        "## 1. 按顶层目录",
        "",
        "| 目录 | 数量 | 占比 |",
        "|---|---:|---:|",
    ]
    for name, count in data["by_top_dir"].items():
        lines.append(f"| `{name}` | {count} | {count / total * 100:.1f}% |")
    lines += ["", "### http 子目录（前 20）", "", "| 子目录 | 数量 |", "|---|---:|"]
    for name, count in list(data["http_subdirs"].items())[:20]:
        lines.append(f"| `http/{name}` | {count} |")

    lines += [
        "",
        "## 2. 模板 severity（全量）",
        "",
        "| severity | 数量 | 占比 |",
        "|---|---:|---:|",
    ]
    for name, count in data["severity_all"].items():
        lines.append(f"| {name} | {count} | {count / total * 100:.1f}% |")

    lines += [
        "",
        "## 3. PRD 三级口径核验（按目录 + tag 排除）",
        "",
        f"排除 tag：`{', '.join(sorted(EXCLUDE_TAGS))}`",
        "",
        "| 口径 | 目录内 | 排除 tag 后 | 再去掉 info |",
        "|---|---:|---:|---:|",
        f"| 工具注册表五目录 | {reg['in_dirs']} | {reg['after_exclude_tags']} | {reg['after_exclude_tags_and_info']} |",
        f"| 内部清单五目录 | {internal['in_dirs']} | {internal['after_exclude_tags']} | {internal['after_exclude_tags_and_info']} |",
        "",
        "**工具注册表五目录（排除 tag 后）按目录分布**："
        + json.dumps(reg["by_dir"], ensure_ascii=False),
        "",
        "**内部清单五目录（排除 tag 后）按目录分布**："
        + json.dumps(internal["by_dir"], ensure_ascii=False),
        "",
        "## 4. 被排除 tag 命中",
        "",
        "| tag | 模板数 |",
        "|---|---:|",
    ]
    for name, count in data["excluded_tag_hits"].items():
        lines.append(f"| `{name}` | {count} |")
    lines += [
        "",
        "## 5. 说明",
        "",
        f"- 本机快照共 {total} 个 YAML，与 PRD v1.11 的 14,057 不同源于快照时间差；"
        "口径比例以本次实测为准。",
        "- `~800` 默认执行集是规划估算（还需按技术栈交叉筛选 exposed-panels），"
        "本次未执行 nuclei 引擎（本机无 nuclei 二进制）。",
        "- 候选池用于可选扫描与新颖度反查，不直接等同默认执行集。",
        "",
    ]
    return "\n".join(lines)


def main() -> int:
    default_root = os.environ.get("NUCLEI_TEMPLATES_DIR", r"C:\Users\zhouy\nuclei-templates")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", default=default_root, help="nuclei-templates 目录")
    parser.add_argument("--out-dir", default=str(Path(__file__).resolve().parent.parent / "calib"))
    args = parser.parse_args()
    root = Path(args.root)
    if not root.is_dir():
        parser.error(f"目录不存在: {root}")

    data = summarize(root)
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    date_str = data["generated_at"][:10]
    json_path = out_dir / f"nuclei-templates-stats-{date_str}.json"
    md_path = out_dir / f"nuclei-templates-stats-{date_str}.md"
    json_path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    md_path.write_text(build_md(data), encoding="utf-8")
    reg = data["filters"]["registry_dirs"]
    print(f"[nuclei] total_yaml={data['total_yaml_files']} parse_errors={data['parse_errors']}")
    print(f"[nuclei] registry_dirs: in={reg['in_dirs']} no_tags={reg['after_exclude_tags']} low+={reg['after_exclude_tags_and_info']}")
    print(f"[nuclei] data -> {json_path}")
    print(f"[nuclei] report -> {md_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
