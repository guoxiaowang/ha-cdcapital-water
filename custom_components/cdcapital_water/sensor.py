"""传感器实体。"""

from __future__ import annotations

import logging
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceEntryType
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import CONF_NAME, DEFAULT_NAME, DOMAIN, SENSOR_TYPES
from .coordinator import CdCapitalWaterCoordinator

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """创建传感器。"""
    coordinator: CdCapitalWaterCoordinator = hass.data[DOMAIN][entry.entry_id]
    name = entry.data.get(CONF_NAME, DEFAULT_NAME)

    entities: list[SensorEntity] = [
        CdCapitalWaterSensor(coordinator, entry, key, meta, name)
        for key, meta in SENSOR_TYPES.items()
        if key in coordinator.mapping
    ]
    entities.append(CdCapitalWaterRawSensor(coordinator, entry, name))
    async_add_entities(entities)


class CdCapitalWaterBase(CoordinatorEntity[CdCapitalWaterCoordinator]):
    """公共部分。"""

    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: CdCapitalWaterCoordinator,
        entry: ConfigEntry,
        key: str,
        name: str,
    ) -> None:
        super().__init__(coordinator)
        self._key = key
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._attr_device_info = {
            "identifiers": {(DOMAIN, entry.entry_id)},
            "name": name,
            "manufacturer": "成都首创水务",
            "model": "网上营业厅",
            "entry_type": DeviceEntryType.SERVICE,
        }


class CdCapitalWaterSensor(CdCapitalWaterBase, SensorEntity):
    """按映射生成的单个传感器。"""

    def __init__(
        self,
        coordinator: CdCapitalWaterCoordinator,
        entry: ConfigEntry,
        key: str,
        meta: dict[str, Any],
        name: str,
    ) -> None:
        super().__init__(coordinator, entry, key, name)
        self._meta = meta
        self._attr_name = meta.get("name", key)
        self._attr_icon = meta.get("icon")
        self._attr_native_unit_of_measurement = meta.get("unit")

        device_class = meta.get("device_class")
        if device_class:
            self._attr_device_class = SensorDeviceClass(device_class)

        state_class = meta.get("state_class")
        if state_class:
            self._attr_state_class = SensorStateClass(state_class)

    @property
    def native_value(self) -> Any:
        value = self.coordinator.data.get(self._key) if self.coordinator.data else None
        if value is None:
            return None
        # 数值型传感器把字符串数字转成 float
        if self._meta.get("unit"):
            try:
                return float(str(value).replace(",", "").strip())
            except (TypeError, ValueError):
                return None
        return value

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        if not self.coordinator.data:
            return None
        attr = self.coordinator.data.get(f"{self._key}__attr")
        if attr is None:
            return None
        if isinstance(attr, list):
            return {"items": attr}
        if isinstance(attr, dict):
            return attr
        return {"value": attr}

    @property
    def available(self) -> bool:
        return super().available and not self.coordinator.auth_failed


class CdCapitalWaterRawSensor(CdCapitalWaterBase, SensorEntity):
    """把接口原始响应挂出来，方便核对映射路径。"""

    def __init__(
        self,
        coordinator: CdCapitalWaterCoordinator,
        entry: ConfigEntry,
        name: str,
    ) -> None:
        super().__init__(coordinator, entry, "raw", name)
        self._attr_name = "接口原始响应"
        self._attr_icon = "mdi:code-json"

    @property
    def native_value(self) -> str:
        if self.coordinator.auth_failed:
            return "登录态失效"
        return "正常" if self.coordinator.data else "无数据"

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        raw = self.coordinator.raw
        if raw is None:
            return None
        return {"raw": raw}

    @property
    def available(self) -> bool:
        return self.coordinator.last_update_success or self.coordinator.auth_failed
