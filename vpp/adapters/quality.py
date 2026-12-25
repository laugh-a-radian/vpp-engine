"""数据质量校验：对齐 15 分钟采样、缺口检测、异常值与日类型推断。"""

from collections import defaultdict
from datetime import timedelta
from typing import Dict, List

from ..models import LoadPoint


def check_quality(points: List[LoadPoint], interval_minutes: int = 15) -> Dict:
    """返回质量报告（warnings / errors）。不修改原始数据。"""
    warnings: List[str] = []
    errors: List[str] = []

    if not points:
        errors.append("无负荷样本")
        return {"warnings": warnings, "errors": errors}

    # 负值 / 非数值 / 非 15 分钟整点
    by_meter: Dict[str, List[LoadPoint]] = defaultdict(list)
    for p in points:
        if p.load_kw < 0:
            errors.append(f"{p.meter_id} {p.timestamp:%Y-%m-%d %H:%M} 负荷为负: {p.load_kw}")
        if p.timestamp.minute % interval_minutes != 0 or p.timestamp.second != 0:
            warnings.append(
                f"{p.meter_id} {p.timestamp:%Y-%m-%d %H:%M} 非 {interval_minutes} 分钟整点"
            )
        by_meter[p.meter_id].append(p)

    # 重复点
    for mid, pts in by_meter.items():
        seen = set()
        for p in pts:
            if p.timestamp in seen:
                errors.append(f"{mid} {p.timestamp:%Y-%m-%d %H:%M} 重复采集点")
            seen.add(p.timestamp)

    # 采样缺口（同一户号相邻点间隔 > 采样间隔）
    step = timedelta(minutes=interval_minutes)
    for mid, pts in by_meter.items():
        ordered = sorted(pts, key=lambda x: x.timestamp)
        for a, b in zip(ordered, ordered[1:]):
            gap = b.timestamp - a.timestamp
            if gap > step:
                warnings.append(
                    f"{mid} {a.timestamp:%m-%d %H:%M}→{b.timestamp:%m-%d %H:%M} "
                    f"采样缺口 {int(gap.total_seconds()/60)} 分钟"
                )

    # 日类型一致性（同一天不应同时标 workday 与 nonworkday）
    day_types: Dict = defaultdict(set)
    for p in points:
        day_types[p.day].add(p.day_type)
    for d, types in day_types.items():
        if len(types) > 1:
            warnings.append(f"{d} 日类型标注不一致: {types}")

    return {"warnings": warnings, "errors": errors}
