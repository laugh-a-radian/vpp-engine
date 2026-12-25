"""省级平台「授权导出文件」适配器。

典型来源（均为持牌主体在平台内依法导出后提供给自检工具的文件）：
- 新型电力负荷管理系统 / 虚拟电厂运营服务平台导出的 15 分钟负荷采集表
- 电网企业出具的需求响应结算单（用于与引擎复算金额逐项比对）

预置模板集中在 PLATFORM_PRESETS，扩展新平台只需新增一条映射，不改解析代码。
"""

import csv
import json
from pathlib import Path
from typing import Dict

from .base import BaseAdapter, AdapterResult, FieldMap
from .csv_adapter import CsvLoadAdapter
from .quality import check_quality
from .registry import register


PLATFORM_PRESETS: Dict[str, FieldMap] = {
    # 通用标准格式
    "standard": FieldMap(),
    # 模拟：新型电力负荷管理系统导出（中文列名、带秒时间戳、单位 kW）
    "load_system_cn": FieldMap(
        meter_id="电力营销户号",
        timestamp="采集时间",
        load_kw="有功负荷",
        day_type="日类型",
        is_abnormal="异常标识",
        timestamp_format="%Y/%m/%d %H:%M:%S",
        load_unit="kW",
    ),
    # 模拟：虚拟电厂平台导出（单位 W，需换算）
    "vpp_platform_w": FieldMap(
        meter_id="户号",
        timestamp="数据时标",
        load_kw="负荷(W)",
        day_type="日期类型",
        is_abnormal="剔除标记",
        timestamp_format="%Y-%m-%d %H:%M",
        load_unit="W",
    ),
}


@register
class PlatformExportAdapter(BaseAdapter):
    """平台导出负荷文件 → 标准 LoadPoint 列表。"""

    name = "platform_export"

    def load(self, source: str, preset: str = "standard", **kwargs) -> AdapterResult:
        if preset not in PLATFORM_PRESETS:
            return AdapterResult(
                errors=[f"未知平台预设 '{preset}'，可用: {list(PLATFORM_PRESETS.keys())}"],
                meta={"adapter": self.name},
            )
        fm = PLATFORM_PRESETS[preset]
        result = CsvLoadAdapter().load(source, field_map=fm)
        result.meta["adapter"] = self.name
        result.meta["preset"] = preset
        result.meta["unit_converted_to"] = "kW"
        return result


@register
class PlatformSettlementAdapter(BaseAdapter):
    """电网企业结算单（JSON）→ 归一化字段，供差异比对。"""

    name = "platform_settlement"

    # 常见结算单字段别名 → 标准字段
    ALIASES = {
        "baseline_avg_kw": ["baseline_avg_kw", "基线平均负荷", "baselineAverageLoad"],
        "actual_avg_kw": ["actual_avg_kw", "实际平均负荷", "actualAverageLoad"],
        "subsidy_yuan": ["subsidy_yuan", "补贴金额", "补贴费用", "settlementAmount"],
        "is_valid": ["is_valid", "是否有效", "响应有效"],
    }

    def load(self, source: str, **kwargs) -> AdapterResult:
        result = AdapterResult(meta={"adapter": self.name, "source": source})
        try:
            with Path(source).open("r", encoding="utf-8-sig") as f:
                raw = json.load(f)
        except (FileNotFoundError, json.JSONDecodeError) as e:
            result.errors.append(str(e))
            return result

        normalized = {}
        for std, aliases in self.ALIASES.items():
            for a in aliases:
                if a in raw:
                    normalized[std] = raw[a]
                    break
        missing = [k for k in self.ALIASES if k not in normalized]
        if missing:
            result.errors.append(f"结算单缺少字段: {missing}（原始键: {list(raw.keys())}）")
        result.meta["normalized"] = normalized
        result.meta["raw"] = raw
        return result
