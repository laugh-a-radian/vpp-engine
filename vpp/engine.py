"""引擎编排：从负荷 CSV + 邀约 JSON 输出完整结算自检报告。"""

import csv
import json
from datetime import datetime
from pathlib import Path
from typing import Dict, List

from .config import load_rules
from .models import LoadPoint
from .validity import judge_validity
from .settlement import calc_settlement_by_mode


def load_load_csv(path: str) -> List[LoadPoint]:
    """读取 15 分钟负荷样本 CSV。

    列：meter_id,timestamp,load_kw,day_type,is_abnormal
      timestamp 格式 YYYY-MM-DD HH:MM
      day_type: workday | nonworkday
      is_abnormal: 0 | 1
    """
    points: List[LoadPoint] = []
    with Path(path).open("r", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        for row in reader:
            points.append(
                LoadPoint(
                    meter_id=row["meter_id"].strip(),
                    timestamp=datetime.strptime(row["timestamp"].strip(), "%Y-%m-%d %H:%M"),
                    load_kw=float(row["load_kw"]),
                    day_type=row.get("day_type", "workday").strip(),
                    is_abnormal=row.get("is_abnormal", "0").strip() in ("1", "true", "True"),
                )
            )
    return points


def run_check(load_csv: str, event_json: str, rules_json: str) -> Dict:
    """执行一次结算自检，返回可序列化的报告字典。"""
    cfg = load_rules(rules_json)
    points = load_load_csv(load_csv)
    with Path(event_json).open("r", encoding="utf-8") as f:
        event = json.load(f)

    op_day = datetime.strptime(event["operating_day"], "%Y-%m-%d").date()
    validity = judge_validity(
        points=points,
        operating_day=op_day,
        day_type=event["day_type"],
        start_time=event["start_time"],
        end_time=event["end_time"],
        committed_kw=float(event["committed_kw"]),
        cfg=cfg,
    )
    t0 = datetime.strptime(event["start_time"], "%H:%M")
    t1 = datetime.strptime(event["end_time"], "%H:%M")
    duration_hours = (t1 - t0).total_seconds() / 3600.0

    settlement = calc_settlement_by_mode(
        baseline_avg_kw=validity.baseline_avg_kw,
        actual_avg_kw=validity.actual_avg_kw,
        committed_kw=float(event["committed_kw"]),
        effective_reduction_kw=validity.effective_reduction_kw,
        duration_hours=duration_hours,
        cfg=cfg,
        event=event,
    )
    return {
        "meta": {
            "region": cfg["region"],
            "rule_name": cfg["rule_name"],
            "status": cfg["status"],
            "settlement_mode": settlement.mode,
            "disclaimer": "本结果用于算法研究与结算自检，非正式结算依据",
        },
        "event": event,
        "validity": {
            "is_valid": validity.is_valid,
            "reasons": validity.reasons,
            "baseline_avg_kw": round(validity.baseline_avg_kw, 4),
            "baseline_max_kw": round(validity.baseline_max_kw, 4),
            "actual_avg_kw": round(validity.actual_avg_kw, 4),
            "actual_max_kw": round(validity.actual_max_kw, 4),
            "avg_response_rate": round(validity.avg_response_rate, 6),
            "min_point_response_rate": round(validity.min_point_response_rate, 6),
            "effective_reduction_kw": round(validity.effective_reduction_kw, 4),
            "is_noncompliance": validity.is_noncompliance,
            "points": [
                {
                    "time": p.time,
                    "baseline_kw": round(p.baseline_kw, 4),
                    "actual_kw": round(p.actual_kw, 4),
                    "reduction_kw": round(p.reduction_kw, 4),
                    "point_response_rate": round(p.point_response_rate, 6),
                }
                for p in validity.points
            ],
        },
        "settlement": {
            "mode": settlement.mode,
            "response_power_kw": round(settlement.response_power_kw, 4),
            "response_power_ratio": round(settlement.response_power_ratio, 6),
            "power_coefficient": settlement.power_coefficient,
            "subsidy_standard": settlement.subsidy_standard,
            "duration_coefficient": settlement.duration_coefficient,
            "subsidy_yuan": round(settlement.subsidy_yuan, 4),
            "explanation": settlement.explanation,
        },
    }
