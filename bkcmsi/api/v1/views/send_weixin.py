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

import base64

from django.utils.encoding import force_str
from drf_spectacular.utils import extend_schema

from bkcmsi.api.v1.mixins import SendApiMixin
from bkcmsi.api.v1.serializers import SEND_OUTPUT_SCHEMA, SendWeixinInputSLZ
from bkcmsi.apps.channel.constants import ChannelTypeEnum


class SendWeixinApi(SendApiMixin):
    serializer_class = SendWeixinInputSLZ

    @property
    def channel_type(self) -> str:
        return ChannelTypeEnum.WEIXIN

    def _process_input_data(self, data):
        weixin_data = data.pop("message_data")
        if weixin_data.get("is_message_base64"):
            try:
                weixin_data["message"] = force_str(base64.b64decode(weixin_data["message"]))
            except Exception:  # pylint: disable=broad-except
                pass

        if data.get("receiver"):
            weixin_data["receiver"] = data["receiver"]
        if data.get("receiver__username"):
            weixin_data["receiver__username"] = data["receiver__username"]

        for key in ("wx_qy_agentid", "wx_qy_corpsecret", "url"):
            if data.get(key):
                weixin_data[key] = data[key]

        return weixin_data

    @extend_schema(
        operation_id="v1_send_weixin",
        description="发送微信",
        parameters=[],
        request=SendWeixinInputSLZ,
        responses={200: SEND_OUTPUT_SCHEMA},
        tags=["v1"],
    )
    def post(self, request, *args, **kwargs):
        return self._post(request, *args, **kwargs)
