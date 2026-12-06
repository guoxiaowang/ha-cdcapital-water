"""接口客户端：按抓包得到的 url / headers / body 复现请求并取回 JSON。"""

from __future__ import annotations

import json
import logging
import socket
import ssl
from typing import Any

import aiohttp

from .const import AUTH_FAIL_CODES, DEFAULT_TIMEOUT

_LOGGER = logging.getLogger(__name__)


def _make_ssl_context(verify: bool) -> ssl.SSLContext:
    """构造能兼容老 IIS 服务端的 SSL 上下文。

    水务服务端是 IIS 8.5，只支持 RSA 密钥交换的 cipher（如
    AES128-GCM-SHA256）。OpenSSL 3.x 默认安全级别 2 会禁用这类 cipher，
    导致服务端返回 SSLV3_ALERT_HANDSHAKE_FAILURE。降到 SECLEVEL 0 即可
    握手成功；verify=True 时证书链校验仍然开启。
    """
    ctx = ssl.create_default_context()
    try:
        ctx.set_ciphers("DEFAULT:@SECLEVEL=0")
    except ssl.SSLError:
        # 老版本 OpenSSL 不认识 SECLEVEL 语法，保持默认即可
        pass
    if not verify:
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
    return ctx


class _StaticResolver(aiohttp.abc.AbstractResolver):
    """可选：把指定域名强制解析到固定 IP（应对本地 DNS 被劫持/fake-ip）。"""

    def __init__(self, host: str, ip: str) -> None:
        super().__init__()
        self._host = host
        self._ip = ip

    async def resolve(
        self, host: str, port: int = 0, family: int = socket.AF_INET
    ) -> list[dict[str, Any]]:
        target = self._ip if host == self._host else host
        return [
            {
                "hostname": host,
                "host": target,
                "port": port,
                "family": family,
                "proto": 0,
                "flags": 0,
            }
        ]

    async def close(self) -> None:
        pass


class AuthFailed(Exception):
    """token 失效，需要重新抓包更新。"""


class ApiError(Exception):
    """接口返回异常。"""


class CdCapitalWaterApi:
    """按配置复现 HTTP 请求。"""

    def __init__(
        self,
        url: str,
        method: str,
        headers: dict[str, str],
        body: str | None,
        verify_ssl: bool = True,
        real_ip: str | None = None,
    ) -> None:
        self._url = url
        self._method = (method or "GET").upper()
        self._headers = dict(headers or {})
        self._body = body
        self._verify_ssl = verify_ssl
        # 高级选项：留空则不启用；仅在本地 DNS 被劫持时手工指定
        self._real_ip = (real_ip or "").strip()

    @property
    def url(self) -> str:
        return self._url

    def _is_json_body(self) -> bool:
        for key, value in self._headers.items():
            if key.lower() == "content-type":
                return "json" in value.lower()
        return False

    async def _fetch_once(
        self, session: aiohttp.ClientSession, kwargs: dict[str, Any]
    ) -> tuple[int, str]:
        async with session.request(self._method, self._url, **kwargs) as resp:
            raw = await resp.text()
            return resp.status, raw

    async def _fetch_via_real_ip(
        self, kwargs: dict[str, Any], host: str
    ) -> tuple[int, str]:
        """用自定义 resolver 直连指定 IP，保持 SNI/Host 为原域名。"""
        connector = aiohttp.TCPConnector(
            resolver=_StaticResolver(host, self._real_ip)
        )
        async with aiohttp.ClientSession(connector=connector) as custom:
            return await self._fetch_once(custom, kwargs)

    async def async_fetch(self, session: aiohttp.ClientSession) -> Any:
        """发请求并返回解析后的 JSON。"""
        kwargs: dict[str, Any] = {
            "headers": self._headers,
            "timeout": aiohttp.ClientTimeout(total=DEFAULT_TIMEOUT),
            "ssl": _make_ssl_context(self._verify_ssl),
        }

        if self._body:
            if self._is_json_body():
                try:
                    kwargs["json"] = json.loads(self._body)
                except json.JSONDecodeError as err:
                    raise ApiError(f"请求体不是合法 JSON：{err}") from err
            else:
                kwargs["data"] = self._body

        host = self._url.split("/")[2].split(":")[0]

        status: int
        raw: str
        try:
            status, raw = await self._fetch_once(session, kwargs)
        except aiohttp.ClientConnectorCertificateError as err:
            # 证书链不受信任时，关闭校验重试（兼容自签名/老证书链）
            _LOGGER.debug("证书校验失败，尝试关闭校验重试：%s", err)
            retry = dict(kwargs)
            retry["ssl"] = _make_ssl_context(False)
            try:
                status, raw = await self._fetch_once(session, retry)
            except aiohttp.ClientError as err2:
                raise ApiError(f"网络请求失败：{err2}") from err2
        except aiohttp.ClientError as err:
            _LOGGER.debug("请求失败：%s", err)
            # 若用户配置了固定 IP，网络异常时用它重试
            if self._real_ip:
                try:
                    status, raw = await self._fetch_via_real_ip(kwargs, host)
                except aiohttp.ClientError as err2:
                    raise ApiError(f"网络请求失败：{err2}") from err2
            else:
                raise ApiError(f"网络请求失败：{err}") from err
        except Exception as err:  # noqa: BLE001
            raise ApiError(f"网络请求失败：{err}") from err

        if status in AUTH_FAIL_CODES:
            raise AuthFailed(
                f"登录态已失效（HTTP {status}），请重新抓包并更新 token"
            )
        if status >= 400:
            raise ApiError(f"接口返回 HTTP {status}：{raw[:200]}")

        if not raw.strip():
            raise ApiError("接口返回内容为空")

        try:
            return json.loads(raw)
        except json.JSONDecodeError as err:
            snippet = raw[:200].replace("\n", " ")
            if "<html" in raw.lower() or "登录" in raw:
                raise AuthFailed("接口返回了登录页面，登录态已失效") from err
            raise ApiError(f"接口返回的不是 JSON：{snippet}") from err
