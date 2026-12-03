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
from abc import ABC, abstractmethod
from typing import ClassVar

from bkcmsi.plugins.constants import AddressType
from bkcmsi.plugins.models import AdapterContext, AdapterSendResult, DeliveryItem

logger = logging.getLogger(__name__)


class ChannelAdapter(ABC):
    """渠道适配器基类"""

    id: str
    # 渠道 → 该渠道接受的地址类型；未声明的渠道视为不支持
    accepted_address_types: ClassVar[dict[str, AddressType]] = {}

    @classmethod
    def get_credential_headers(cls) -> dict[str, str]:
        return {}

    @abstractmethod
    def send(
        self,
        channel_type: str,
        channel_settings: dict,
        items: list[DeliveryItem],
        message_data: dict,
        context: AdapterContext | None = None,
    ) -> AdapterSendResult:
        """投递一批已确定地址的收件人，按 item.key 返回成败。

        整批无法投递（配置缺失、渠道不支持、下游不可用）时抛出 BaseAdapterError。
        """
