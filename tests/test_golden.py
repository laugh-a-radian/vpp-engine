"""黄金测试用例：用确定性数字逐条验证算法正确性。

运行（零第三方依赖）：
    python -m unittest discover -s tests -v
"""

import json
import unittest
from datetime import date, datetime
from pathlib import Path

from vpp.baseline import compute_baseline_curve, select_baseline_days
from vpp.clearing import run_clearing
from vpp.config import load_rules
from vpp.engine import run_check
from vpp.models import Bid, LoadPoint
from vpp.settlement import calc_settlement, lookup_power_coefficient
from vpp.validity import judge_validity

ROOT = Path(__file__).resolve().parent.parent
RULES = str(ROOT / "configs" / "chongqing_2025.json")
LOAD = str(ROOT / "data" / "sample_load.csv")
EVENT = str(ROOT / "data" / "sample_event.json")


def pt(day, hhmm, load, dtype="workday", abnormal=False):
    return LoadPoint(
        meter_id="M001",
        timestamp=datetime.strptime(f"{day} {hhmm}", "%Y-%m-%d %H:%M"),
        load_kw=load,
        day_type=dtype,
        is_abnormal=abnormal,
    )


class BaselineGoldenTest(unittest.TestCase):
    def setUp(self):
        self.cfg = load_rules(RULES)
        from vpp.engine import load_load_csv
        self.points = load_load_csv(LOAD)

    def test_select_baseline_days_skips_weekend(self):
        # 运行日 08-05 周三，前 3 个工作日应为 08-04、08-03、07-31
        days = select_baseline_days(date(2026, 8, 5), "workday", self.points, self.cfg)
        self.assertEqual([d.isoformat() for d in days],
                         ["2026-08-04", "2026-08-03", "2026-07-31"])

    def test_baseline_curve_hand_calculated(self):
        # 14:00 -> (100+110+120)/3=110; 14:15 -> (110+110+110)/3=110
        # 14:30 -> (110+120+130)/3=120; 14:45 -> (100+100+100)/3=100
        curve = compute_baseline_curve(
            self.points, date(2026, 8, 5), "workday", "14:00", "15:00", self.cfg
        )
        self.assertEqual(curve, {"14:00": 110.0, "14:15": 110.0,
                                 "14:30": 120.0, "14:45": 100.0})

    def test_abnormal_day_is_skipped(self):
        points = self.points + [pt("2026-08-04", "14:00", 999, abnormal=True)]
        days = select_baseline_days(date(2026, 8, 5), "workday", points, self.cfg)
        # 08-04 被标记为非正常日，应顺延取 08-03、07-31、07-30
        self.assertNotIn(date(2026, 8, 4), days)
        self.assertEqual(len(days), 3)


class ValidityGoldenTest(unittest.TestCase):
    def setUp(self):
        self.cfg = load_rules(RULES)
        from vpp.engine import load_load_csv
        self.points = load_load_csv(LOAD)

    def test_valid_case(self):
        # 基线均值 (110+110+120+100)/4 = 110；实际均值 (70+70+80+60)/4 = 70
        # 实际最大 80 <= 基线最大 120；每点下调均为 40，响应率 100%
        res = judge_validity(
            self.points, date(2026, 8, 5), "workday",
            "14:00", "15:00", 40, self.cfg
        )
        self.assertTrue(res.is_valid, res.reasons)
        self.assertEqual(res.reasons, [])
        self.assertAlmostEqual(res.baseline_avg_kw, 110.0)
        self.assertAlmostEqual(res.actual_avg_kw, 70.0)
        self.assertAlmostEqual(res.avg_response_rate, 1.0)
        self.assertAlmostEqual(res.effective_reduction_kw, 40.0)
        self.assertFalse(res.is_noncompliance)

    def test_fail_condition2_actual_max_exceeds_baseline_max(self):
        # 把 14:30 实际负荷抬到 130（超过基线最大 120）
        bad = [p for p in self.points if not (p.day == date(2026, 8, 5)
               and p.time_str == "14:30")]
        bad.append(pt("2026-08-05", "14:30", 130))
        res = judge_validity(bad, date(2026, 8, 5), "workday",
                             "14:00", "15:00", 40, self.cfg)
        self.assertFalse(res.is_valid)
        self.assertTrue(any("条件2" in r for r in res.reasons))

    def test_fail_condition4_low_avg_response_rate(self):
        # 中标 100 kW，但实际只下调 40 kW -> 平均响应率 40% < 80%，且触发未达标(<50%)
        res = judge_validity(self.points, date(2026, 8, 5), "workday",
                             "14:00", "15:00", 100, self.cfg)
        self.assertFalse(res.is_valid)
        self.assertTrue(any("条件3" in r for r in res.reasons))
        self.assertTrue(any("条件4" in r for r in res.reasons))
        self.assertTrue(res.is_noncompliance)


