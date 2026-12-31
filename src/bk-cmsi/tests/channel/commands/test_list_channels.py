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

from io import StringIO

import pytest
from django.core.management import call_command

from bkcmsi.apps.channel.constants import SENSITIVE_MASK
from bkcmsi.apps.channel.models import ChannelType, TenantChannel

pytestmark = pytest.mark.django_db


class TestListChannelsCommand:
    def test_list_with_channels(self):
        ct, _ = ChannelType.objects.get_or_create(type="mail", defaults={"name": "邮件"})
        TenantChannel.objects.get_or_create(
            tenant_id="tenant_list",
            channel_type=ct,
            defaults={"settings": {"smtp_host": "smtp.test.com"}},
        )
        out = StringIO()
        call_command("list_channels", "--tenant", "tenant_list", stdout=out)
        output = out.getvalue()
        assert "mail" in output
        assert "tenant_list" in output

    def test_sensitive_settings_are_masked(self):
        ct, _ = ChannelType.objects.get_or_create(type="mail", defaults={"name": "邮件"})
        TenantChannel.objects.create(tenant_id="tenant_mask", channel_type=ct, settings={"smtp_pwd": "s3cret"})
        out = StringIO()

        call_command("list_channels", "--tenant", "tenant_mask", stdout=out)

        output = out.getvalue()
        assert "s3cret" not in output
        assert SENSITIVE_MASK in output

    def test_no_channels_raises(self):
        with pytest.raises(ValueError, match="No matching"):
            call_command("list_channels", "--tenant", "nonexistent_tenant_xyz")
