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
from bkcmsi.api.v1.serializers import SEND_OUTPUT_SCHEMA, SendSMSInputSLZ
from bkcmsi.api.v1.validator import validate_phone_receiver
from bkcmsi.apps.channel.constants import ChannelTypeEnum


class SendSMSApi(SendApiMixin):
    serializer_class = SendSMSInputSLZ

    @property
    def channel_type(self) -> str:
        return ChannelTypeEnum.SMS

    def _process_input_data(self, data):
        if data.get("is_content_base64"):
            try:
                data["content"] = force_str(base64.b64decode(data["content"]))
            except Exception:  # pylint: disable=broad-except
                pass

        if data.get("receiver"):
            # [{"phone": "", "phone_country_code": "86"}]
            data["receiver"] = self._process_phone_receivers(data["receiver"])
            validate_phone_receiver(data["receiver"])

        return data

    @extend_schema(
        operation_id="v1_send_sms",
        description="发送短信",
        parameters=[],
        request=SendSMSInputSLZ,
        responses={200: SEND_OUTPUT_SCHEMA},
        tags=["v1"],
    )
    def post(self, request, *args, **kwargs):
        return self._post(request, *args, **kwargs)
