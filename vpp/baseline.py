"""基线负荷计算（按重庆已核实口径，参数全部来自配置）。

口径来源：重庆市需求响应及应急响应实施方案（详见 RULES.md）
- 基线日：运行日为工作日取前 3 个工作日，非工作日取前 2 个非工作日；
          遇非正常日（有序用电、需求响应、调节量交易等）顺延。
- 每时刻点基线 = 基线日同一采集时刻点对应的 15 分钟负荷样本均值。
- 聚合单元基线 = 各聚合资源电力营销户号负荷叠加。
"""

from datetime import date, datetime, timedelta
from typing import Dict, List, Optional

from .models import LoadPoint


def _day_type_of(day: date, points: List[LoadPoint]) -> str:
    """从样本推断某日的日类型（工作日/非工作日）。"""
    for pt in points:
        if pt.day == day:
            return pt.day_type
    return "workday" if day.weekday() < 5 else "nonworkday"


def _is_abnormal_day(day: date, points: List[LoadPoint]) -> bool:
    """某日是否被标记为非正常日（任一样本标记即为非正常日）。"""
    return any(pt.day == day and pt.is_abnormal for pt in points)


def select_baseline_days(
    operating_day: date,
    day_type: str,
    points: List[LoadPoint],
    cfg: Dict,
) -> List[date]:
    """按口径向前选取基线日，跳过非正常日并顺延。"""
    b = cfg["baseline"]
    need = (
        b["workday_lookback_days"]
        if day_type == "workday"
        else b["nonworkday_lookback_days"]
    )
    target = "workday" if day_type == "workday" else "nonworkday"
    selected: List[date] = []
    cursor = operating_day - timedelta(days=1)
    guard = 0
    while len(selected) < need and guard < 90:
        guard += 1
        if _day_type_of(cursor, points) != target:
            cursor -= timedelta(days=1)
            continue
        if b["exclude_abnormal_days"] and _is_abnormal_day(cursor, points):
            cursor -= timedelta(days=1)
            continue
        selected.append(cursor)
        cursor -= timedelta(days=1)
    if len(selected) < need:
        raise ValueError(
            f"无法凑齐 {need} 个有效基线日（运行日 {operating_day}, 类型 {day_type}）"
        )
    return selected


def compute_baseline_curve(
    points: List[LoadPoint],
    operating_day: date,
    day_type: str,
    start_time: str,
    end_time: str,
    cfg: Dict,
) -> Dict[str, float]:
    """返回调节时段内每个时刻点的基线负荷（kW），键为 'HH:MM'。

    聚合口径：先按 (日期, 时刻) 将各户号负荷叠加，再对基线日取均值。
    """
    baseline_days = select_baseline_days(operating_day, day_type, points, cfg)
    baseline_set = set(baseline_days)

    # 按 (day, HH:MM) 聚合所有户号负荷
    agg: Dict[tuple, float] = {}
    for pt in points:
        key = (pt.day, pt.time_str)
        agg[key] = agg.get(key, 0.0) + pt.load_kw

    step = cfg["sampling"]["interval_minutes"]
    t = datetime.strptime(start_time, "%H:%M")
    t_end = datetime.strptime(end_time, "%H:%M")
    curve: Dict[str, float] = {}
    while t < t_end:
        ts = t.strftime("%H:%M")
        samples = [agg[(d, ts)] for d in baseline_days if (d, ts) in agg]
        # 口径：无法获取某基线日该时刻样本则跳过；若完全无样本则报错
        if not samples:
            raise ValueError(f"基线日 {baseline_set} 在时刻 {ts} 无负荷样本")
        curve[ts] = sum(samples) / len(samples)
        t += timedelta(minutes=step)
    return curve
