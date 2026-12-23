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

from dataclasses import dataclass

from bkcmsi.apps.channel.models import TenantChannel
from bkcmsi.common.error_codes import error_codes


@dataclass(frozen=True)
class ResolvedChannel:
    id: int
    tenant_id: str
    channel_type: str
    settings: dict
    custom_channel_url: str


def resolve_channel(tenant_id: str, channel_type: str) -> ResolvedChannel:
    """解析租户渠道；渠道未配置或已禁用时抛出 APIError"""
    channel = TenantChannel.objects.get_tenant_or_default_channel(tenant_id, channel_type)
    if channel is None:
        raise error_codes.CHANNEL_NOT_CONFIGURED.f("please contact the administrator to configure and try again.")

    if not channel.enabled:
        raise error_codes.CHANNEL_DISABLED.f("please contact the administrator to enable and try again.")

    return ResolvedChannel(
        id=channel.id,
        tenant_id=tenant_id,
        channel_type=channel_type,
        settings=channel.get_settings(),
        custom_channel_url=channel.custom_channel_url,
    )
