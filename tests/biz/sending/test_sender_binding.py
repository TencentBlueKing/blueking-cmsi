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

from bkcmsi.apps.channel.models import SenderBinding
from bkcmsi.biz.sending.sender import MessageSender
from bkcmsi.plugins.models import Sender

pytestmark = pytest.mark.django_db

ROBOT_KEY_SENTINEL = "robot-webhook-key-0123456789abcdef0123456789abcdef"


def _bind(channel_type="rtx", sender=ROBOT_KEY_SENTINEL, sender_type="robot", enabled=True):
    return SenderBinding.objects.create(
        tenant_id="tenant-a",
        app_code="bk-monitor",
        channel_type=channel_type,
        sender=sender,
        sender_type=sender_type,
        enabled=enabled,
    )


class TestGetBoundSender:
    def test_returns_enabled_binding(self):
        _bind()

        assert MessageSender._get_bound_sender("tenant-a", "bk-monitor", "rtx") == Sender(ROBOT_KEY_SENTINEL, "robot")

    def test_returns_none_without_binding(self):
        assert MessageSender._get_bound_sender("tenant-a", "bk-monitor", "rtx") is None

    def test_ignores_disabled_binding(self):
        _bind(enabled=False)

        assert MessageSender._get_bound_sender("tenant-a", "bk-monitor", "rtx") is None

    def test_binding_only_applies_to_its_channel(self):
        _bind(channel_type="mail", sender="noreply@example.com", sender_type="")

        assert MessageSender._get_bound_sender("tenant-a", "bk-monitor", "rtx") is None
        assert MessageSender._get_bound_sender("tenant-a", "bk-monitor", "mail") == Sender("noreply@example.com")

    def test_logs_resolved_binding(self, caplog):
        _bind()

        with caplog.at_level("INFO", logger="bkcmsi.biz.sending.sender"):
            MessageSender._get_bound_sender("tenant-a", "bk-monitor", "rtx")

        assert (
            f"sender_resolved tenant_id=tenant-a app_code=bk-monitor channel_type=rtx "
            f"sender_type=robot sender={ROBOT_KEY_SENTINEL}"
        ) in caplog.text
