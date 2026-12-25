"""核心数据模型（dataclass，零第三方依赖）。"""

from dataclasses import dataclass, field
from datetime import date, datetime
from typing import List, Dict


@dataclass
class LoadPoint:
    """一个 15 分钟采集时刻点的负荷样本。"""

    meter_id: str
    timestamp: datetime
    load_kw: float
    day_type: str = "workday"          # workday | nonworkday
    is_abnormal: bool = False          # 有序用电/需求响应等非正常日

    @property
    def day(self) -> date:
        return self.timestamp.date()

    @property
    def time_str(self) -> str:
        return self.timestamp.strftime("%H:%M")


@dataclass
class IntervalPoint:
    """调节时段内单个时刻点的计算结果。"""

    time: str
    baseline_kw: float
    actual_kw: float
    reduction_kw: float
    point_response_rate: float


@dataclass
class ValidityResult:
    """响应有效性判定结果。"""

    is_valid: bool
    reasons: List[str] = field(default_factory=list)
    baseline_avg_kw: float = 0.0
    baseline_max_kw: float = 0.0
    actual_avg_kw: float = 0.0
    actual_max_kw: float = 0.0
    avg_response_rate: float = 0.0
    min_point_response_rate: float = 0.0
    effective_reduction_kw: float = 0.0
    is_noncompliance: bool = False
    points: List[IntervalPoint] = field(default_factory=list)


@dataclass
class SettlementResult:
    """补贴结算测算结果。"""

    response_power_kw: float
    response_power_ratio: float
    power_coefficient: float
    subsidy_standard: float
    duration_coefficient: float
    subsidy_yuan: float
    explanation: str
    mode: str = "power_coefficient"


@dataclass
class Bid:
    """一条申报（用于出清模拟）。"""

    bid_id: str
    price: float
    capacity_kw: float
    submit_time: datetime
    bid_type: str = "load"             # load | generation


@dataclass
class ClearingResult:
    """出清结果。"""

    marginal_price: float
    total_cleared_kw: float
    winners: List[Dict] = field(default_factory=list)
