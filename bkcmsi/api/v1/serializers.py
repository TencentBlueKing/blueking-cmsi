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

from drf_spectacular.utils import PolymorphicProxySerializer, extend_schema_field
from rest_framework import serializers

from bkcmsi.biz.sending import DeliveryResult
from bkcmsi.common.error_codes import error_codes
from bkcmsi.common.icon import get_base64_icon


class ReceiverRequiredSerializerMixin:
    """receiver 与 receiver__username 不能同时为空。"""

    def validate(self, attrs: dict) -> dict:
        attrs = super().validate(attrs)
        if not (attrs.get("receiver") or attrs.get("receiver__username")):
            raise serializers.ValidationError(
                "Receiver [receiver, receiver__username] shall not be empty at the same time"
            )
        return attrs


class SendSummaryOutputSLZ(serializers.Serializer):
    total = serializers.SerializerMethodField(help_text="收件人总数")
    succeeded = serializers.SerializerMethodField(help_text="发送成功的收件人数")
    failed = serializers.SerializerMethodField(help_text="发送失败的收件人数")

    def get_total(self, obj: DeliveryResult) -> int:
        return len(obj.succeeded) + len(obj.failed)

    def get_succeeded(self, obj: DeliveryResult) -> int:
        return len(obj.succeeded)

    def get_failed(self, obj: DeliveryResult) -> int:
        return len(obj.failed)


class AdapterFailureOutputSLZ(serializers.Serializer):
    adapter_id = serializers.CharField(help_text="适配器 ID")
    code = serializers.CharField(help_text="失败原因码")
    message = serializers.CharField(help_text="适配器错误信息")
    failed = serializers.ListField(child=serializers.CharField(), help_text="该适配器发送失败的收件人")


class SendOutputSLZ(serializers.Serializer):
    summary = SendSummaryOutputSLZ(source="*", help_text="发送统计")
    message = serializers.SerializerMethodField(help_text="发送结果说明")
    failed = serializers.ListField(child=serializers.CharField(), help_text="发送失败的收件人")
    details = serializers.SerializerMethodField(help_text="发送失败的适配器明细")

    def get_message(self, obj: DeliveryResult) -> str:
        if not obj.failed:
            return ""
        error = error_codes.INVALID_RECEIVER if obj.has_only_invalid_receivers else error_codes.SEND_FAILED
        return error.message

    @extend_schema_field(AdapterFailureOutputSLZ(many=True))
    def get_details(self, obj: DeliveryResult) -> list[dict]:
        return AdapterFailureOutputSLZ(obj.adapter_failures, many=True).data


class CustomChannelSendOutputSLZ(serializers.Serializer):
    message = serializers.CharField(help_text="发送结果说明")
    custom_channel_response = serializers.DictField(source="response", help_text="自定义渠道的原始响应")


SEND_OUTPUT_SCHEMA = PolymorphicProxySerializer(
    component_name="SendOutput",
    serializers=[SendOutputSLZ, CustomChannelSendOutputSLZ],
    resource_type_field_name=None,
)


class EmailAttachmentSerializer(serializers.Serializer):
    filename = serializers.CharField(label="filename", required=True)
    content = serializers.CharField(label="content", required=True)
    type = serializers.CharField(label="type", required=False, allow_blank=True)
    disposition = serializers.CharField(label="disposition", required=False, allow_blank=True)
    content_id = serializers.CharField(label="content_id", required=False, allow_blank=True)

    def validate_content(self, value):
        try:
            return base64.b64decode(value)
        except Exception as e:  # pylint: disable=broad-except
            raise serializers.ValidationError("Invalid base64 content: " + str(e))


class SendMailInputSLZ(ReceiverRequiredSerializerMixin, serializers.Serializer):
    sender = serializers.CharField(label="sender", required=False, allow_blank=True)

    receiver = serializers.ListField(child=serializers.CharField(), label="email recipients", required=False)
    receiver__username = serializers.ListField(child=serializers.CharField(), label="email recipients", required=False)

    cc = serializers.ListField(child=serializers.CharField(), label="CC", required=False)
    cc__username = serializers.ListField(child=serializers.CharField(), label="CC", required=False)

    title = serializers.CharField(label="email subject", required=True)
    content = serializers.CharField(label="email content", required=True)
    is_content_base64 = serializers.BooleanField(
        label="content is encoded by base64 or not", default=False, required=False
    )
    body_format = serializers.CharField(label="email format", required=False, allow_blank=True)
    attachments = EmailAttachmentSerializer(many=True, required=False)


