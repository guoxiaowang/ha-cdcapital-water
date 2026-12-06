"""成都首创水务集成入口。"""

from __future__ import annotations

import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .const import CONF_MAPPING, CONF_SCAN_INTERVAL, DEFAULT_MAPPING, DEFAULT_SCAN_INTERVAL, DOMAIN
from .coordinator import CdCapitalWaterCoordinator

_LOGGER = logging.getLogger(__name__)

PLATFORMS = ["sensor"]


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """初始化配置条目。"""
    config = {**entry.data, **entry.options}

    coordinator = CdCapitalWaterCoordinator(
        hass,
        CdCapitalWaterCoordinator.build_api(config),
        config.get(CONF_MAPPING) or DEFAULT_MAPPING,
        int(config.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)),
        payment_api=CdCapitalWaterCoordinator.build_payment_api(config),
    )

    await coordinator.async_config_entry_first_refresh()

    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_update_listener))
    return True


async def _async_update_listener(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """选项变更后重载。"""
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """卸载配置条目。"""
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        hass.data[DOMAIN].pop(entry.entry_id, None)
    return unloaded
