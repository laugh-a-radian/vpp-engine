"""补贴结算测算：支持三种口径，按配置 settlement_mode 分派。

口径 A power_coefficient（重庆 2025）：
  单次补贴 = 响应功率 × 响应功率系数 × 补贴标准 × 响应时长系数
口径 B market_clearing（重庆 2026 市场化）：
  补贴 = Σ各小时(出清价 × 有效响应容量 × 1h)
口径 C energy_subsidy（广州/江苏）：
  补贴 = 有效响应电量(kWh) × 补贴标准(元/kWh) × 响应系数
"""

from typing import Dict

from .models import SettlementResult


def lookup_power_coefficient(ratio: float, cfg: Dict) -> float:
    """按响应功率/应约功率比例查功率系数分档（重庆 2025 口径）。"""
    s = cfg["settlement"]
    for band in s["power_coefficient_bands"]:
        lo = band["min_ratio"]
        hi = band["max_ratio"]
        if lo <= ratio < hi or (hi == 1.0 and abs(ratio - 1.0) < 1e-9):
            return band["coefficient"]
    if ratio > 1.0:
        return s["over_commitment_coefficient"]
    return 0.0


def calc_settlement(
    baseline_avg_kw: float,
    actual_avg_kw: float,
    committed_kw: float,
    cfg: Dict,
    duration_coefficient: float = None,
) -> SettlementResult:
    """口径 A：重庆 2025 功率系数法（保留兼容接口）。"""
    s = cfg["settlement"]
    response_power = baseline_avg_kw - actual_avg_kw
    ratio = response_power / committed_kw
    coef = lookup_power_coefficient(ratio, cfg)
    dur = (
        duration_coefficient
        if duration_coefficient is not None
        else s["duration_coefficient_default"]
    )
    amount = response_power * coef * s["subsidy_standard_yuan_per_kw"] * dur
    explanation = (
        f"[power_coefficient] 响应功率 {response_power:.2f} kW × 功率系数 {coef} "
        f"× 补贴标准 {s['subsidy_standard_yuan_per_kw']} 元/kW/次 "
        f"× 时长系数 {dur} = {amount:.2f} 元"
        + ("（超应约功率按 0.7 系数）" if ratio > 1.0 else "")
    )
    return SettlementResult(
        response_power_kw=response_power,
        response_power_ratio=ratio,
        power_coefficient=coef,
        subsidy_standard=s["subsidy_standard_yuan_per_kw"],
        duration_coefficient=dur,
        subsidy_yuan=amount,
        explanation=explanation,
        mode="power_coefficient",
    )


def calc_settlement_by_mode(
    baseline_avg_kw: float,
    actual_avg_kw: float,
    committed_kw: float,
    effective_reduction_kw: float,
    duration_hours: float,
    cfg: Dict,
    event: Dict,
) -> SettlementResult:
    """按配置 settlement_mode 分派到 A/B/C 三种结算口径。"""
    mode = cfg.get("settlement_mode", "power_coefficient")
    s = cfg["settlement"]

    if mode == "power_coefficient":
        res = calc_settlement(
            baseline_avg_kw, actual_avg_kw, committed_kw, cfg,
            duration_coefficient=event.get("duration_coefficient"),
        )
        res.mode = mode
        return res

    if mode == "market_clearing":
        # 口径 B：出清价(元/kWh) × 有效响应容量(kW) × 小时数
        price = float(event.get("clearing_price", 0.0))
        amount = price * effective_reduction_kw * duration_hours
        ratio = (baseline_avg_kw - actual_avg_kw) / committed_kw
        explanation = (
            f"[market_clearing] 出清价 {price} 元/kWh × 有效响应容量 "
            f"{effective_reduction_kw:.2f} kW × {duration_hours:.2f} h = {amount:.2f} 元"
        )
        return SettlementResult(
            response_power_kw=baseline_avg_kw - actual_avg_kw,
            response_power_ratio=ratio,
            power_coefficient=1.0,
            subsidy_standard=price,
            duration_coefficient=duration_hours,
            subsidy_yuan=amount,
            explanation=explanation,
            mode=mode,
        )

    if mode == "energy_subsidy":
        # 口径 C：有效响应电量(kWh) × 补贴标准(元/kWh) × 响应系数
        standard = float(event.get("subsidy_standard", 0.0))
        coef = float(event.get("response_coefficient", 1.0))
        energy_kwh = effective_reduction_kw * duration_hours
        amount = energy_kwh * standard * coef
        ratio = (baseline_avg_kw - actual_avg_kw) / committed_kw
        explanation = (
            f"[energy_subsidy] 有效响应电量 {energy_kwh:.2f} kWh × 补贴标准 "
            f"{standard} 元/kWh × 响应系数 {coef} = {amount:.2f} 元"
        )
        return SettlementResult(
            response_power_kw=baseline_avg_kw - actual_avg_kw,
            response_power_ratio=ratio,
            power_coefficient=coef,
            subsidy_standard=standard,
            duration_coefficient=duration_hours,
            subsidy_yuan=amount,
            explanation=explanation,
            mode=mode,
        )

    raise ValueError(f"未知结算口径 settlement_mode: {mode}")
