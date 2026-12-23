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

from bkcmsi.plugins.constants import RecipientFailureReason
from bkcmsi.plugins.exceptions import BaseAdapterError


class BuiltinAdapterError(BaseAdapterError):
    """Builtin Adapter 插件基础异常"""


class BuiltinConfigError(BuiltinAdapterError):
    """配置不完整（SMTP/QCloud/微信配置缺失）"""

    code = RecipientFailureReason.CONFIG_ERROR


class BuiltinSmtpError(BuiltinAdapterError):
    """SMTP 发送失败"""

    code = RecipientFailureReason.REQUEST_ERROR


class BuiltinQCloudApiError(BuiltinAdapterError):
    """QCloud SMS/Voice API 调用失败"""

    code = RecipientFailureReason.REQUEST_ERROR


class BuiltinWeixinApiError(BuiltinAdapterError):
    """微信 API 调用失败"""

    code = RecipientFailureReason.REQUEST_ERROR
