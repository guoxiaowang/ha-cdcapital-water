"""数据协调器：定时拉取 + 字段映射。"""

from __future__ import annotations

import logging
from datetime import timedelta
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import ApiError, AuthFailed, CdCapitalWaterApi
from .const import (
    CONF_BODY,
    CONF_HEADERS,
    CONF_MAPPING,
    CONF_METHOD,
    CONF_PAYMENT_URL,
    CONF_URL,
    DOMAIN,
)
from .curl_parser import resolve_path

_LOGGER = logging.getLogger(__name__)


class CdCapitalWaterCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """拉取水费数据并按映射转换成传感器值。"""

    def __init__(
        self,
        hass: HomeAssistant,
        api: CdCapitalWaterApi,
        mapping: dict[str, str],
        scan_interval_hours: int,
        payment_api: CdCapitalWaterApi | None = None,
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            update_interval=timedelta(hours=scan_interval_hours),
        )
        self.api = api
        self.payment_api = payment_api
        self.mapping = mapping
        self.raw: Any = None
        self.auth_failed = False

    async def _async_update_data(self) -> dict[str, Any]:
        session = async_get_clientsession(self.hass)
        try:
            payload = await self.api.async_fetch(session)
        except AuthFailed as err:
            self.auth_failed = True
            raise UpdateFailed(str(err)) from err
        except ApiError as err:
            raise UpdateFailed(str(err)) from err

        self.auth_failed = False
        self.raw = payload

        # 缴费接口单独拉取：余额/累计缴费在这里。失败不影响账单数据。
        if self.payment_api is not None:
            try:
                payment = await self.payment_api.async_fetch(session)
                if isinstance(payment, dict):
                    payload["_payment"] = payment
            except (ApiError, AuthFailed) as err:  # noqa: BLE001
                _LOGGER.debug("缴费接口拉取失败，余额不可用：%s", err)

        # 兼容旧配置：account_balance 原指向账单接口的 priceTotal（恒为 0），
        # 现改从缴费接口的 deposit 取；补上累计缴费。
        mapping = dict(self.mapping)
        if mapping.get("account_balance") in ("priceTotal", None):
            mapping["account_balance"] = "_payment.deposit"
        mapping.setdefault("total_paid", "_payment.totlaActualMoney")

        data: dict[str, Any] = {}
        for key, path in mapping.items():
            value = resolve_path(payload, path)
            if isinstance(value, (dict, list)):
                data[key] = None
                data[f"{key}__attr"] = value
            else:
                data[key] = value

        # 已结清的账单不应显示欠费
        if data.get("payment_status") in ("已结", "已缴费"):
            data["arrears"] = 0.0

        return data

    @staticmethod
    def build_api(config: dict[str, Any]) -> CdCapitalWaterApi:
        return CdCapitalWaterApi(
            url=config[CONF_URL],
            method=config.get(CONF_METHOD, "GET"),
            headers=config.get(CONF_HEADERS, {}),
            body=config.get(CONF_BODY),
            verify_ssl=config.get("verify_ssl", True),
        )

    @staticmethod
    def build_payment_api(config: dict[str, Any]) -> CdCapitalWaterApi | None:
        """构造缴费接口客户端（余额/累计缴费）。

        新配置直接带 payment_url；旧配置缺失时，从账单 URL 里提取账户 ID
        自动推导，保证升级后无需重新添加集成。
        """
        from .const import PAYMENT_API_BASE

        payment_url = config.get(CONF_PAYMENT_URL)
        if not payment_url:
            bill_url = config.get(CONF_URL, "")
            parts = bill_url.split("/")
            # .../weChatCharge/<account_id>/custCharge?...
            account_id = ""
            for i, part in enumerate(parts):
                if part == "weChatCharge" and i + 1 < len(parts):
                    account_id = parts[i + 1]
                    break
            if not account_id:
                return None
            payment_url = (
                f"{PAYMENT_API_BASE}/{account_id}/custPayMent"
                "?SkipCount=0&MaxResultCount=24"
            )
        return CdCapitalWaterApi(
            url=payment_url,
            method=config.get(CONF_METHOD, "GET"),
            headers=config.get(CONF_HEADERS, {}),
            body=None,
            verify_ssl=config.get("verify_ssl", True),
        )