class SettlementGoldenTest(unittest.TestCase):
    def setUp(self):
        self.cfg = load_rules(RULES)

    def test_power_coefficient_bands(self):
        cases = [(0.30, 0.0), (0.50, 0.5), (0.70, 0.8),
                 (0.90, 1.0), (1.00, 1.0), (1.20, 0.7)]
        for ratio, expected in cases:
            with self.subTest(ratio=ratio):
                self.assertAlmostEqual(
                    lookup_power_coefficient(ratio, self.cfg), expected
                )

    def test_subsidy_hand_calculated(self):
        # 响应功率 40，中标 40 -> ratio 1.0 -> 系数 1.0 -> 40*1.0*25*1.0 = 1000
        res = calc_settlement(110.0, 70.0, 40.0, self.cfg)
        self.assertAlmostEqual(res.response_power_kw, 40.0)
        self.assertAlmostEqual(res.power_coefficient, 1.0)
        self.assertAlmostEqual(res.subsidy_yuan, 1000.0)

    def test_subsidy_partial_response(self):
        # 基线 110，实际 90 -> 响应功率 20，中标 40 -> ratio 0.5 -> 系数 0.5
        # 20*0.5*25*1.0 = 250
        res = calc_settlement(110.0, 90.0, 40.0, self.cfg)
        self.assertAlmostEqual(res.response_power_ratio, 0.5)
        self.assertAlmostEqual(res.power_coefficient, 0.5)
        self.assertAlmostEqual(res.subsidy_yuan, 250.0)


class ClearingGoldenTest(unittest.TestCase):
    def setUp(self):
        self.cfg = load_rules(RULES)

    def test_marginal_clearing_price_priority(self):
        bids = [
            Bid("A", 20.0, 60.0, datetime(2026, 8, 5, 9, 0)),
            Bid("B", 25.0, 50.0, datetime(2026, 8, 5, 9, 5)),
            Bid("C", 30.0, 40.0, datetime(2026, 8, 5, 9, 10)),
        ]
        res = run_clearing(bids, 100.0, self.cfg)
        self.assertAlmostEqual(res.marginal_price, 25.0)
        self.assertAlmostEqual(res.total_cleared_kw, 100.0)
        self.assertEqual([w["bid_id"] for w in res.winners], ["A", "B"])
        self.assertAlmostEqual(res.winners[1]["cleared_kw"], 40.0)


class EndToEndTest(unittest.TestCase):
    def test_run_check_demo(self):
        report = run_check(LOAD, EVENT, RULES)
        self.assertTrue(report["validity"]["is_valid"])
        self.assertAlmostEqual(report["settlement"]["subsidy_yuan"], 1000.0)
        self.assertIn("自检", report["meta"]["disclaimer"])
        self.assertEqual(report["meta"]["settlement_mode"], "power_coefficient")

    def test_all_configs_load(self):
        for name in [
            "chongqing_2025.json", "chongqing_2026.json",
            "guangzhou_demand_response.json", "jiangsu_demand_response.json",
        ]:
            with self.subTest(config=name):
                cfg = load_rules(str(ROOT / "configs" / name))
                self.assertIn("settlement_mode", cfg)


