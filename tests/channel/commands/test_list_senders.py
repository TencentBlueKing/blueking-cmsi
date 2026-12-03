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
from django.core.management import call_command

from bkcmsi.apps.channel.models import SenderBinding

pytestmark = pytest.mark.django_db

ROBOT_KEY_SENTINEL = "robot-webhook-key-0123456789abcdef0123456789abcdef"


def _binding(tenant_id, app_code, sender, channel_type="rtx", sender_type="app", enabled=True, remark=""):
    return SenderBinding.objects.create(
        tenant_id=tenant_id,
        app_code=app_code,
        channel_type=channel_type,
        sender=sender,
        sender_type=sender_type,
        enabled=enabled,
        remark=remark,
    )


def _list_bindings(**options):
    stdout = StringIO()
    call_command("list_senders", stdout=stdout, **options)
    return json.loads(stdout.getvalue())


def test_list_senders_returns_stably_sorted_bindings():
    _binding("tenant-b", "app-a", "sender-3")
    _binding("tenant-a", "app-b", "sender-2", sender_type="robot", enabled=False, remark="disabled")
    _binding("tenant-a", "app-a", "sender-1", channel_type="rtx")
    _binding("tenant-a", "app-a", "noreply@example.com", channel_type="mail", sender_type="")

    assert _list_bindings() == [
        {
            "tenant_id": "tenant-a",
            "app_code": "app-a",
            "channel_type": "mail",
            "sender": "noreply@example.com",
            "sender_type": "",
            "enabled": True,
            "remark": "",
        },
        {
            "tenant_id": "tenant-a",
            "app_code": "app-a",
            "channel_type": "rtx",
            "sender": "sender-1",
            "sender_type": "app",
            "enabled": True,
            "remark": "",
        },
        {
            "tenant_id": "tenant-a",
            "app_code": "app-b",
            "channel_type": "rtx",
            "sender": "sender-2",
            "sender_type": "robot",
            "enabled": False,
            "remark": "disabled",
        },
        {
            "tenant_id": "tenant-b",
            "app_code": "app-a",
            "channel_type": "rtx",
            "sender": "sender-3",
            "sender_type": "app",
            "enabled": True,
            "remark": "",
        },
    ]


def test_list_senders_filters_tenant_app_code_and_channel_type_exactly():
    _binding("tenant-a", "app-a", "sender-target")
    _binding("tenant-a", "app-a", "sender-other-channel", channel_type="mail")
    _binding("tenant-a-extra", "app-a", "sender-other-tenant")
    _binding("tenant-a", "app-a-extra", "sender-other-app")

    assert _list_bindings(tenant="tenant-a", app_code="app-a", channel_type="rtx") == [
        {
            "tenant_id": "tenant-a",
            "app_code": "app-a",
            "channel_type": "rtx",
            "sender": "sender-target",
            "sender_type": "app",
            "enabled": True,
            "remark": "",
        }
    ]


def test_list_senders_returns_empty_list_when_no_binding_matches():
    assert _list_bindings(tenant="missing") == []


def test_list_senders_prints_sender(capsys):
    _binding("tenant-a", "app-a", ROBOT_KEY_SENTINEL)

    call_command("list_senders")

    captured = capsys.readouterr()
    assert ROBOT_KEY_SENTINEL in captured.out
    assert ROBOT_KEY_SENTINEL not in captured.err
