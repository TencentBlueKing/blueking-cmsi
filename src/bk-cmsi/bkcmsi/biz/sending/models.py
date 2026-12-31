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
from typing import Mapping

from bkcmsi.plugins.constants import RecipientFailureReason


@dataclass(frozen=True)
class SendCommand:
    tenant_id: str
    channel_type: str
    # 消息内容，不含收件人
    message_data: dict
    # 直传联系方式（receiver）
    receivers: list = field(default_factory=list)
    # 蓝鲸用户名（receiver__username）
    usernames: list[str] = field(default_factory=list)
    # 邮件直传抄送（cc）
    cc: list[str] = field(default_factory=list)
    # 邮件抄送用户名（cc__username）
    cc_usernames: list[str] = field(default_factory=list)

    @property
    def recipient_count(self) -> int:
        # receivers 与 usernames、cc 与 cc_usernames 各自至多一个非空（接口层以直传为准）
        return len(self.receivers or self.usernames) + len(self.cc or self.cc_usernames)


@dataclass(frozen=True)
class SendContext:
    request_headers: Mapping[str, str]
    app_code: str = ""


@dataclass(frozen=True)
class AdapterOutcome:
    """单个 adapter 在一次发送中的投递结果"""

    adapter_id: str
    succeeded: list[str] = field(default_factory=list)
    # 发送失败的收件人及各自的失败原因
    failed: dict[str, str] = field(default_factory=dict)
    message: str = ""


@dataclass(frozen=True)
class AdapterFailure:
    """同一 adapter 下因同一原因失败的收件人"""

    adapter_id: str
    code: str
    message: str
    failed: list[str]


@dataclass(frozen=True)
class DeliveryResult:
    """通过 adapter 投递的结果；没有任何收件人成功时不会返回，而是抛出异常"""

    channel_id: int
    outcomes: list[AdapterOutcome]
    invalid_receivers: list[str] = field(default_factory=list)

    @property
    def succeeded(self) -> list[str]:
        return [recipient for outcome in self.outcomes for recipient in outcome.succeeded]

    @property
    def failed(self) -> list[str]:
        return self.invalid_receivers + [recipient for outcome in self.outcomes for recipient in outcome.failed]

    @property
    def has_only_invalid_receivers(self) -> bool:
        """失败收件人是否全部源于收件人无效（不存在，或缺少/格式非法联系方式）"""
        return bool(self.failed) and all(
            code == RecipientFailureReason.INVALID_RECEIVER
            for outcome in self.outcomes
            for code in outcome.failed.values()
        )

    @property
    def adapter_failures(self) -> list[AdapterFailure]:
        """按 adapter、失败原因分组的失败明细，按 adapter_id 排序"""
        failures = []
        for outcome in sorted(self.outcomes, key=lambda item: item.adapter_id):
            by_code: dict[str, list[str]] = {}
            for recipient, code in outcome.failed.items():
                by_code.setdefault(code, []).append(recipient)
            failures.extend(
                AdapterFailure(outcome.adapter_id, code, outcome.message, recipients)
                for code, recipients in by_code.items()
            )
        return failures


@dataclass(frozen=True)
class ForwardResult:
    """转发到自定义渠道的结果"""

    channel_id: int
    response: dict
    invalid_receivers: list[str] = field(default_factory=list)
    message: str = ""
