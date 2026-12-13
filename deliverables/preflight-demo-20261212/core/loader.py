"""YAML rule loader with strict schema validation."""
from __future__ import annotations

from pathlib import Path
import yaml

from core.judge import STRATEGIES
from core.models import RuleSpec

VALID_TIERS = {"R", "P", "C"}
VALID_SEVERITIES = {"critical", "high", "medium", "low"}
REQUIRED_TOP_KEYS = ("id", "name", "category", "tier", "request", "judge", "constraints")


class RuleSchemaError(ValueError):
    """Raised when a YAML rule file violates the required schema."""


def validate_rule_dict(raw: dict, source: str = "<memory>") -> RuleSpec:
    if not isinstance(raw, dict):
        raise RuleSchemaError(f"{source}: 规则根对象必须是 YAML 映射")

    for k in REQUIRED_TOP_KEYS:
        if k not in raw or raw[k] in (None, "", []):
            raise RuleSchemaError(f"{source}: 缺少必填字段 '{k}'")

    tier = str(raw["tier"]).upper()
    if tier not in VALID_TIERS:
        raise RuleSchemaError(f"{source}: 非法 tier={tier!r}，仅允许 {sorted(VALID_TIERS)}")

    severity = str(raw.get("severity") or raw.get("severity_base") or "").lower()
    if severity not in VALID_SEVERITIES:
        raise RuleSchemaError(f"{source}: 非法 severity={severity!r}，仅允许 {sorted(VALID_SEVERITIES)}")

    req = raw["request"]
    if not isinstance(req, dict) or not req.get("method") or not (req.get("path") or req.get("paths")):
        raise RuleSchemaError(f"{source}: 'request' 必须包含 method 以及 path 或 paths")

    judge = raw["judge"]
    if not isinstance(judge, dict):
        raise RuleSchemaError(f"{source}: 'judge' 必须是映射")
    if "inconclusive" not in judge:
        raise RuleSchemaError(f"{source}: 违反硬规则——judge 必须声明 inconclusive 出口")

    strat = judge.get("strategy")
    if not strat or strat not in STRATEGIES:
        raise RuleSchemaError(f"{source}: 未注册的判定策略 strategy={strat!r}，已注册：{sorted(STRATEGIES)}")

    params = judge.get("params") or {}
    if not isinstance(params, dict):
        raise RuleSchemaError(f"{source}: judge.params 必须是映射")

    return RuleSpec(
        id=str(raw["id"]),
        name=str(raw["name"]),
        category=str(raw["category"]),
        tier=tier,
        severity=severity,
        label=str(raw.get("label") or raw["name"]),
        advice=str(raw.get("advice") or ""),
        request=req,
        strategy=strat,
        params=params,
        constraints=raw["constraints"],
        source_file=source,
    )


def load_rules(rules_dir: Path, rule_ids: list[str] | None = None) -> list[RuleSpec]:
    """加载可执行 YAML 规则（跳过尚无 judge.strategy 的纯文档草案规则，除非显式指定）。"""
    specs: list[RuleSpec] = []
    wanted = set(rule_ids) if rule_ids else None

    for path in sorted(rules_dir.glob("*.yaml")):
        text = path.read_text(encoding="utf-8")
        try:
            raw = yaml.safe_load(text)
        except yaml.YAMLError as e:
            if wanted is not None and path.stem in wanted:
                raise RuleSchemaError(f"{path}: YAML 语法错误: {e}") from e
            continue
        if not isinstance(raw, dict):
            continue
        rid = str(raw.get("id", ""))
        has_strategy = isinstance(raw.get("judge"), dict) and "strategy" in raw["judge"]
        if wanted is not None:
            if rid not in wanted:
                continue
            specs.append(validate_rule_dict(raw, str(path)))
        elif has_strategy:
            specs.append(validate_rule_dict(raw, str(path)))

    if wanted is not None:
        loaded_ids = {s.id for s in specs}
        missing = sorted(wanted - loaded_ids)
        if missing:
            raise RuleSchemaError(f"未找到指定规则：{missing}")

    # 保持稳定执行顺序：非 meta 规则在前，meta.negative.control 放最后
    specs.sort(key=lambda s: (1 if s.id.startswith("meta.") else 0, s.id))
    return specs
