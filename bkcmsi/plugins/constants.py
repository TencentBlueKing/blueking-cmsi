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

from blue_krill.data_types.enum import EnumField, StrStructuredEnum
from django.utils.translation import gettext_lazy as _

from bkcmsi.apps.channel.constants import ChannelTypeEnum


class RecipientFailureReason(StrStructuredEnum):
    """单个收件人发送失败的原因"""

    SEND_FAILED = EnumField("SEND_FAILED", label=_("发送失败"))
    CONFIG_ERROR = EnumField("CONFIG_ERROR", label=_("配置缺失/无效"))
    REQUEST_ERROR = EnumField("REQUEST_ERROR", label=_("下游 API 请求失败"))
    INVALID_RECEIVER = EnumField("INVALID_RECEIVER", label=_("接收人无效"))
    CHANNEL_ERROR = EnumField("CHANNEL_ERROR", label=_("渠道不支持/不可用"))


class AddressType(StrStructuredEnum):
    """投递地址的类型"""

    EMAIL = EnumField("email", label=_("邮箱"))
    PHONE = EnumField("phone", label=_("手机号"))
    LOGIN_NAME = EnumField("login_name", label=_("登录名"))
    WEIXIN_ID = EnumField("weixin_id", label=_("微信 ID"))


# 各渠道直传联系方式（receiver）的地址类型，适配器须声明相同的 accepted_address_types 才能承接
CONTACT_ADDRESS_TYPES: dict[str, AddressType] = {
    ChannelTypeEnum.MAIL: AddressType.EMAIL,
    ChannelTypeEnum.SMS: AddressType.PHONE,
    ChannelTypeEnum.VOICE: AddressType.PHONE,
    ChannelTypeEnum.WEIXIN: AddressType.WEIXIN_ID,
    ChannelTypeEnum.RTX: AddressType.LOGIN_NAME,
}
