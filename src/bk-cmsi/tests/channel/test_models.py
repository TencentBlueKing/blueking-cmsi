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
from django.db import IntegrityError

from bkcmsi.apps.channel.constants import ChannelTypeEnum
from bkcmsi.apps.channel.models import ChannelType, SenderBinding

pytestmark = pytest.mark.django_db

ROBOT_KEY_SENTINEL = "robot-webhook-key-0123456789abcdef0123456789abcdef"


class TestChannelType:
    def test_channel_type_enum_is_string_enum(self):
        assert isinstance(ChannelTypeEnum.RTX, str)
        assert str(ChannelTypeEnum.RTX) == "rtx"

    def test_unique_type_constraint(self, mail_channel_type):
        with pytest.raises(IntegrityError):
            ChannelType.objects.create(type="mail", name="另一个邮件")


class TestTenantChannel:
    def test_str_representation(self, default_mail_channel):
        assert "default" in str(default_mail_channel)
        assert "邮件" in str(default_mail_channel)

    def test_is_customized_false(self, default_mail_channel):
        assert default_mail_channel.is_customized is False

    def test_is_customized_true(self, custom_mail_channel):
        assert custom_mail_channel.is_customized is True


class TestSenderBinding:
    def test_unique_by_tenant_app_and_channel(self):
        SenderBinding.objects.create(tenant_id="tenant-a", app_code="bk-monitor", channel_type="rtx", sender="a")
        with pytest.raises(IntegrityError):
            SenderBinding.objects.create(tenant_id="tenant-a", app_code="bk-monitor", channel_type="rtx", sender="b")

    def test_same_app_can_bind_each_channel(self):
        SenderBinding.objects.create(tenant_id="tenant-a", app_code="bk-monitor", channel_type="rtx", sender="a")
        SenderBinding.objects.create(tenant_id="tenant-a", app_code="bk-monitor", channel_type="mail", sender="b")

        assert SenderBinding.objects.count() == 2

    def test_sender_type_defaults_to_empty(self):
        binding = SenderBinding.objects.create(
            tenant_id="tenant-a", app_code="bk-monitor", channel_type="rtx", sender="a"
        )

        assert binding.sender_type == ""


def test_sender_binding_str_includes_sender():
    binding = SenderBinding(
        tenant_id="tenant-a",
        app_code="bk-monitor",
        channel_type="rtx",
        sender=ROBOT_KEY_SENTINEL,
    )

    representation = str(binding)

    assert ROBOT_KEY_SENTINEL in representation
