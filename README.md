# vpp-engine — 中国式需求响应合规算法与结算引擎

> 把省级虚拟电厂的「基线、有效性、出清、结算」规则写成可测试、可复现的开源代码。
> 欧美开源解决"怎么控设备"，本项目解决"中国式规则怎么算清楚"。

**合规声明**：本项目用于算法研究、教学与结算自检，不替代官方平台与持牌主体，不参与电力市场交易，不下发设备控制指令。参与市场交易须具备售电公司资质（详见 `RULES.md`）。

## 快速开始（零第三方依赖，Python 3.9+）

```bash
# 1. 运行黄金测试（27 个确定性用例，覆盖 5 省市配置、3 种结算口径、应急/削峰移峰、平台适配器）
python -m unittest discover -s tests -v

# 2. 运行一次需求响应结算自检
python -m vpp.cli check \
  --load data/sample_load.csv \
  --event data/sample_event.json \
  --rules configs/chongqing_2025.json

# 3. 运行集中竞价边际出清模拟
python -m vpp.cli clear \
  --bids data/sample_bids.json \
  --demand 100 \
  --rules configs/chongqing_2025.json

# 4. 应急响应调节激励 + 容量备用补贴
python -m vpp.cli emergency --input data/sample_emergency.json --rules configs/chongqing_2026.json

# 5. 削峰移峰补贴
python -m vpp.cli peak-shift --input data/sample_peak_shift.json --rules configs/chongqing_2026.json

# 6.（可选）启动 HTTP API
pip install -r requirements.txt
uvicorn vpp.api:app --reload
```

# 7. 省级平台授权导出文件归一化 + 结算差异比对
python -m vpp.cli presets
python -m vpp.cli adapt --load data/platform_load_cn.csv --preset load_system_cn \
  --event data/sample_event.json --rules configs/chongqing_2025.json \
  --settlement data/platform_settlement_sample.json

浏览器打开 `dashboard.html` 即可查看可视化自检看板（支持载入 `vpp check --out` 生成的报告 JSON）。
平台数据适配器设计与合规边界见 `docs/04-省级平台数据适配器设计.md`。

## 目录结构

```
vpp-engine/
├── RULES.md                       # 规则清单与出处、三级置信度标注
├── configs/                       # 参数化规则配置（改规则只改这里）
│   ├── chongqing_2025.json        # 重庆2025 功率系数口径（已核实原文）
│   ├── chongqing_2026.json        # 重庆2026 市场化出清口径（征求意见稿）
│   ├── guangzhou_demand_response.json  # 广州电量补贴口径
│   ├── jiangsu_demand_response.json    # 江苏电量补贴口径
│   └── zhejiang_market_response.json   # 浙江市场化响应+两部制口径
├── dashboard.html                 # 可视化自检看板（ECharts，可载入报告 JSON）
├── vpp/
│   ├── config.py                  # 配置加载与校验
│   ├── models.py                  # 数据模型（dataclass）
│   ├── baseline.py                # 基线负荷计算（多省天数参数化）
│   ├── validity.py                # 响应有效性判定（重庆4条/广苏2条兼容）
│   ├── clearing.py                # 集中竞价边际出清
│   ├── settlement.py              # 三种结算口径分派
│   ├── emergency.py               # 应急响应 + 削峰移峰补贴
│   ├── adapters/                  # 省级平台数据适配层（合规边界见 docs/04）
│   │   ├── base.py / registry.py / quality.py
│   │   ├── csv_adapter.py / platform_file.py / pipeline.py
│   │   └── client.py              # 在线只读骨架（默认禁用，需凭证）
│   ├── engine.py                  # 编排与自检报告生成
│   ├── report.py                  # 渲染可交付 Markdown 自检报告
│   ├── cli.py                     # CLI 契约
│   └── api.py                     # FastAPI 契约（可选）
├── data/                          # 合成 Demo 数据（负荷/事件/申报）
├── tests/test_golden.py           # 27 项黄金测试用例
└── docs/                          # 交付报价、自检报告样例、一页纸提案
```

## 三种结算口径（settlement_mode）

| 模式 | 适用配置 | 公式 |
|---|---|---|
| `power_coefficient` | 重庆 2025 | 响应功率 × 功率系数 × 25元/kW/次 × 时长系数 |
| `market_clearing` | 重庆 2026 | Σ各小时(出清价 × 有效响应容量 × 1h) |
| `energy_subsidy` | 广州 / 江苏 | 有效响应电量 × 补贴标准 × 响应系数 |

## 数据契约

- **负荷 CSV**（`data/sample_load.csv`）：`meter_id,timestamp,load_kw,day_type,is_abnormal`
- **事件 JSON**（`data/sample_event.json`）：`operating_day,day_type,start_time,end_time,committed_kw,duration_coefficient`
- **申报 JSON**（`data/sample_bids.json`）：`bid_id,price,capacity_kw,submit_time,bid_type`

## 设计原则

1. **规则全参数化**：所有阈值、系数、基线日天数来自配置，不硬编码；换省/换年度只换配置文件。
2. **口径可追溯**：`RULES.md` 逐条标注出处与【已核实/待核实/个人判断】，黄金测试锁定关键数值。
3. **可解释输出**：每次判定给出逐时刻点明细与不满足条件的原因，结算给出公式展开。
4. **默认安全**：无设备控制、无真实电网对接，默认 dry-run 自检模式。

## 许可证

Apache 2.0（对商业友好，利于被运营商/厂商采纳）。
