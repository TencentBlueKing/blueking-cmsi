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

"""Lightweight masking of HTTP URLs, headers and payloads for logging."""

import re
from collections.abc import Mapping
from typing import Any
from urllib.parse import urlsplit, urlunsplit

from django.conf import settings

MASK = "***"
MIN_PARTIAL_MASK_LENGTH = 9
MAX_DEPTH = 16

# 正则关键词未覆盖的精确敏感字段名
SENSITIVE_KEYS = frozenset(
    {
        "inner_jwt",
        "jwt",
        "openkey",
        "pwd",
        "qcloud_app_key",
        "sig",
        "skey",
        "smtp_pwd",
        "x-bkapi-jwt",
    }
)

SENSITIVE_KEY_PATTERN = re.compile(
    r"password|secret|passwd|api[-_]?key|token|credential|signature|ticket|cookie|auth",
    re.IGNORECASE,
)


def is_sensitive_key(key: str) -> bool:
    """判断给定字段名或 Header 名是否属于敏感键。"""
    normalized = key.lower()
    if normalized in SENSITIVE_KEYS or any(normalized == k.strip().lower() for k in settings.LOG_SENSITIVE_KEYS):
        return True
    return bool(SENSITIVE_KEY_PATTERN.search(key))


def _is_empty(value: Any) -> bool:
    # 避免将 0 / False 误判为空值而保留敏感信息
    return value is None or (isinstance(value, (str, list, dict, tuple, set)) and len(value) == 0)


def mask_value(value: Any) -> Any:
    """脱敏单个敏感值：长度 >= 9 的字符串保留前 3 位与后 3 位，其余非空值统一替换为 ***。"""
    if _is_empty(value):
        return value
    if isinstance(value, str) and len(value) >= MIN_PARTIAL_MASK_LENGTH:
        return f"{value[:3]}{MASK}{value[-3:]}"
    return MASK


def sanitize_headers(headers: Mapping[str, Any] | None) -> dict[str, Any] | None:
    """返回脱敏后的 Header 副本，不修改原始请求头对象。"""
    if headers is None:
        return None

    return {key: (mask_value(value) if is_sensitive_key(key) else value) for key, value in headers.items()}


def sanitize_url(url: str) -> str:
    """日志只保留协议、主机（含端口）和路径；解析失败不影响请求处理。"""
    try:
        parts = urlsplit(url)
    except ValueError:
        return MASK
    host = parts.netloc.rpartition("@")[2]
    return urlunsplit((parts.scheme, host, parts.path, "", ""))


def sanitize_data(data: Any, max_depth: int = MAX_DEPTH) -> Any:
    """递归脱敏嵌套字典/列表中的敏感字段，返回新副本且不修改原数据。"""
    return _sanitize_value(data, depth=0, max_depth=max_depth)


def _sanitize_value(value: Any, depth: int, max_depth: int) -> Any:
    if depth > max_depth:
        return MASK

    if isinstance(value, Mapping):
        sanitized: dict[Any, Any] = {}
        for key, item in value.items():
            if isinstance(key, str) and is_sensitive_key(key):
                sanitized[key] = mask_value(item)
            else:
                sanitized[key] = _sanitize_value(item, depth=depth + 1, max_depth=max_depth)
        return sanitized

    if isinstance(value, list):
        return [_sanitize_value(item, depth=depth + 1, max_depth=max_depth) for item in value]

    if isinstance(value, tuple):
        return tuple(_sanitize_value(item, depth=depth + 1, max_depth=max_depth) for item in value)

    return value