class MultiRegionGoldenTest(unittest.TestCase):
    def test_market_clearing_settlement(self):
        cfg = load_rules(str(ROOT / "configs" / "chongqing_2026.json"))
        from vpp.settlement import calc_settlement_by_mode
        # 出清价3元/kWh，有效响应40kW，1小时 = 120元
        res = calc_settlement_by_mode(
            baseline_avg_kw=110, actual_avg_kw=70, committed_kw=40,
            effective_reduction_kw=40, duration_hours=1.0, cfg=cfg,
            event={"clearing_price": 3.0},
        )
        self.assertEqual(res.mode, "market_clearing")
        self.assertAlmostEqual(res.subsidy_yuan, 120.0)

    def test_energy_subsidy_settlement(self):
        cfg = load_rules(str(ROOT / "configs" / "guangzhou_demand_response.json"))
        from vpp.settlement import calc_settlement_by_mode
        # 有效电量 40kWh × 补贴标准4元/kWh × 系数1.0 = 160元
        res = calc_settlement_by_mode(
            baseline_avg_kw=110, actual_avg_kw=70, committed_kw=40,
            effective_reduction_kw=40, duration_hours=1.0, cfg=cfg,
            event={"subsidy_standard": 4.0, "response_coefficient": 1.0},
        )
        self.assertEqual(res.mode, "energy_subsidy")
        self.assertAlmostEqual(res.subsidy_yuan, 160.0)

    def test_120_percent_cap(self):
        cfg = load_rules(str(ROOT / "configs" / "jiangsu_demand_response.json"))
        from vpp.engine import load_load_csv
        # 实际下调远超中标 -> 平均响应率 > 120%，应封顶为 40*1.2=48
        pts = load_load_csv(LOAD)
        over = [p for p in pts if p.day != date(2026, 8, 5)] + [
            pt("2026-08-05", "14:00", 20), pt("2026-08-05", "14:15", 20),
            pt("2026-08-05", "14:30", 30), pt("2026-08-05", "14:45", 10),
        ]
        res = judge_validity(over, date(2026, 8, 5), "workday",
                             "14:00", "15:00", 40, cfg)
        self.assertTrue(res.is_valid)
        self.assertAlmostEqual(res.effective_reduction_kw, 48.0)

    def test_baseline_days_vary_by_region(self):
        # 构造 7 个工作日历史，14:00 负荷逐日递增 10,20,...,70
        hist = []
        for i, day in enumerate(["2026-07-23", "2026-07-24", "2026-07-27",
                                 "2026-07-28", "2026-07-29", "2026-07-30",
                                 "2026-07-31"]):
            hist.append(pt(day, "14:00", (i + 1) * 10))
        cq = load_rules(str(ROOT / "configs" / "chongqing_2025.json"))
        gz = load_rules(str(ROOT / "configs" / "guangzhou_demand_response.json"))
        js = load_rules(str(ROOT / "configs" / "jiangsu_demand_response.json"))
        # 配置层差异
        self.assertEqual(cq["baseline"]["workday_lookback_days"], 3)
        self.assertEqual(gz["baseline"]["workday_lookback_days"], 5)
        self.assertEqual(js["baseline"]["workday_lookback_days"], 5)
        # 计算层：重庆取最近3个工作日(50,60,70)->60；广州取最近5个(30,40,50,60,70)->50
        cq_curve = compute_baseline_curve(hist, date(2026, 8, 3), "workday",
                                          "14:00", "14:15", cq)
        gz_curve = compute_baseline_curve(hist, date(2026, 8, 3), "workday",
                                          "14:00", "14:15", gz)
        self.assertAlmostEqual(cq_curve["14:00"], 60.0)
        self.assertAlmostEqual(gz_curve["14:00"], 50.0)


class EmergencyAndPeakShiftTest(unittest.TestCase):
    def setUp(self):
        self.cfg = load_rules(str(ROOT / "configs" / "chongqing_2026.json"))
        from vpp.emergency import (
            qualified_energy_kwh, calc_emergency_incentive,
            calc_capacity_standby, calc_peak_shaving_shift,
        )
        self.qe = qualified_energy_kwh
        self.ei = calc_emergency_incentive
        self.cs = calc_capacity_standby
        self.ps = calc_peak_shaving_shift

    def test_qualified_energy_100_to_150_percent(self):
        # 能力100kW、实际130kW、1h -> 130kWh
        self.assertAlmostEqual(self.qe(130, 100, 1.0, self.cfg), 130.0)

    def test_qualified_energy_above_150_percent(self):
        # 能力100kW、实际200kW、1h -> 100*1.5*1 + (200-150)*0.5*1 = 150+25 = 175
        self.assertAlmostEqual(self.qe(200, 100, 1.0, self.cfg), 175.0)

    def test_emergency_incentive_fast_and_realtime(self):
        # 快速：130kWh×1×4 = 520；实时：130×1.5×4 = 780
        self.assertAlmostEqual(self.ei(130, 100, 1.0, "fast", self.cfg)["subsidy_yuan"], 520.0)
        self.assertAlmostEqual(self.ei(130, 100, 1.0, "realtime", self.cfg)["subsidy_yuan"], 780.0)

    def test_capacity_standby_autonomous(self):
        # 达标率100%×15×(快速100×1 + 实时50×2) = 15×200 = 3000
        self.assertAlmostEqual(
            self.cs(10, 10, 100, 50, "autonomous", self.cfg)["subsidy_yuan"], 3000.0
        )

    def test_peak_shaving_shift_month_bands(self):
        # 执行/计划 <30% -> 0
        self.assertAlmostEqual(self.ps("month", 20, 100, self.cfg)["subsidy_yuan"], 0.0)
        # 30%~130% -> 实际电量×0.15，如 100kWh×0.15 = 15
        self.assertAlmostEqual(self.ps("month", 100, 100, self.cfg)["subsidy_yuan"], 15.0)
        # >130% -> 130×0.15 + (150-130)×0.15×0.8 = 19.5 + 2.4 = 21.9
        self.assertAlmostEqual(self.ps("month", 150, 100, self.cfg)["subsidy_yuan"], 21.9)

    def test_zhejiang_config_load(self):
        zj = load_rules(str(ROOT / "configs" / "zhejiang_market_response.json"))
        self.assertEqual(zj["settlement_mode"], "market_clearing")
        self.assertEqual(zj["clearing"]["trading_period_minutes"], 30)


