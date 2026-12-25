"""CLI 契约：vpp check / clear / emergency / peak-shift / adapt / presets。"""

import argparse
import json
import sys
from datetime import datetime

from .config import load_rules
from .engine import run_check
from .clearing import run_clearing
from .models import Bid


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="vpp", description="中国式需求响应合规算法与结算自检引擎")
    sub = parser.add_subparsers(dest="command", required=True)

    p_check = sub.add_parser("check", help="对一次响应事件做基线/有效性/补贴自检")
    p_check.add_argument("--load", required=True, help="15 分钟负荷 CSV 路径")
    p_check.add_argument("--event", required=True, help="邀约/中标 JSON 路径")
    p_check.add_argument("--rules", required=True, help="规则配置 JSON 路径")
    p_check.add_argument("--out", help="报告输出 JSON 路径（默认 stdout）")

    p_clear = sub.add_parser("clear", help="运行集中竞价边际出清模拟")
    p_clear.add_argument("--bids", required=True, help="申报列表 JSON 路径")
    p_clear.add_argument("--demand", required=True, type=float, help="需求容量 kW")
    p_clear.add_argument("--rules", required=True, help="规则配置 JSON 路径")
    p_clear.add_argument("--out", help="结果输出 JSON 路径（默认 stdout）")

    p_em = sub.add_parser("emergency", help="应急响应调节激励/容量备用补贴测算")
    p_em.add_argument("--input", required=True, help="应急参数 JSON 路径")
    p_em.add_argument("--rules", required=True, help="规则配置 JSON 路径")
    p_em.add_argument("--out", help="结果输出 JSON 路径")

    p_ps = sub.add_parser("peak-shift", help="削峰移峰补贴测算")
    p_ps.add_argument("--input", required=True, help="削峰移峰参数 JSON 路径")
    p_ps.add_argument("--rules", required=True, help="规则配置 JSON 路径")
    p_ps.add_argument("--out", help="结果输出 JSON 路径")

    p_ad = sub.add_parser("adapt", help="省级平台导出文件归一化 + 结算自检 + 差异比对")
    p_ad.add_argument("--load", required=True, help="平台导出负荷文件路径")
    p_ad.add_argument("--preset", default="standard", help="平台预设（csv/load_system_cn/vpp_platform_w）")
    p_ad.add_argument("--event", required=True, help="邀约/中标 JSON 路径")
    p_ad.add_argument("--rules", required=True, help="规则配置 JSON 路径")
    p_ad.add_argument("--settlement", help="官方结算单 JSON 路径（可选，用于差异比对）")
    p_ad.add_argument("--out", help="结果输出 JSON 路径")

    sub.add_parser("presets", help="列出内置平台导出预设")
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    if args.command == "check":
        report = run_check(args.load, args.event, args.rules)
        text = json.dumps(report, ensure_ascii=False, indent=2)
    elif args.command == "clear":
        cfg = load_rules(args.rules)
        with open(args.bids, "r", encoding="utf-8") as f:
            raw = json.load(f)
        bids = [
            Bid(
                bid_id=b["bid_id"],
                price=float(b["price"]),
                capacity_kw=float(b["capacity_kw"]),
                submit_time=datetime.strptime(b["submit_time"], "%Y-%m-%d %H:%M"),
                bid_type=b.get("bid_type", "load"),
            )
            for b in raw
        ]
        res = run_clearing(bids, args.demand, cfg)
        text = json.dumps(
            {
                "marginal_price": res.marginal_price,
                "total_cleared_kw": res.total_cleared_kw,
                "winners": res.winners,
            },
            ensure_ascii=False,
            indent=2,
        )
    elif args.command in ("emergency", "peak-shift"):
        from . import emergency as em
        cfg = load_rules(args.rules)
        with open(args.input, "r", encoding="utf-8") as f:
            d = json.load(f)
        if args.command == "emergency":
            out = {}
            if "incentive" in d:
                i = d["incentive"]
                out["incentive"] = em.calc_emergency_incentive(
                    i["actual_avg_reduction_kw"], i["capability_check_kw"],
                    i["duration_hours"], i["variety"], cfg,
                )
            if "capacity_standby" in d:
                c = d["capacity_standby"]
                out["capacity_standby"] = em.calc_capacity_standby(
                    c["qualified_count"], c["total_count"],
                    c["fast_check_kw"], c["realtime_check_kw"], c["mode"], cfg,
                )
        else:
            out = em.calc_peak_shaving_shift(
                d["type"], d["actual_kwh"], d["plan_kwh"], cfg
            )
        text = json.dumps(out, ensure_ascii=False, indent=2)
    elif args.command == "adapt":
        from .adapters import adapt_and_check, PLATFORM_PRESETS
        out = adapt_and_check(
            args.load, args.event, args.rules,
            preset=args.preset, settlement_source=args.settlement,
        )
        text = json.dumps(out, ensure_ascii=False, indent=2)
    elif args.command == "presets":
        from .adapters import PLATFORM_PRESETS
        text = json.dumps(
            {k: {"meter_id": v.meter_id, "timestamp": v.timestamp,
                 "load_kw": v.load_kw, "timestamp_format": v.timestamp_format,
                 "load_unit": v.load_unit} for k, v in PLATFORM_PRESETS.items()},
            ensure_ascii=False, indent=2,
        )
    else:
        parser = build_parser()
        parser.print_help()
        return 2

    if getattr(args, "out", None):
        with open(args.out, "w", encoding="utf-8") as f:
            f.write(text)
        print(f"已写入 {args.out}")
    else:
        print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
