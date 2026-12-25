"""响应有效性判定：兼容重庆四条判定与广州/江苏两条判定，参数来自配置。

重庆口径（4 条同时满足）：
  1) 实际平均负荷 < 基线平均负荷
  2) 实际最大负荷 <= 基线最大负荷
  3) P 点负荷响应率 >= 阈值（逐时刻点下调负荷 / 中标调节量）
  4) 平均负荷响应率 >= 阈值

广州/江苏口径（2 条同时满足）：
  1) 实际最大负荷 <= 基线最大负荷（填谷为最小负荷 >= 基线最小）
  2) 平均下调比例 >= 下限（如 80%），且按上限（如 120%）封顶
"""

from typing import Dict, List

from .models import IntervalPoint, LoadPoint, ValidityResult
from .baseline import compute_baseline_curve


def judge_validity(
    points: List[LoadPoint],
    operating_day,
    day_type: str,
    start_time: str,
    end_time: str,
    committed_kw: float,
    cfg: Dict,
) -> ValidityResult:
    v = cfg["validity"]
    curve = compute_baseline_curve(
        points, operating_day, day_type, start_time, end_time, cfg
    )

    actual: Dict[str, float] = {}
    for pt in points:
        if pt.day == operating_day and pt.time_str in curve:
            actual[pt.time_str] = actual.get(pt.time_str, 0.0) + pt.load_kw
    if set(actual.keys()) != set(curve.keys()):
        raise ValueError("运行日实际负荷时刻点与基线时刻点不匹配")

    interval_points: List[IntervalPoint] = []
    for ts in sorted(curve.keys()):
        b = curve[ts]
        a = actual[ts]
        reduction = b - a
        rate = reduction / committed_kw
        interval_points.append(IntervalPoint(ts, b, a, reduction, rate))

    b_avg = sum(curve.values()) / len(curve)
    b_max = max(curve.values())
    a_avg = sum(actual.values()) / len(actual)
    a_max = max(actual.values())
    avg_reduction = b_avg - a_avg
    avg_rate = avg_reduction / committed_kw
    min_point_rate = min(ip.point_response_rate for ip in interval_points)

    avg_rate_min = v.get("avg_response_rate_min", v.get("response_ratio_min", 0.80))
    point_rate_min = v.get("point_response_rate_min")

    reasons: List[str] = []
    if v.get("require_avg_lt_baseline_avg", True) and not (a_avg < b_avg):
        reasons.append("条件1不满足：实际平均负荷未低于基线平均负荷")
    if v.get("require_max_le_baseline_max", True) and not (a_max <= b_max):
        reasons.append("条件2不满足：实际最大负荷超过基线最大负荷")
    if point_rate_min is not None and min_point_rate < point_rate_min:
        reasons.append(
            f"条件3不满足：最小 P 点响应率 {min_point_rate:.2%} < {point_rate_min:.0%}"
        )
    if avg_rate < avg_rate_min:
        reasons.append(
            f"条件4不满足：平均负荷响应率 {avg_rate:.2%} < {avg_rate_min:.0%}"
        )

    er = v["effective_load_rule"]
    cap_mode = er.get("cap_mode", "commit_cap")
    if cap_mode == "ratio_cap":
        cap_ratio = er["high_rate"]
        effective_reduction = (
            min(avg_reduction, committed_kw * cap_ratio)
            if avg_rate >= er["low_rate"]
            else 0.0
        )
    else:
        if avg_rate > er["high_rate"]:
            effective_reduction = committed_kw
        elif avg_rate >= er["low_rate"]:
            effective_reduction = avg_reduction
        else:
            effective_reduction = 0.0

    nc_threshold = v.get(
        "noncompliance_threshold",
        v.get("valid_hour_ratio_annual_min", v["effective_load_rule"]["low_rate"]),
    )
    is_noncompliance = (avg_reduction / committed_kw) < nc_threshold

    return ValidityResult(
        is_valid=(len(reasons) == 0),
        reasons=reasons,
        baseline_avg_kw=b_avg,
        baseline_max_kw=b_max,
        actual_avg_kw=a_avg,
        actual_max_kw=a_max,
        avg_response_rate=avg_rate,
        min_point_response_rate=min_point_rate,
        effective_reduction_kw=effective_reduction,
        is_noncompliance=is_noncompliance,
        points=interval_points,
    )