class SendSMSInputSLZ(ReceiverRequiredSerializerMixin, serializers.Serializer):
    receiver = serializers.ListField(child=serializers.CharField(), label="SMS receiver", required=False)
    receiver__username = serializers.ListField(child=serializers.CharField(), label="SMS receiver", required=False)
    content = serializers.CharField(label="message content", required=True)
    is_content_base64 = serializers.BooleanField(
        label="content is encoded by base64 or not", default=False, required=False
    )


class SendVoiceInputSLZ(ReceiverRequiredSerializerMixin, serializers.Serializer):
    auto_read_message = serializers.CharField(label="auto voice reading info", required=True)
    receiver = serializers.ListField(child=serializers.CharField(), label="SMS receiver", required=False)
    receiver__username = serializers.ListField(child=serializers.CharField(), label="SMS receiver", required=False)


class SendRtxInputSLZ(ReceiverRequiredSerializerMixin, serializers.Serializer):
    receiver = serializers.ListField(child=serializers.CharField(), label="wecom receiver", required=False)
    receiver__username = serializers.ListField(child=serializers.CharField(), label="wecom receiver", required=False)
    title = serializers.CharField(label="message title", required=True)
    content = serializers.CharField(label="message content", required=True)


class WeixinDataSerializer(serializers.Serializer):
    heading = serializers.CharField(label="notification header text", required=True)
    message = serializers.CharField(label="notification text", required=True)
    date = serializers.CharField(label="notification sending time", required=False)
    remark = serializers.CharField(label="notification tail text", required=False)
    is_message_base64 = serializers.BooleanField(
        label="notification text is encoded by base64 or not", default=False, required=False
    )


class SendWeixinInputSLZ(ReceiverRequiredSerializerMixin, serializers.Serializer):
    receiver = serializers.ListField(child=serializers.CharField(), label="wechat receiver", required=False)
    receiver__username = serializers.ListField(child=serializers.CharField(), label="wechat receiver", required=False)
    message_data = WeixinDataSerializer(
        required=True,
    )
    wx_qy_agentid = serializers.CharField(label="wechat qy agent id", required=False)
    wx_qy_corpsecret = serializers.CharField(label="wechat qy corp secret", required=False)
    url = serializers.CharField(label="jump url of wechat mp template message", required=False, allow_blank=True)


class ChannelListOutputSLZ(serializers.Serializer):
    type = serializers.SerializerMethodField()
    name = serializers.SerializerMethodField()
    enabled = serializers.BooleanField()
    icon = serializers.SerializerMethodField()

    @extend_schema_field(str)
    def get_type(self, obj):
        return obj.channel_type.type

    @extend_schema_field(str)
    def get_name(self, obj):
        language = self.context["request"].META.get("HTTP_BLUEKING_LANGUAGE", "zh-cn")
        return obj.channel_type.type if language == "en" else obj.channel_type.name

    @extend_schema_field(str)
    def get_icon(self, obj):
        return get_base64_icon(obj.channel_type.type, obj.enabled)


class ChannelWeixinSettingsOutputSLZ(serializers.Serializer):
    custom_channel_url = serializers.CharField(label="custom_channel_url", required=False)
    wx_type = serializers.CharField(label="wx_type", required=True)

    # 微信公众号
    wx_app_id = serializers.CharField(label="wx_app_id", required=False)
    wx_secret = serializers.CharField(label="wx_secret", required=False)
    wx_token = serializers.CharField(label="wx_token", required=False)
    wx_template_id = serializers.CharField(label="wx_template_id", required=False)

    # 企业微信
    corp_id = serializers.CharField(label="corp_id", required=False)
    corp_secret = serializers.CharField(label="corp_secret", required=False)
    agent_id = serializers.CharField(label="agent_id", required=False)
    to_user = serializers.CharField(label="to_user", required=False)


class ChannelWeixinTokenOutputSLZ(serializers.Serializer):
    access_token = serializers.CharField(label="access_token", required=True)
    expires_in = serializers.IntegerField(label="expires_in", required=True)
