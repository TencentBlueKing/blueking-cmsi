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
from django.core.management import CommandError, call_command

from bkcmsi.apps.channel.management.commands.configure_sender import Command
from bkcmsi.apps.channel.models import SenderBinding

pytestmark = pytest.mark.django_db

ROBOT_KEY_SENTINEL = "robot-webhook-key-0123456789abcdef0123456789abcdef"
TARGET = {"tenant": "tenant-a", "app_code": "bk-monitor", "channel_type": "rtx"}


def test_configure_sender_creates_and_updates():
    call_command("configure_sender", **TARGET, sender="notice-a", remark="first")
    call_command("configure_sender", **TARGET, sender="notice-b", remark="second")

    binding = SenderBinding.objects.get()
    assert binding.channel_type == "rtx"
    assert binding.sender == "notice-b"
    assert binding.sender_type == ""
    assert binding.enabled is True
    assert binding.remark == "second"


def test_configure_sender_keeps_type_as_given():
    call_command("configure_sender", **TARGET, sender="robot-key", type="robot")

    binding = SenderBinding.objects.get()
    assert binding.sender == "robot-key"
    assert binding.sender_type == "robot"


def test_configure_sender_binds_each_channel_separately():
    call_command("configure_sender", **TARGET, sender="notice-a")
    call_command(
        "configure_sender", tenant="tenant-a", app_code="bk-monitor", channel_type="mail", sender="noreply@example.com"
    )

    assert dict(SenderBinding.objects.values_list("channel_type", "sender")) == {
        "rtx": "notice-a",
        "mail": "noreply@example.com",
    }


def test_command_options():
    parser = Command().create_parser("manage.py", "configure_sender")

    assert "--sender" in parser._option_string_actions
    assert parser._option_string_actions["--type"].choices is None
    assert "rtx" in parser._option_string_actions["--channel-type"].choices
    assert "--sender-env" not in parser._option_string_actions


def test_configure_sender_rejects_unknown_channel_type():
    with pytest.raises(CommandError):
        call_command("configure_sender", tenant="tenant-a", app_code="bk-monitor", channel_type="pigeon", sender="x")


def test_configure_sender_disables_existing_binding():
    binding = SenderBinding.objects.create(
        tenant_id="tenant-a", app_code="bk-monitor", channel_type="rtx", sender="notice-a"
    )

    call_command("configure_sender", **TARGET, disable=True)

    binding.refresh_from_db()
    assert binding.enabled is False


def test_configure_sender_deletes_existing_binding():
    SenderBinding.objects.create(tenant_id="tenant-a", app_code="bk-monitor", channel_type="rtx", sender="notice-a")

    call_command("configure_sender", **TARGET, delete=True)

    assert not SenderBinding.objects.exists()


@pytest.mark.parametrize("action", [{"disable": True}, {"delete": True}])
def test_configure_sender_rejects_action_on_other_channel(action):
    SenderBinding.objects.create(tenant_id="tenant-a", app_code="bk-monitor", channel_type="mail", sender="m@x")

    with pytest.raises(CommandError, match="does not exist"):
        call_command("configure_sender", **TARGET, **action)


def test_configure_sender_requires_sender_for_create_or_update():
    with pytest.raises(CommandError, match="sender"):
        call_command("configure_sender", **TARGET)


@pytest.mark.parametrize(
    ("tenant", "app_code"),
    [
        (None, "bk-monitor"),
        ("*", "bk-monitor"),
        ("tenant-a", "bk-*"),
        ("", "bk-monitor"),
        ("tenant-a", ""),
    ],
)
def test_configure_sender_rejects_invalid_target(tenant, app_code):
    with pytest.raises(CommandError):
        call_command("configure_sender", tenant=tenant, app_code=app_code, channel_type="rtx", sender="notice-a")


@pytest.mark.parametrize("action", [{"disable": True}, {"delete": True}])
def test_configure_sender_rejects_sender_with_action(action):
    with pytest.raises(CommandError):
        call_command("configure_sender", **TARGET, sender="notice-a", **action)


def test_configure_sender_rejects_disable_and_delete_together():
    with pytest.raises(CommandError):
        call_command("configure_sender", **TARGET, disable=True, delete=True)


def test_configure_actions_print_fixed_messages(capsys):
    outputs = []
    call_command("configure_sender", **TARGET, sender=ROBOT_KEY_SENTINEL)
    outputs.append(capsys.readouterr())
    assert SenderBinding.objects.get().sender == ROBOT_KEY_SENTINEL

    call_command("configure_sender", **TARGET, sender=ROBOT_KEY_SENTINEL, remark="updated")
    outputs.append(capsys.readouterr())

    call_command("configure_sender", **TARGET, disable=True)
    outputs.append(capsys.readouterr())

    call_command("configure_sender", **TARGET, delete=True)
    outputs.append(capsys.readouterr())

    expected_messages = ["Created", "Updated", "Disabled", "Deleted"]
    for captured, expected_message in zip(outputs, expected_messages, strict=True):
        assert ROBOT_KEY_SENTINEL not in captured.out
        assert ROBOT_KEY_SENTINEL not in captured.err
        assert expected_message in captured.out
