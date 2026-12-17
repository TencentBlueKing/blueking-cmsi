# TencentBlueKing is pleased to support the open source community by making
# 蓝鲸智云 - 消息管理 (BlueKing - CMSI) available.
# Copyright (C) 2026 Tencent. All rights reserved.
# Licensed under the MIT License (the "License"); you may not use this file except
# in compliance with the License. You may obtain a copy of the License at
#
#     http://opensource.org/licenses/MIT
#
# Unless required by applicable law or agreed to in writing, software distributed under
# the License is distributed on an "AS IS" BASIS, WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND,
# either express or implied. See the License for the specific language governing permissions and
# limitations under the License.
#
# We undertake not to change the open source license (MIT license) applicable
# to the current version of the project delivered to anyone in the future.

"""Bounded masking of sensitive HTTP headers, cookies, URLs, and payloads for logging."""

import json
import re
from collections.abc import Iterable, Mapping
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from django.conf import settings

MASK = "***"
HEADER_BKAPI_AUTHORIZATION = "x-bkapi-authorization"
MAX_DEPTH = 16

SENSITIVE_KEYS = frozenset(
    {
        "access_token",
        "api_key",
        "app_secret",
        "auth_token",
        "authorization",
        "bk_app_secret",
        "bk_nonce",
        "bk_signature",
        "bk_ticket",
        "bk_timestamp",
        "bk_token",
        "client_secret",
        "cookie",
        "corpsecret",
        "id_token",
        "inner_jwt",
        "oa_ticket",
        "openkey",
        "passwd",
        "password",
        "proxy-authorization",
        "qcloud_app_key",
        "refresh_token",
        "secret",
        "set-cookie",
        "signature",
        "skey",
        "smtp_pwd",
        "token",
        "wx_qy_corpsecret",
        "wx_secret",
        "x-access-token",
        "x-api-key",
        "x-auth-token",
        "x-bk-token",
        "x-bkapi-authorization",
        "x-bkapi-jwt",
        "x-csrf-token",
        "x-csrftoken",
        "x-token",
    }
)

SENSITIVE_KEY_PATTERN = re.compile(
    r"password|secret|passwd|api_key|apikey|token|credential|signature|ticket|cookie|auth",
    re.IGNORECASE,
)

# 插件通过 register_sensitive_headers 动态注册的额外敏感 Header（统一存小写）
_registered_sensitive_headers: set[str] = set()


def register_sensitive_headers(header_names: Iterable[str]) -> None:
    """将插件声明的凭据 Header 加入运行时敏感名单。"""
    for name in header_names:
        normalized = name.strip().lower()
        if normalized:
            _registered_sensitive_headers.add(normalized)


def _get_configured_sensitive_keys() -> set[str]:
    configured = getattr(settings, "LOG_SENSITIVE_KEYS", ())
    return {str(key).strip().lower() for key in configured if str(key).strip()}


def is_sensitive_key(key: str) -> bool:
    """判断给定字段名或 Header 名是否属于敏感键。"""
    normalized = key.lower()
    if normalized in SENSITIVE_KEYS or normalized in _registered_sensitive_headers:
        return True
    if normalized in _get_configured_sensitive_keys():
        return True
    return bool(SENSITIVE_KEY_PATTERN.search(key))


def _is_empty(value: Any) -> bool:
    # 避免将 0 / False 误判为空值而保留敏感信息
    return value is None or (isinstance(value, (str, list, dict, tuple, set)) and len(value) == 0)


def _sanitize_bkapi_authorization(value: Any) -> Any:
    """对 X-Bkapi-Authorization 做精细脱敏：合法 JSON dict 仅脱敏敏感子字段，否则整段屏蔽。"""
    if _is_empty(value):
        return value
    if not isinstance(value, str):
        return MASK

    try:
        parsed = json.loads(value)
    except ValueError:
        return MASK

    if not isinstance(parsed, dict):
        return MASK

    return json.dumps(sanitize_data(parsed), ensure_ascii=False)


def sanitize_headers(headers: Mapping[str, Any] | None) -> dict[str, Any] | None:
    """返回脱敏后的 Header 副本，不修改原始请求头对象。"""
    if headers is None:
        return None

    sanitized: dict[str, Any] = {}
    for key, value in headers.items():
        if key.lower() == HEADER_BKAPI_AUTHORIZATION:
            sanitized[key] = _sanitize_bkapi_authorization(value)
        elif is_sensitive_key(key):
            sanitized[key] = value if _is_empty(value) else MASK
        else:
            sanitized[key] = value
    return sanitized


def sanitize_cookies(cookies: Mapping[str, Any] | None) -> dict[str, Any] | None:
    """返回脱敏后的 Cookie 副本：保留键名，所有非空值统一屏蔽。"""
    if cookies is None:
        return None

    return {key: (value if _is_empty(value) else MASK) for key, value in cookies.items()}


def sanitize_url(url: str) -> str:
    """对 URL 中的密码（userinfo）与敏感查询参数进行脱敏。"""
    if not url:
        return url

    try:
        parsed = urlsplit(url)
    except ValueError:
        return MASK

    changed = False
    netloc = parsed.netloc
    if parsed.password:
        host = parsed.hostname or ""
        if ":" in host:
            host = f"[{host}]"
        port = f":{parsed.port}" if parsed.port is not None else ""
        username = parsed.username or ""
        netloc = f"{username}:{MASK}@{host}{port}"
        changed = True

    query = parsed.query
    if query:
        pairs = parse_qsl(query, keep_blank_values=True)
        sanitized_pairs = []
        query_changed = False
        for key, value in pairs:
            if is_sensitive_key(key) and not _is_empty(value):
                sanitized_pairs.append((key, MASK))
                query_changed = True
            else:
                sanitized_pairs.append((key, value))
        if query_changed:
            query = urlencode(sanitized_pairs)
            changed = True

    if not changed:
        return url

    return urlunsplit(parsed._replace(netloc=netloc, query=query))


def sanitize_data(data: Any, *, max_depth: int = MAX_DEPTH) -> Any:
    """递归脱敏嵌套字典/列表中的敏感字段，返回新副本且不修改原数据。"""
    return _sanitize_value(data, depth=0, max_depth=max_depth)


def _sanitize_value(value: Any, *, depth: int, max_depth: int) -> Any:
    if depth > max_depth:
        return MASK

    if isinstance(value, Mapping):
        sanitized: dict[Any, Any] = {}
        for key, item in value.items():
            if isinstance(key, str) and is_sensitive_key(key):
                sanitized[key] = item if _is_empty(item) else MASK
            else:
                sanitized[key] = _sanitize_value(item, depth=depth + 1, max_depth=max_depth)
        return sanitized

    if isinstance(value, list):
        return [_sanitize_value(item, depth=depth + 1, max_depth=max_depth) for item in value]

    if isinstance(value, tuple):
        return tuple(_sanitize_value(item, depth=depth + 1, max_depth=max_depth) for item in value)

    return value
