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
from bkcmsi.biz.channel.channel_resolver import resolve_channel
from bkcmsi.common.error_codes import error_codes
from bkcmsi.plugins.builtin.exceptions import BuiltinAdapterError
from bkcmsi.plugins.builtin.weixin import get_weixin_client


class WeixinChannelHandler:
    @staticmethod
    def get_token(tenant_id: str) -> dict:
        """获取租户微信渠道的 access_token；自定义渠道不托管 token，获取失败时抛出 APIError"""
        channel = resolve_channel(tenant_id, ChannelTypeEnum.WEIXIN)
        if channel.custom_channel_url:
            raise error_codes.CHANNEL_CUSTOMIZED.f(
                "the weixin token is managed by the custom channel service, please contact the administrator"
            )

        try:
            return get_weixin_client(channel.settings).get_token()
        except BuiltinAdapterError as error:
            raise error_codes.GET_TOKEN_FAILED.f(str(error)) from error
