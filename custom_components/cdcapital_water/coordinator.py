"""数据协调器：定时拉取 + 字段映射。"""

from __future__ import annotations

import logging
from datetime import timedelta
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import ApiError, AuthFailed, CdCapitalWaterApi
from .const import CONF_BODY, CONF_HEADERS, CONF_MAPPING, CONF_METHOD, CONF_URL, DOMAIN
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
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            update_interval=timedelta(hours=scan_interval_hours),
        )
        self.api = api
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

        data: dict[str, Any] = {}
        for key, path in self.mapping.items():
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
