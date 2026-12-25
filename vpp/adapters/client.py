"""在线平台接入骨架（默认禁用，需持牌主体凭证）。

【合规守卫】
- 默认 enabled=False；只有显式传入 enabled=True 且提供凭证时才允许构造请求参数。
- 仅提供「只读数据拉取」接口契约（GET 负荷/结算数据），不提供任何写入、下发、
  控制、申报或交易接口。
- 真实接入须由持牌主体按省级平台《运行技术规范》完成访问控制、身份认证、
  数据加密与备案；本骨架不绕过上述任何机制，也不内置任何真实平台地址或凭证。
"""

from typing import Dict, Optional

from .base import AdapterResult


class ComplianceError(RuntimeError):
    """合规守卫触发：未授权或越权调用。"""


class PlatformApiClient:
    """只读在线接入骨架。

    使用前提（全部满足才可启用）：
      1. 使用者为已完成注册/备案的持牌虚拟电厂运营商或电网授权主体；
      2. 通过平台官方渠道获得接入凭证（token / 证书 / 密钥）；
      3. 遵守平台接口规范与数据安全管理要求。
    """

    ALLOWED_READ_ENDPOINTS = (
        "load/query",           # 只读：查询已授权户号的 15 分钟负荷
        "settlement/query",     # 只读：查询已授权主体的结算数据
    )

    def __init__(
        self,
        base_url: Optional[str] = None,
        token: Optional[str] = None,
        enabled: bool = False,
        workspace_authorized: bool = False,
    ):
        if not enabled:
            raise ComplianceError(
                "在线接入默认禁用。本开源项目不直连真实省级生产平台；"
                "请使用授权导出文件 + PlatformExportAdapter。"
            )
        if not workspace_authorized or not base_url or not token:
            raise ComplianceError(
                "启用在线接入须由持牌主体显式确认授权，并提供官方 base_url 与凭证 token。"
            )
        self.base_url = base_url.rstrip("/")
        self.token = token
        self.enabled = True

    def describe_read_request(self, endpoint: str, params: Dict) -> Dict:
        """仅生成只读请求的契约描述（不发网络请求）。"""
        if endpoint not in self.ALLOWED_READ_ENDPOINTS:
            raise ComplianceError(
                f"禁止的接口 '{endpoint}'：仅允许只读查询 {self.ALLOWED_READ_ENDPOINTS}，"
                "不支持任何写入/控制/交易接口。"
            )
        return {
            "method": "GET",
            "url": f"{self.base_url}/{endpoint}",
            "headers": {
                "Authorization": "Bearer <由持牌主体运行时注入>",
                "Content-Type": "application/json",
            },
            "params": params,
            "note": "契约描述；实际调用须在持牌主体合规环境内自行实现签名/加密/证书",
        }

    def fetch(self, *args, **kwargs) -> AdapterResult:
        """真实拉取不在此开源骨架中实现，须由持牌主体按平台规范自行对接。"""
        raise ComplianceError(
            "本开源项目不内置真实平台数据拉取实现；"
            "请由持牌主体在合规环境内对接，或将平台授权导出文件交给 PlatformExportAdapter。"
        )
