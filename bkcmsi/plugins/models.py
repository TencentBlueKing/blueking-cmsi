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

from dataclasses import dataclass, field

from bkcmsi.plugins.constants import AddressType, RecipientFailureReason


@dataclass(frozen=True)
class Sender:
    """调用方应用在该渠道上绑定的发送方；value 与 type 的含义由 adapter 约定"""

    value: str
    type: str = ""


@dataclass(frozen=True)
class Address:
    type: AddressType
    value: str
    # 仅手机号使用
    country_code: str = ""


@dataclass(frozen=True)
class DeliveryItem:
    """已确定投递地址的收件人"""

    # 结果中标识该收件人：蓝鲸用户为 bk_username，直传为联系方式本身（手机号为号码部分）
    key: str
    address: Address


@dataclass
class AdapterContext:
    """传递给 adapter 的调用上下文"""

    extra_credentials: dict[str, str] = field(default_factory=dict)
    # 调用方应用未绑定发送方时为 None，由 adapter 使用其默认发送方
    sender: Sender | None = None


@dataclass(frozen=True)
class AdapterSendResult:
    """一批收件人在一个 adapter 的投递结果"""

    succeeded: list[str] = field(default_factory=list)
    # 发送失败的收件人及各自的失败原因
    failed: dict[str, RecipientFailureReason] = field(default_factory=dict)
    message: str = ""
