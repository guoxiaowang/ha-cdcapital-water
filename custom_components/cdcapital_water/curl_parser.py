"""把浏览器「Copy as cURL」导出的命令解析成 url / method / headers / body。

兼容 Chrome / Edge 的 bash 风格导出（含 \\ 换行、单引号转义），
以及 Windows cmd 风格导出（双引号）。
"""

from __future__ import annotations

import shlex
from typing import Any

_BODY_FLAGS = {
    "-d",
    "--data",
    "--data-raw",
    "--data-binary",
    "--data-ascii",
    "--data-urlencode",
}
_SKIP_FLAGS = {
    "--compressed",
    "-k",
    "--insecure",
    "-L",
    "--location",
    "-s",
    "--silent",
    "-i",
    "--include",
    "-v",
    "--verbose",
    "--http1.1",
    "--http2",
}
# 这些头由 aiohttp 自己处理，复现时必须丢掉，否则会报错或被覆盖
_DROP_HEADERS = {"content-length", "host", "connection"}


class CurlParseError(Exception):
    """cURL 命令无法解析。"""


def parse_curl(command: str) -> dict[str, Any]:
    """解析 cURL 命令，返回 {url, method, headers, body}。"""
    if not command or not command.strip():
        raise CurlParseError("cURL 命令为空")

    text = command.strip()
    # 去掉行继续符
    text = text.replace("\\\r\n", " ").replace("\\\n", " ").replace("^\r\n", " ")
    text = text.replace("^\n", " ")

    try:
        tokens = shlex.split(text, posix=True)
    except ValueError as err:  # 引号不配对
        raise CurlParseError(f"cURL 命令格式有误：{err}") from err

    if not tokens or tokens[0].lower() != "curl":
        raise CurlParseError("命令必须以 curl 开头")

    url: str | None = None
    method: str | None = None
    headers: dict[str, str] = {}
    body_parts: list[str] = []

    idx = 1
    while idx < len(tokens):
        tok = tokens[idx]

        if tok in _SKIP_FLAGS:
            idx += 1
            continue

        if tok in ("-X", "--request"):
            if idx + 1 >= len(tokens):
                raise CurlParseError(f"{tok} 缺少参数")
            method = tokens[idx + 1].upper()
            idx += 2
            continue

        if tok in ("-H", "--header"):
            if idx + 1 >= len(tokens):
                raise CurlParseError(f"{tok} 缺少参数")
            raw = tokens[idx + 1]
            name, sep, value = raw.partition(":")
            if sep:
                name = name.strip()
                # HTTP/2 伪首部（:authority 等）跳过
                if name and not name.startswith(":"):
                    headers[name] = value.strip()
            idx += 2
            continue

        if tok in _BODY_FLAGS:
            if idx + 1 >= len(tokens):
                raise CurlParseError(f"{tok} 缺少参数")
            body_parts.append(tokens[idx + 1])
            idx += 2
            continue

        if tok in ("-b", "--cookie"):
            if idx + 1 >= len(tokens):
                raise CurlParseError(f"{tok} 缺少参数")
            headers["Cookie"] = tokens[idx + 1]
            idx += 2
            continue

        if tok in ("-A", "--user-agent"):
            if idx + 1 >= len(tokens):
                raise CurlParseError(f"{tok} 缺少参数")
            headers["User-Agent"] = tokens[idx + 1]
            idx += 2
            continue

        if tok in ("-e", "--referer"):
            if idx + 1 >= len(tokens):
                raise CurlParseError(f"{tok} 缺少参数")
            headers["Referer"] = tokens[idx + 1]
            idx += 2
            continue

        if tok in ("-u", "--user", "--proxy", "-x", "--max-time", "-m", "-o", "--output"):
            if idx + 1 >= len(tokens):
                raise CurlParseError(f"{tok} 缺少参数")
            idx += 2
            continue

        if tok.startswith("-"):
            # 未知开关，忽略
            idx += 1
            continue

        if tok.startswith("http://") or tok.startswith("https://"):
            url = tok
        idx += 1

    if not url:
        raise CurlParseError("未找到请求地址（缺少 http(s) 链接）")

    for name in list(headers):
        if name.lower() in _DROP_HEADERS:
            headers.pop(name)

    body = "&".join(body_parts) if body_parts else None
    if method is None:
        method = "POST" if body else "GET"

    return {
        "url": url,
        "method": method,
        "headers": headers,
        "body": body,
    }


def resolve_path(payload: Any, path: str) -> Any:
    """按点路径取值，支持 data.list[0].field；取不到返回 None。"""
    if not path:
        return None

    current = payload
    for segment in path.split("."):
        if current is None:
            return None

        # 处理下标，如 list[0] 或 [0]
        name, _, rest = segment.partition("[")
        if name:
            if not isinstance(current, dict) or name not in current:
                return None
            current = current[name]

        while rest:
            index_str, sep, rest = rest.partition("]")
            if not sep:
                return None
            try:
                index = int(index_str)
            except ValueError:
                return None
            if not isinstance(current, (list, tuple)) or index >= len(current):
                return None
            current = current[index]
            rest = rest.lstrip("[")

    return current
