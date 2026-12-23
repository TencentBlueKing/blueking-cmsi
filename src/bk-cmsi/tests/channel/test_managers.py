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

import pytest

from bkcmsi.apps.channel.models import TenantChannel


@pytest.mark.django_db
class TestTenantChannelManager:
    def test_find_tenant_channel(self, tenant_mail_channel):
        result = TenantChannel.objects.get_tenant_or_default_channel("tenant_a", "mail")
        assert result == tenant_mail_channel

    def test_fallback_to_default(self, default_mail_channel):
        result = TenantChannel.objects.get_tenant_or_default_channel("nonexistent_tenant", "mail")
        assert result == default_mail_channel

    def test_tenant_preferred_over_default(self, default_mail_channel, tenant_mail_channel):
        result = TenantChannel.objects.get_tenant_or_default_channel("tenant_a", "mail")
        assert result == tenant_mail_channel
        assert result != default_mail_channel


@pytest.mark.django_db
class TestListTenantOrDefaultChannels:
    def test_default_tenant_gets_default_channels(self):
        channels = TenantChannel.objects.list_tenant_or_default_channels("default")

        assert channels == list(TenantChannel.objects.filter(tenant_id="default"))

    def test_tenant_channel_overrides_default_of_same_type(self, default_mail_channel, tenant_mail_channel):
        default_count = TenantChannel.objects.filter(tenant_id="default").count()

        channels = TenantChannel.objects.list_tenant_or_default_channels("tenant_a")

        assert len(channels) == default_count
        assert tenant_mail_channel in channels
        assert default_mail_channel not in channels

    def test_queries_once_with_channel_types(self, tenant_mail_channel, django_assert_num_queries):
        with django_assert_num_queries(1):
            channels = TenantChannel.objects.list_tenant_or_default_channels("tenant_a")
            assert all(c.channel_type.type for c in channels)
