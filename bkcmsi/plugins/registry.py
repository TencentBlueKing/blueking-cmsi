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

import logging
from typing import Dict, Type

from bkcmsi.plugins.base import ChannelAdapter
from bkcmsi.utils.log_scrubber import register_sensitive_headers

logger = logging.getLogger(__name__)

_adapter_cls_map: Dict[str, Type[ChannelAdapter]] = {}


def register_adapter(adapter_cls: Type[ChannelAdapter]):
    adapter_id = adapter_cls.id
    if not adapter_id:
        raise RuntimeError(f"{adapter_cls} must define id")
    if adapter_id in _adapter_cls_map:
        raise RuntimeError(f"Adapter '{adapter_id}' already registered")

    logger.info("register adapter: %s", adapter_id)
    _adapter_cls_map[adapter_id] = adapter_cls
    register_sensitive_headers(adapter_cls.get_credential_headers().values())


def get_adapter_cls(adapter_id: str) -> Type[ChannelAdapter]:
    if adapter_id not in _adapter_cls_map:
        raise NotImplementedError(f"Adapter '{adapter_id}' not registered")
    return _adapter_cls_map[adapter_id]


def is_adapter_exists(adapter_id: str) -> bool:
    return adapter_id in _adapter_cls_map


def get_all_adapters() -> dict[str, Type[ChannelAdapter]]:
    return dict(_adapter_cls_map)


def get_all_credential_headers() -> dict[str, str]:
    headers: dict[str, str] = {}
    for adapter_cls in _adapter_cls_map.values():
        headers.update(adapter_cls.get_credential_headers())
    return headers
