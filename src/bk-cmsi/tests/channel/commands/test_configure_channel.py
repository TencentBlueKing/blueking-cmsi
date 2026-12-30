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

import json
from io import StringIO

import pytest
from django.core.exceptions import ValidationError
from django.core.management import call_command

from bkcmsi.apps.channel.constants import SENSITIVE_MASK
from bkcmsi.apps.channel.models import ChannelType, TenantChannel


@pytest.mark.django_db
class TestConfigureChannelCommand:
    def test_configure_new_channel(self):
        ChannelType.objects.get_or_create(type="mail", defaults={"name": "邮件"})
        config = json.dumps({"channel_type": "mail", "settings": {"smtp_host": "smtp.test.com"}, "enabled": True})
        call_command("configure_channel", "tenant_test", "--config", config)
        assert TenantChannel.objects.filter(tenant_id="tenant_test", channel_type__type="mail").exists()

    def test_output_masks_sensitive_settings(self):
        ChannelType.objects.get_or_create(type="mail", defaults={"name": "邮件"})
        config = json.dumps({"channel_type": "mail", "settings": {"smtp_host": "smtp.test.com", "smtp_pwd": "s3cret"}})
        out = StringIO()

        call_command("configure_channel", "tenant_test", "--config", config, stdout=out)

        output = out.getvalue()
        assert "s3cret" not in output
        assert SENSITIVE_MASK in output
        assert "smtp.test.com" in output

    def test_invalid_json_raises(self):
        with pytest.raises(ValidationError):
            call_command("configure_channel", "tenant_test", "--config", "not-json")

    def test_missing_channel_type_raises(self):
        with pytest.raises(ValidationError):
            call_command("configure_channel", "tenant_test", "--config", json.dumps({"settings": {}}))
