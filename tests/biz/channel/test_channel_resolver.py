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

from bkcmsi.apps.channel.models import ChannelType, TenantChannel
from bkcmsi.biz.channel.channel_resolver import ResolvedChannel, resolve_channel
from bkcmsi.utils.std_error import APIError


@pytest.mark.django_db
class TestResolveChannel:
    def test_resolves_enabled_channel(self, db):
        result = resolve_channel("default", "mail")

        assert isinstance(result, ResolvedChannel)
        assert result.tenant_id == "default"
        assert result.channel_type == "mail"
        assert result.id > 0

    def test_raises_when_channel_is_not_configured(self, db):
        with pytest.raises(APIError) as exc_info:
            resolve_channel("tenant_a", "unknown")

        result = exc_info.value
        assert result.code == "CHANNEL_NOT_CONFIGURED"
        assert result.status_code == 400
        assert result.details == []
        assert result.data is None

    def test_raises_when_channel_is_disabled(self, db):
        mail_type = ChannelType.objects.get(type="mail")
        TenantChannel.objects.create(
            tenant_id="disabled_tenant",
            channel_type=mail_type,
            settings={"smtp_host": "smtp.example.com"},
            enabled=False,
        )

        with pytest.raises(APIError) as exc_info:
            resolve_channel("disabled_tenant", "mail")

        result = exc_info.value
        assert result.code == "CHANNEL_DISABLED"
        assert result.status_code == 400
        assert result.details == []
        assert result.data is None


class TestResolverPlaintextSettings:
    def test_resolved_settings_are_plaintext(self, mail_channel_type, db):
        TenantChannel.objects.create(
            tenant_id="dec1",
            channel_type=mail_channel_type,
            settings={"smtp_host": "smtp.example.com", "smtp_pwd": "s3cret"},
        )

        resolved = resolve_channel("dec1", "mail")
        assert isinstance(resolved, ResolvedChannel)
        assert resolved.settings["smtp_pwd"] == "s3cret"
        assert resolved.settings["smtp_host"] == "smtp.example.com"
