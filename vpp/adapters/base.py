"""适配器抽象基类、标准输入模型与字段映射。"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Dict, List

from ..models import LoadPoint


@dataclass
class FieldMap:
    """把源文件的列名映射到标准字段。

    标准负荷字段：meter_id, timestamp, load_kw, day_type, is_abnormal
    """

    meter_id: str = "meter_id"
    timestamp: str = "timestamp"
    load_kw: str = "load_kw"
    day_type: str = "day_type"
    is_abnormal: str = "is_abnormal"
    timestamp_format: str = "%Y-%m-%d %H:%M"
    load_unit: str = "kW"          # kW | W | MW
    source_encoding: str = "utf-8-sig"


@dataclass
class AdapterResult:
    """适配结果：归一化数据 + 质量报告。"""

    points: List[LoadPoint] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    errors: List[str] = field(default_factory=list)
    meta: Dict = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return len(self.errors) == 0


class BaseAdapter(ABC):
    """所有数据源适配器的统一接口。"""

    name: str = "base"

    @abstractmethod
    def load(self, source: str, **kwargs) -> AdapterResult:
        """把 source（文件路径/数据流）解析为标准 AdapterResult。"""
        raise NotImplementedError

    @staticmethod
    def convert_load_unit(value: float, unit: str) -> float:
        """把负荷值统一换算为 kW。"""
        u = unit.upper()
        if u == "KW":
            return value
        if u == "W":
            return value / 1000.0
        if u == "MW":
            return value * 1000.0
        raise ValueError(f"不支持的负荷单位: {unit}（仅 kW / W / MW）")
