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


class ChannelTypeEnum(StrStructuredEnum):
    MAIL = EnumField("mail", label=_("邮件"))
    SMS = EnumField("sms", label=_("短信"))
    VOICE = EnumField("voice", label=_("语音"))
    WEIXIN = EnumField("weixin", label=_("微信"))
    RTX = EnumField("rtx", label=_("企业微信"))


class RecipientType(StrStructuredEnum):
    """路由按哪类收件人匹配"""

    USER = EnumField("user", label=_("蓝鲸用户（receiver__username）"))
    CONTACT = EnumField("contact", label=_("直传联系方式（receiver）"))


# 敏感信息加密相关
SENSITIVE_MASK: str = "*******"


class QuotaScopeEnum(StrStructuredEnum):
    TENANT_CHANNEL = EnumField("tenant_channel", label=_("租户+渠道"))
    TENANT_APP_CHANNEL = EnumField("tenant_app_channel", label=_("租户+应用+渠道"))


class QuotaWindowEnum(StrStructuredEnum):
    DAY = EnumField("day", label=_("自然日"))
    MONTH = EnumField("month", label=_("自然月"))
