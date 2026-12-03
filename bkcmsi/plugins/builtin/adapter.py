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

from bkcmsi.apps.channel.constants import ChannelTypeEnum
from bkcmsi.plugins.base import ChannelAdapter
from bkcmsi.plugins.constants import AddressType
from bkcmsi.plugins.exceptions import UnsupportedChannelError
from bkcmsi.plugins.models import AdapterContext, AdapterSendResult, DeliveryItem

from .base import BuiltinBaseChannelHandler
from .mail import BuiltinMailChannelHandler
from .sms import BuiltinSMSChannelHandler
from .voice import BuiltinVoiceChannelHandler
from .weixin import BuiltinWeixinChannelHandler


class BuiltinAdapter(ChannelAdapter):
    id = "builtin"

    channel_handler_map: dict[str, type[BuiltinBaseChannelHandler]] = {
        ChannelTypeEnum.SMS: BuiltinSMSChannelHandler,
        ChannelTypeEnum.MAIL: BuiltinMailChannelHandler,
        ChannelTypeEnum.VOICE: BuiltinVoiceChannelHandler,
        ChannelTypeEnum.WEIXIN: BuiltinWeixinChannelHandler,
    }
    accepted_address_types = {
        ChannelTypeEnum.MAIL: AddressType.EMAIL,
        ChannelTypeEnum.SMS: AddressType.PHONE,
        ChannelTypeEnum.VOICE: AddressType.PHONE,
        ChannelTypeEnum.WEIXIN: AddressType.WEIXIN_ID,
    }

    def _get_handler_cls(self, channel_type: str) -> type[BuiltinBaseChannelHandler] | None:
        return self.channel_handler_map.get(channel_type)

    def send(
        self,
        channel_type: str,
        channel_settings: dict,
        items: list[DeliveryItem],
        message_data: dict,
        context: AdapterContext | None = None,
    ) -> AdapterSendResult:
        channel_handler_cls = self._get_handler_cls(channel_type)
        if not channel_handler_cls:
            raise UnsupportedChannelError(f"Unsupported channel type: {channel_type}")

        receivers = [item.address for item in items]
        result = channel_handler_cls().handle(channel_settings, receivers, message_data)
        return AdapterSendResult(succeeded=[item.key for item in items], message=result.get("message", ""))
