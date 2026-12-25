"""应急响应与削峰移峰结算（重庆 R3/R4 已核实口径，参数来自配置）。

应急响应（R4 2026 征求意见稿）：
  年度容量备用补贴 = (年度调节达标次数/年度总调节次数) × 15元/kW
                     × (快速调节能力校核值×自主/直采系数 + 实时调节能力校核值×直采系数)
  单次调节激励补贴 = Σ各品种调节达标电量(kWh) × 品种系数 × 4元/kWh
  调节达标电量：100%~150% 取实际×时长；>150% 分段(150%部分全额+超出部分×0.5)

削峰移峰（R3 2025 表3）：
  月削峰移峰 0.15元/kWh；周削峰移峰 0.2元/kWh
  响应系数按(执行/计划响应电量)：<30%→0；30%~130%→1；>130% 超额部分→0.8
"""

from typing import Dict


def qualified_energy_kwh(
    actual_avg_reduction_kw: float,
    capability_check_kw: float,
    duration_hours: float,
    cfg: Dict,
) -> float:
    """按调节达标电量规则计算单个品种的达标电量(kWh)。"""
    e = cfg["emergency_response"]
    ratio = actual_avg_reduction_kw / capability_check_kw
    cap = e["qualified_cap_ratio"]        # 1.5
    over_coef = e["qualified_over_ratio_coefficient"]  # 0.5
    if ratio >= 1.0 and ratio <= cap:
        return actual_avg_reduction_kw * duration_hours
    if ratio > cap:
        base = capability_check_kw * cap * duration_hours
        extra = (actual_avg_reduction_kw - capability_check_kw * cap) * duration_hours * over_coef
        return base + extra
    return 0.0


def calc_emergency_incentive(
    actual_avg_reduction_kw: float,
    capability_check_kw: float,
    duration_hours: float,
    variety: str,
    cfg: Dict,
) -> Dict:
    """单次调节激励补贴。variety: fast(快速) | realtime(实时)。"""
    e = cfg["emergency_response"]
    energy = qualified_energy_kwh(
        actual_avg_reduction_kw, capability_check_kw, duration_hours, cfg
    )
    vcoef = e["variety_coefficient"][variety]
    standard = e["energy_subsidy_yuan_per_kwh"]
    amount = energy * vcoef * standard
    return {
        "variety": variety,
        "qualified_energy_kwh": round(energy, 4),
        "variety_coefficient": vcoef,
        "unit_standard_yuan_per_kwh": standard,
        "subsidy_yuan": round(amount, 4),
        "explanation": (
            f"达标电量 {energy:.2f} kWh × 品种系数 {vcoef} × {standard} 元/kWh = {amount:.2f} 元"
        ),
    }


def calc_capacity_standby(
    qualified_count: int,
    total_count: int,
    fast_check_kw: float,
    realtime_check_kw: float,
    mode: str,
    cfg: Dict,
) -> Dict:
    """年度容量备用补贴。mode: autonomous(自主调节) | direct_control(直采直控)。"""
    e = cfg["emergency_response"]
    ratio = qualified_count / total_count if total_count > 0 else 0.0
    std = e["capacity_subsidy_yuan_per_kw"]
    coef = e["mode_coefficient"][mode]
    direct = e["mode_coefficient"]["direct_control"]
    amount = ratio * std * (fast_check_kw * coef + realtime_check_kw * direct)
    return {
        "qualified_ratio": round(ratio, 6),
        "unit_standard_yuan_per_kw": std,
        "mode": mode,
        "subsidy_yuan": round(amount, 4),
        "explanation": (
            f"达标率 {ratio:.2%} × {std} 元/kW × "
            f"(快速 {fast_check_kw}×{coef} + 实时 {realtime_check_kw}×{direct}) = {amount:.2f} 元"
        ),
    }


def calc_peak_shaving_shift(type_: str, actual_kwh: float, plan_kwh: float, cfg: Dict) -> Dict:
    """削峰移峰补贴。type_: month(月) | week(周)。"""
    p = cfg["peak_shaving_shift"]
    item = p[type_]
    std = item["subsidy_yuan_per_kwh"]
    ratio = actual_kwh / plan_kwh if plan_kwh > 0 else 0.0
    if ratio < p["min_ratio"]:          # 0.30
        amount = 0.0
        coef_desc = f"执行/计划 {ratio:.2%} < {p['min_ratio']:.0%}，系数为 0"
    elif ratio <= p["full_ratio"]:      # 1.30
        amount = actual_kwh * std
        coef_desc = f"执行/计划 {ratio:.2%} 在 {p['min_ratio']:.0%}~{p['full_ratio']:.0%}，全额"
    else:
        full = plan_kwh * p["full_ratio"] * std
        extra = (actual_kwh - plan_kwh * p["full_ratio"]) * std * p["over_ratio_coefficient"]
        amount = full + extra
        coef_desc = f"执行/计划 {ratio:.2%} > {p['full_ratio']:.0%}，超额部分×{p['over_ratio_coefficient']}"
    return {
        "type": type_,
        "execution_kwh": round(actual_kwh, 4),
        "plan_kwh": round(plan_kwh, 4),
        "ratio": round(ratio, 6),
        "subsidy_yuan": round(amount, 4),
        "explanation": f"{coef_desc}；补贴 {amount:.2f} 元（标准 {std} 元/kWh）",
    }
