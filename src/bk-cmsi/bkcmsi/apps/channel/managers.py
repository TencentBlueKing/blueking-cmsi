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

from django.db import models, transaction

from bkcmsi.common.constants import DEFAULT_CHANNEL_TENANT_ID


class TenantChannelQuerySet(models.QuerySet):
    def get_tenant_or_default_channel(self, tenant_id: str, channel_type: str):
        channel = self.filter(tenant_id=tenant_id, channel_type__type=channel_type).first()
        if channel:
            return channel

        channel = self.filter(tenant_id=DEFAULT_CHANNEL_TENANT_ID, channel_type__type=channel_type).first()
        return channel

    def list_tenant_or_default_channels(self, tenant_id: str) -> list:
        channels = self.filter(tenant_id__in={tenant_id, DEFAULT_CHANNEL_TENANT_ID}).select_related("channel_type")
        channel_by_type = {c.channel_type.type: c for c in channels if c.tenant_id == DEFAULT_CHANNEL_TENANT_ID}
        channel_by_type.update({c.channel_type.type: c for c in channels if c.tenant_id == tenant_id})
        return list(channel_by_type.values())

    @transaction.atomic()
    def create(self, **kwargs):
        if "settings" not in kwargs:
            return super().create(**kwargs)

        channel_settings = kwargs.pop("settings")
        channel = super().create(settings={}, **kwargs)
        channel.set_settings(channel_settings)
        return channel


TenantChannelManager = models.Manager.from_queryset(TenantChannelQuerySet)
