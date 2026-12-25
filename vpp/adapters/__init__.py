"""省级平台数据适配层。

合规边界：
- 本层只做「已授权导出文件」的解析、归一化与质量校验，以及「需凭证、默认禁用」的
  在线接入骨架；不绕过认证、不直连生产平台、不直采直控、不下发任何控制指令。
- 真实省级平台（如重庆新型电力负荷管理系统、虚拟电厂运营服务平台）接入须持牌主体
  按《运行技术规范》办理访问控制/身份认证/数据加密，本开源项目不提供越权能力。
"""

from .base import BaseAdapter, AdapterResult, FieldMap
from .registry import register, get_adapter, list_adapters
from .csv_adapter import CsvLoadAdapter
from .platform_file import PlatformExportAdapter, PlatformSettlementAdapter, PLATFORM_PRESETS
from .pipeline import adapt_and_check
from .client import PlatformApiClient, ComplianceError

__all__ = [
    "BaseAdapter", "AdapterResult", "FieldMap",
    "register", "get_adapter", "list_adapters",
    "CsvLoadAdapter", "PlatformExportAdapter", "PlatformSettlementAdapter",
    "PLATFORM_PRESETS", "adapt_and_check", "PlatformApiClient", "ComplianceError",
]
