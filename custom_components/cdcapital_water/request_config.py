"""按账户 ID + token 构造接口请求配置。"""

from __future__ import annotations

from typing import Any

from .const import (
    API_BASE,
    CONF_BODY,
    CONF_HEADERS,
    CONF_METHOD,
    CONF_URL,
    CONF_PAYMENT_URL,
    DEFAULT_MAX_RESULT_COUNT,
    DEFAULT_REQUEST_HEADERS,
    PAYMENT_API_BASE,
)


def build_request_config(
    account_id: str,
    token: str,
    max_result_count: int = DEFAULT_MAX_RESULT_COUNT,
) -> dict[str, Any]:
    """返回可直接交给 CdCapitalWaterCoordinator.build_api 的配置字典。

    account_id 为账户 ID（接口路径里的数字，不是户号），token 为小程序抓到的
    Bearer token（可带或不带 "Bearer " 前缀）。
    """
    clean_id = (account_id or "").strip()
    clean_token = (token or "").strip()
    if clean_token.lower().startswith("bearer "):
        clean_token = clean_token[7:].strip()

    headers = dict(DEFAULT_REQUEST_HEADERS)
    headers["Authorization"] = f"Bearer {clean_token}"

    url = (
        f"{API_BASE}/{clean_id}/custCharge"
        f"?billMonth=0&SkipCount=0&MaxResultCount={max_result_count}"
    )
    payment_url = (
        f"{PAYMENT_API_BASE}/{clean_id}/custPayMent"
        f"?SkipCount=0&MaxResultCount={max_result_count}"
    )

    return {
        CONF_URL: url,
        CONF_PAYMENT_URL: payment_url,
        CONF_METHOD: "GET",
        CONF_HEADERS: headers,
        CONF_BODY: None,
    }
