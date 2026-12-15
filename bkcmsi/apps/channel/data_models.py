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

from typing import ClassVar

from pydantic import BaseModel

from bkcmsi.apps.channel.constants import ChannelTypeEnum


class BaseChannelSettings(BaseModel):
    """渠道配置基类"""

    # 需要加密落库的顶层字段名，必须是本模型上已定义的 str 字段。
    # set_settings() 只做 settings.get(key)，不支持嵌套路径。
    sensitive_fields: ClassVar[list[str]] = []


class MailSettings(BaseChannelSettings):
    smtp_host: str
    smtp_port: int
    smtp_user: str
    smtp_pwd: str
    smtp_usessl: bool = False
    smtp_usetls: bool = False
    mail_sender: str = ""

    sensitive_fields = ["smtp_pwd"]


class SmsSettings(BaseChannelSettings):
    qcloud_app_id: str = ""
    qcloud_app_key: str = ""
    qcloud_sms_sign: str = ""

    sensitive_fields = ["qcloud_app_key"]


class VoiceSettings(BaseChannelSettings):
    qcloud_app_id: str = ""
    qcloud_app_key: str = ""

    sensitive_fields = ["qcloud_app_key"]


class WeixinSettings(BaseChannelSettings):
    wx_type: str = ""

    # 微信公众号
    wx_app_id: str = ""
    wx_secret: str = ""
    wx_token: str = ""
    wx_template_id: str = ""

    # 企业微信
    corp_id: str = ""
    corp_secret: str = ""
    agent_id: str = ""
    to_user: str = ""

    # 租户级默认发送方（如企业微信应用号 / 机器人 webhook key）
    default_sender: str = ""
    default_sender_type: str = ""

    sensitive_fields = ["wx_secret", "wx_token", "corp_secret", "default_sender"]


class RtxSettings(BaseChannelSettings):
    # 租户级默认发送方（如企业微信应用号 / 机器人 webhook key）
    default_sender: str = ""
    default_sender_type: str = ""

    sensitive_fields = ["default_sender"]


_CHANNEL_SETTINGS_CLS_MAP: dict[str, type[BaseChannelSettings]] = {
    ChannelTypeEnum.MAIL: MailSettings,
    ChannelTypeEnum.SMS: SmsSettings,
    ChannelTypeEnum.VOICE: VoiceSettings,
    ChannelTypeEnum.WEIXIN: WeixinSettings,
    ChannelTypeEnum.RTX: RtxSettings,
}


def get_channel_settings_cls(channel_type: str) -> type[BaseChannelSettings]:
    return _CHANNEL_SETTINGS_CLS_MAP[channel_type]
