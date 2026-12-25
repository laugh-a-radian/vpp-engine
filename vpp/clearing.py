"""集中竞价 · 边际出清模拟（参数来自配置）。

排序原则：价格优先（升序）→ 时间优先（升序）→ 申报容量优先（降序）。
"""

from typing import Dict, List

from .models import Bid, ClearingResult


def run_clearing(bids: List[Bid], demand_kw: float, cfg: Dict) -> ClearingResult:
    """按需求容量做边际出清，返回中标清单与边际出清价格。"""
    ordered = sorted(bids, key=lambda b: (b.price, b.submit_time, -b.capacity_kw))
    winners = []
    remaining = demand_kw
    marginal_price = 0.0
    for b in ordered:
        if remaining <= 1e-9:
            break
        take = min(b.capacity_kw, remaining)
        winners.append(
            {
                "bid_id": b.bid_id,
                "price": b.price,
                "cleared_kw": round(take, 4),
                "submit_time": b.submit_time.isoformat(),
            }
        )
        marginal_price = b.price
        remaining -= take
    return ClearingResult(
        marginal_price=marginal_price,
        total_cleared_kw=round(demand_kw - max(remaining, 0.0), 4),
        winners=winners,
    )
