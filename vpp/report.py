"""把自检报告渲染为可交付的 Markdown 文档（对应交付物 1-5）。

零第三方依赖。用法：
    python -m vpp.report --report report.json --out 自检报告.md
"""

import argparse
import json
from pathlib import Path


def render_markdown(report: dict) -> str:
    m = report["meta"]
    e = report["event"]
    v = report["validity"]
    s = report["settlement"]

    lines = [
        f"# 需求响应结算自检报告 — {e.get('event_id', '未命名事件')}",
        "",
        f"> 口径来源：{m['rule_name']}｜{m['status']}",
        f"> 结算模式：{m['settlement_mode']}｜**{m['disclaimer']}**",
        "",
        "## 一、规则口径核对表",
        "",
        "| 项 | 值 |",
        "|---|---|",
        f"| 地区 | {m['region']} |",
        f"| 运行日 | {e['operating_day']}（{e['day_type']}） |",
        f"| 响应时段 | {e['start_time']} – {e['end_time']} |",
        f"| 应约/中标调节量 | {e['committed_kw']} kW |",
        f"| 结算口径 | {m['settlement_mode']} |",
        f"| 口径状态 | {m['status']} |",
        "",
        "## 二、有效性判定（4 条）",
        "",
        f"**结论：{'有效响应' if v['is_valid'] else '无效响应'}"
        + ("" if v["is_valid"] else " — " + "；".join(v["reasons"])) + "**",
        "",
        "| 指标 | 数值 |",
        "|---|---|",
        f"| 基线平均负荷 | {v['baseline_avg_kw']} kW |",
        f"| 基线最大负荷 | {v['baseline_max_kw']} kW |",
        f"| 实际平均负荷 | {v['actual_avg_kw']} kW |",
        f"| 实际最大负荷 | {v['actual_max_kw']} kW |",
        f"| 平均负荷响应率 | {v['avg_response_rate']:.2%} |",
        f"| 最小 P 点响应率 | {v['min_point_response_rate']:.2%} |",
        f"| 有效调节负荷 | {v['effective_reduction_kw']} kW |",
        f"| 是否触发未达标考核 | {'是' if v['is_noncompliance'] else '否'} |",
        "",
        "### 逐时刻点明细",
        "",
        "| 时刻 | 基线(kW) | 实际(kW) | 下调(kW) | 响应率 |",
        "|---|---|---|---|---|",
    ]
    for p in v["points"]:
        lines.append(
            f"| {p['time']} | {p['baseline_kw']} | {p['actual_kw']} "
            f"| {p['reduction_kw']} | {p['point_response_rate']:.2%} |"
        )

    lines += [
        "",
        "## 三、补贴复算与差异说明",
        "",
        f"**复算金额：{s['subsidy_yuan']} 元**",
        "",
        f"- 计算展开：{s['explanation']}",
        f"- 响应功率：{s['response_power_kw']} kW",
        f"- 响应功率比例：{s['response_power_ratio']:.2%}",
        "",
        "> 将本表金额与电网企业出具的官方结算单逐项比对，差异项按《规则口径核对表》对应条款提出复核申请。",
        "",
        "## 四、争议依据与复核建议",
        "",
        "1. 核对基线日选取是否符合本口径的工作日/非工作日天数与非正常日顺延要求；",
        "2. 核对 4 条有效性判定是否逐条满足，尤其 P 点响应率与平均响应率阈值；",
        "3. 核对响应功率系数/时长系数（或出清价、补贴标准）是否与执行年度正式文件一致；",
        "4. 对差异项保留逐时刻点负荷原始数据与本报告作为复核依据。",
        "",
        "---",
        "*本报告由 vpp-engine 开源引擎生成，仅用于算法研究与结算自检，非正式结算依据。*",
    ]
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser(description="生成可交付的 Markdown 自检报告")
    ap.add_argument("--report", required=True, help="run_check 输出的 JSON 路径")
    ap.add_argument("--out", required=True, help="报告输出 .md 路径")
    args = ap.parse_args()
    with open(args.report, "r", encoding="utf-8") as f:
        report = json.load(f)
    md = render_markdown(report)
    Path(args.out).write_text(md, encoding="utf-8")
    print(f"已生成报告：{args.out}")


if __name__ == "__main__":
    main()
