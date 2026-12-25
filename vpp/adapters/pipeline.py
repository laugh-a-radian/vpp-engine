"""适配流水线：平台导出文件 → 标准输入 → 引擎自检 → 与官方结算单比对。"""

import json
from pathlib import Path
from typing import Dict

from ..config import load_rules
from ..models import LoadPoint
from ..validity import judge_validity
from ..settlement import calc_settlement_by_mode
from .platform_file import PlatformExportAdapter, PlatformSettlementAdapter


def adapt_and_check(
    load_source: str,
    event_json: str,
    rules_json: str,
    preset: str = "standard",
    settlement_source: str = None,
) -> Dict:
    """一行完成：归一化 → 自检 →（可选）与官方结算单比对。"""
    cfg = load_rules(rules_json)
    ares = PlatformExportAdapter().load(load_source, preset=preset)
    if not ares.ok:
        return {"ok": False, "stage": "adapt", "errors": ares.errors, "warnings": ares.warnings}

    points: list[LoadPoint] = ares.points
    with Path(event_json).open("r", encoding="utf-8") as f:
        event = json.load(f)
    from datetime import datetime
    op_day = datetime.strptime(event["operating_day"], "%Y-%m-%d").date()
    t0 = datetime.strptime(event["start_time"], "%H:%M")
    t1 = datetime.strptime(event["end_time"], "%H:%M")
    duration_hours = (t1 - t0).total_seconds() / 3600.0

    validity = judge_validity(
        points, op_day, event["day_type"], event["start_time"],
        event["end_time"], float(event["committed_kw"]), cfg,
    )
    settlement = calc_settlement_by_mode(
        validity.baseline_avg_kw, validity.actual_avg_kw, float(event["committed_kw"]),
        validity.effective_reduction_kw, duration_hours, cfg, event,
    )

    out: Dict = {
        "ok": True,
        "adapt": {"preset": preset, "count": ares.meta.get("count"),
                  "warnings": ares.warnings},
        "validity": {"is_valid": validity.is_valid, "reasons": validity.reasons,
                     "baseline_avg_kw": round(validity.baseline_avg_kw, 4),
                     "actual_avg_kw": round(validity.actual_avg_kw, 4),
                     "avg_response_rate": round(validity.avg_response_rate, 6)},
        "settlement": {"mode": settlement.mode,
                       "subsidy_yuan": round(settlement.subsidy_yuan, 4),
                       "explanation": settlement.explanation},
    }

    if settlement_source:
        sres = PlatformSettlementAdapter().load(settlement_source)
        if not sres.ok:
            out["settlement_compare"] = {"ok": False, "errors": sres.errors}
        else:
            official = sres.meta["normalized"]
            official_yuan = official.get("subsidy_yuan")
            diff = (
                round(settlement.subsidy_yuan - float(official_yuan), 4)
                if official_yuan is not None else None
            )
            out["settlement_compare"] = {
                "ok": True,
                "official": official,
                "our_subsidy_yuan": round(settlement.subsidy_yuan, 4),
                "diff_yuan": diff,
                "note": "差异项请按 RULES.md 对应条款提出复核申请",
            }
    return out
