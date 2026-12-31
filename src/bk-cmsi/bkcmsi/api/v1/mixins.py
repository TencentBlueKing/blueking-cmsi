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

from abc import ABC, abstractmethod

from rest_framework import generics
from rest_framework.request import Request
from rest_framework.response import Response

from bkcmsi.api.v1.serializers import CustomChannelSendOutputSLZ, SendOutputSLZ
from bkcmsi.biz.sending import ForwardResult, MessageSender, SendCommand, SendContext
from bkcmsi.common.constants import DEFAULT_PHONE_COUNTRY_CODE
from bkcmsi.common.permissions import OpenApiV1Permission


class SendApiMixin(generics.CreateAPIView, ABC):
    permission_classes = [OpenApiV1Permission]
    request: Request
    send_service_class = MessageSender

    @property
    @abstractmethod
    def channel_type(self) -> str:
        raise NotImplementedError("Subclasses must define channel_type")

    @abstractmethod
    def _process_input_data(self, data: dict) -> dict:
        raise NotImplementedError("Subclasses must implement _process_input_data")

    @staticmethod
    def _process_phone_receivers(receivers, default_country_code=DEFAULT_PHONE_COUNTRY_CODE):
        processed = []
        for item in receivers:
            phone = item
            country_code = default_country_code
            if item.startswith("+"):
                parts = item[1:].split(" ", 1)
                if len(parts) == 2:
                    country_code, phone = parts
            processed.append({"phone": phone, "phone_country_code": country_code})
        return processed

    def _post(self, request, *args, **kwargs):
        self.request = request
        serializer = self.get_serializer_class()(data=request.data)
        serializer.is_valid(raise_exception=True)
        message_data = self._process_input_data(serializer.validated_data)
        receivers = message_data.pop("receiver", None) or []
        usernames = message_data.pop("receiver__username", None) or []
        cc = message_data.pop("cc", None) or []
        cc_usernames = message_data.pop("cc__username", None) or []

        result = self.send_service_class().send(
            SendCommand(
                tenant_id=request.tenant_id,
                channel_type=self.channel_type,
                message_data=message_data,
                receivers=receivers,
                # receiver 与 receiver__username 同时传入时以 receiver 为准, cc 同理
                usernames=[] if receivers else usernames,
                cc=cc,
                cc_usernames=[] if cc else cc_usernames,
            ),
            SendContext(
                request_headers=request.headers,
                app_code=request.app.bk_app_code,
            ),
        )
        if isinstance(result, ForwardResult):
            return Response(CustomChannelSendOutputSLZ(result).data)
        return Response(SendOutputSLZ(result).data)
