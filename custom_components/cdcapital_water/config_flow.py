"""配置流程：填账户 ID + token → 校验 → 字段映射。"""

from __future__ import annotations

import json
import logging
from typing import Any

import voluptuous as vol
from homeassistant.config_entries import ConfigEntry, ConfigFlow, OptionsFlow
from homeassistant.core import callback
from homeassistant.helpers import selector
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import ApiError, AuthFailed, CdCapitalWaterApi
from .const import (
    CONF_ACCOUNT_ID,
    CONF_MAPPING,
    CONF_NAME,
    CONF_SCAN_INTERVAL,
    CONF_TOKEN,
    CONF_VERIFY_SSL,
    DEFAULT_MAPPING,
    DEFAULT_NAME,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
)
from .request_config import build_request_config

_LOGGER = logging.getLogger(__name__)


def _mapping_schema(default: dict[str, str]) -> vol.Schema:
    return vol.Schema(
        {
            vol.Required(
                CONF_MAPPING, default=json.dumps(default, ensure_ascii=False, indent=2)
            ): selector.TextSelector(selector.TextSelectorConfig(multiline=True)),
        }
    )


def _parse_mapping(raw: str) -> dict[str, str]:
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as err:
        raise vol.Invalid(f"字段映射不是合法 JSON：{err}") from err
    if not isinstance(data, dict):
        raise vol.Invalid("字段映射必须是 JSON 对象")
    return {str(k): str(v) for k, v in data.items()}


def _api_from(account_id: str, token: str, verify_ssl: bool = True) -> CdCapitalWaterApi:
    config = build_request_config(account_id=account_id, token=token)
    return CdCapitalWaterApi(
        url=config["url"],
        method=config["method"],
        headers=config["headers"],
        body=config["body"],
        verify_ssl=verify_ssl,
    )


class CdCapitalWaterConfigFlow(ConfigFlow, domain=DOMAIN):
    """首次配置。"""

    VERSION = 1

    def __init__(self) -> None:
        self._base: dict[str, Any] = {}

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> Any:
        errors: dict[str, str] = {}
        if user_input is not None:
            account_id = str(user_input[CONF_ACCOUNT_ID]).strip()
            token = str(user_input[CONF_TOKEN]).strip()

            if not account_id:
                errors[CONF_ACCOUNT_ID] = "invalid_account_id"
            if not token:
                errors[CONF_TOKEN] = "invalid_token"

            if not errors:
                try:
                    await _api_from(account_id, token).async_fetch(
                        async_get_clientsession(self.hass)
                    )
                except AuthFailed as err:
                    errors[CONF_TOKEN] = "auth_failed"
                    _LOGGER.warning("token 校验失败：%s", err)
                except ApiError as err:
                    errors[CONF_TOKEN] = "cannot_connect"
                    _LOGGER.warning("接口校验失败：%s", err)
                else:
                    self._base = {
                        CONF_NAME: user_input[CONF_NAME],
                        CONF_ACCOUNT_ID: account_id,
                        CONF_TOKEN: token,
                        CONF_VERIFY_SSL: user_input[CONF_VERIFY_SSL],
                        CONF_SCAN_INTERVAL: user_input[CONF_SCAN_INTERVAL],
                        **build_request_config(account_id, token),
                    }
                    return await self.async_step_mapping()

        schema = vol.Schema(
            {
                vol.Required(CONF_NAME, default=DEFAULT_NAME): str,
                vol.Required(CONF_ACCOUNT_ID): str,
                vol.Required(CONF_TOKEN): selector.TextSelector(
                    selector.TextSelectorConfig(multiline=True)
                ),
                vol.Required(CONF_SCAN_INTERVAL, default=DEFAULT_SCAN_INTERVAL): vol.All(
                    vol.Coerce(int), vol.Range(min=1, max=168)
                ),
                vol.Required(CONF_VERIFY_SSL, default=True): bool,
            }
        )
        return self.async_show_form(step_id="user", data_schema=schema, errors=errors)

    async def async_step_mapping(self, user_input: dict[str, Any] | None = None) -> Any:
        errors: dict[str, str] = {}
        if user_input is not None:
            try:
                mapping = _parse_mapping(user_input[CONF_MAPPING])
            except vol.Invalid:
                errors[CONF_MAPPING] = "invalid_mapping"
            else:
                data = {**self._base, CONF_MAPPING: mapping}
                return self.async_create_entry(title=data[CONF_NAME], data=data)

        return self.async_show_form(
            step_id="mapping",
            data_schema=_mapping_schema(DEFAULT_MAPPING),
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(entry: ConfigEntry) -> OptionsFlow:
        return CdCapitalWaterOptionsFlow()


class CdCapitalWaterOptionsFlow(OptionsFlow):
    """可改更新间隔、字段映射，或换 token（token 过期时用）。"""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> Any:
        errors: dict[str, str] = {}
        current = {**self.config_entry.data, **self.config_entry.options}

        if user_input is not None:
            account_id = str(user_input[CONF_ACCOUNT_ID]).strip()
            token = str(user_input[CONF_TOKEN]).strip()

            if not account_id:
                errors[CONF_ACCOUNT_ID] = "invalid_account_id"
            if not token:
                errors[CONF_TOKEN] = "invalid_token"

            if not errors:
                options: dict[str, Any] = {
                    CONF_SCAN_INTERVAL: user_input[CONF_SCAN_INTERVAL],
                    CONF_MAPPING: _parse_mapping(user_input[CONF_MAPPING]),
                }

                # 只有 token 或账户 ID 变了才重建请求并校验
                if (
                    account_id != current.get(CONF_ACCOUNT_ID)
                    or token != current.get(CONF_TOKEN)
                ):
                    try:
                        await _api_from(
                            account_id, token, current.get(CONF_VERIFY_SSL, True)
                        ).async_fetch(async_get_clientsession(self.hass))
                    except AuthFailed:
                        errors[CONF_TOKEN] = "auth_failed"
                    except ApiError:
                        errors[CONF_TOKEN] = "cannot_connect"
                    else:
                        options.update(
                            {
                                CONF_ACCOUNT_ID: account_id,
                                CONF_TOKEN: token,
                                **build_request_config(account_id, token),
                            }
                        )

                if not errors:
                    return self.async_create_entry(title="", data=options)

        schema = vol.Schema(
            {
                vol.Required(
                    CONF_ACCOUNT_ID,
                    default=current.get(CONF_ACCOUNT_ID, ""),
                ): str,
                vol.Required(
                    CONF_TOKEN, default=current.get(CONF_TOKEN, "")
                ): selector.TextSelector(selector.TextSelectorConfig(multiline=True)),
                vol.Required(
                    CONF_SCAN_INTERVAL,
                    default=current.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL),
                ): vol.All(vol.Coerce(int), vol.Range(min=1, max=168)),
                vol.Required(
                    CONF_MAPPING,
                    default=json.dumps(
                        current.get(CONF_MAPPING, DEFAULT_MAPPING),
                        ensure_ascii=False,
                        indent=2,
                    ),
                ): selector.TextSelector(selector.TextSelectorConfig(multiline=True)),
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema, errors=errors)