class AdapterGoldenTest(unittest.TestCase):
    def setUp(self):
        from vpp.adapters import (
            PlatformExportAdapter, PlatformSettlementAdapter,
            adapt_and_check, CsvLoadAdapter, FieldMap,
        )
        self.CsvLoadAdapter = CsvLoadAdapter
        self.exp = PlatformExportAdapter
        self.adapt = adapt_and_check
        self.RULES = str(ROOT / "configs" / "chongqing_2025.json")
        self.EVENT = str(ROOT / "data" / "sample_event.json")

    def test_presets_produce_identical_load(self):
        # 三种格式（标准 / 中文带秒 / W单位）归一化后负荷值应完全一致
        std = self.CsvLoadAdapter().load(str(ROOT / "data" / "sample_load.csv"))
        cn = self.exp().load(str(ROOT / "data" / "platform_load_cn.csv"), preset="load_system_cn")
        w = self.exp().load(str(ROOT / "data" / "platform_load_w.csv"), preset="vpp_platform_w")
        self.assertTrue(std.ok and cn.ok and w.ok)
        key = lambda r: [(p.meter_id, p.timestamp, p.load_kw) for p in r.points]
        self.assertEqual(key(std), key(cn))
        self.assertEqual(key(std), key(w))

    def test_adapt_and_check_matches_direct_check(self):
        # 适配链路结果应与直接喂标准数据一致：基线110、补贴1000
        direct = run_check(str(ROOT / "data" / "sample_load.csv"), self.EVENT, self.RULES)
        adapted = self.adapt(
            str(ROOT / "data" / "platform_load_cn.csv"), self.EVENT, self.RULES,
            preset="load_system_cn",
        )
        self.assertTrue(adapted["ok"])
        self.assertAlmostEqual(adapted["settlement"]["subsidy_yuan"],
                               direct["settlement"]["subsidy_yuan"])
        self.assertAlmostEqual(adapted["validity"]["baseline_avg_kw"], 110.0)

    def test_settlement_compare_diff(self):
        res = self.adapt(
            str(ROOT / "data" / "platform_load_cn.csv"), self.EVENT, self.RULES,
            preset="load_system_cn",
            settlement_source=str(ROOT / "data" / "platform_settlement_sample.json"),
        )
        self.assertAlmostEqual(res["settlement_compare"]["diff_yuan"], 50.0)

    def test_quality_detects_gap_and_negative(self):
        from vpp.adapters.quality import check_quality
        from vpp.engine import load_load_csv
        pts = load_load_csv(str(ROOT / "data" / "sample_load.csv"))
        q = check_quality(pts)
        self.assertTrue(any("采样缺口" in w for w in q["warnings"]))
        bad = [LoadPoint("X", datetime(2026, 8, 5, 14, 0), -5)]
        self.assertTrue(any("为负" in e for e in check_quality(bad)["errors"]))

    def test_online_client_compliance_guard(self):
        from vpp.adapters.client import PlatformApiClient, ComplianceError
        with self.assertRaises(ComplianceError):
            PlatformApiClient()  # 默认禁用
        c = PlatformApiClient("https://example.invalid", "tok", enabled=True,
                              workspace_authorized=True)
        self.assertEqual(
            c.describe_read_request("load/query", {"meter_id": "X"})["method"], "GET"
        )
        with self.assertRaises(ComplianceError):
            c.describe_read_request("control/dispatch", {})  # 写/控接口禁止
        with self.assertRaises(ComplianceError):
            c.fetch()  # 不内置真实拉取


if __name__ == "__main__":
    unittest.main()
