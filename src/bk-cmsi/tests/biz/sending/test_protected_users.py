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

import logging
from unittest.mock import MagicMock

import pytest
from django.test import override_settings

from bkcmsi.biz.channel.channel_resolver import ResolvedChannel
from bkcmsi.biz.quota import QuotaExceeded
from bkcmsi.biz.sending.custom_channel import forward_to_custom_channel
from bkcmsi.biz.sending.models import ForwardResult, SendCommand, SendContext
from bkcmsi.biz.sending.sender import MessageSender
from bkcmsi.components.bk_user import BkUserProfile
from bkcmsi.utils.std_error import APIError

pytestmark = pytest.mark.django_db

PROTECTED = frozenset({("tenant-a", "admin")})


def _command(tenant_id="tenant-a", usernames=None, extra=None, cc=None, cc_usernames=None):
    return SendCommand(
        tenant_id,
        "mail",
        dict(extra or {}),
        usernames=usernames or [],
        cc=cc or [],
        cc_usernames=cc_usernames or [],
    )


def _channel(url="https://example.com/send"):
    return ResolvedChannel(1, "tenant-a", "mail", {}, custom_channel_url=url)


def _user_details(tenant_id, usernames):
    return {
        name: BkUserProfile(username=name, data_source_id=1, email=f"{name}@example.com")
        for name in usernames.split(",")
    }


@pytest.fixture
def custom_sender(mocker):
    return mocker.patch("bkcmsi.biz.sending.custom_channel.call_custom_channel_url", return_value=(True, {"ok": True}))


@pytest.fixture
def user_detail_resolver(mocker):
    return mocker.patch("bkcmsi.biz.sending.custom_channel.get_user_detail_infos", side_effect=_user_details)


@pytest.fixture
def make_service(mocker, sender_deps):
    """渠道为自定义渠道，转发走真实的 forward_to_custom_channel"""

    def make(quota_guard=None):
        sender_deps.resolve_channel.return_value = _channel()
        mocker.patch("bkcmsi.biz.sending.sender.forward_to_custom_channel", new=forward_to_custom_channel)
        if quota_guard is not None:
            mocker.patch("bkcmsi.biz.sending.sender.QuotaGuard", return_value=quota_guard)
        return MessageSender()

    return make


@override_settings(PROTECTED_USERS=PROTECTED, PROTECTED_USERS_ALLOWED_APP_CODES=frozenset())
def test_drops_protected_user_and_keeps_others():
    command = _command(usernames=["admin", "user-a"])
    new_command, dropped = MessageSender._drop_protected_users(command, "bk_job")
    assert dropped == ["admin"]
    assert new_command.usernames == ["user-a"]
    assert command.usernames == ["admin", "user-a"]


@override_settings(PROTECTED_USERS=PROTECTED, PROTECTED_USERS_ALLOWED_APP_CODES=frozenset({"bk_monitor"}))
def test_allowlisted_app_is_not_filtered():
    command = _command(usernames=["admin", "user-a"])
    new_command, dropped = MessageSender._drop_protected_users(command, "bk_monitor")
    assert dropped == []
    assert new_command is command


@override_settings(PROTECTED_USERS=PROTECTED, PROTECTED_USERS_ALLOWED_APP_CODES=frozenset({"bk_monitor"}))
def test_allowlisted_app_requires_exact_match():
    command = _command(usernames=["admin"])

    new_command, dropped = MessageSender._drop_protected_users(command, " bk_monitor ")

    assert dropped == ["admin"]
    assert new_command.usernames == []


@override_settings(PROTECTED_USERS=PROTECTED, PROTECTED_USERS_ALLOWED_APP_CODES=frozenset())
def test_same_username_in_other_tenant_is_kept():
    _, dropped = MessageSender._drop_protected_users(_command(tenant_id="tenant-b", usernames=["admin"]), "bk_job")
    assert dropped == []


@override_settings(PROTECTED_USERS=PROTECTED, PROTECTED_USERS_ALLOWED_APP_CODES=frozenset())
def test_direct_receiver_is_not_filtered():
    command = _command(usernames=None, extra={"receiver": ["admin@example.com"]})
    new_command, dropped = MessageSender._drop_protected_users(command, "bk_job")
    assert dropped == []
    assert new_command is command


@override_settings(PROTECTED_USERS=frozenset(), PROTECTED_USERS_ALLOWED_APP_CODES=frozenset({"bk_monitor"}))
def test_empty_protected_users_disables_filter():
    command = _command(usernames=["admin"])
    new_command, dropped = MessageSender._drop_protected_users(command, "bk_job")
    assert dropped == []
    assert new_command is command


@override_settings(PROTECTED_USERS=PROTECTED, PROTECTED_USERS_ALLOWED_APP_CODES=frozenset())
def test_username_and_tenant_require_exact_match():
    _, dropped = MessageSender._drop_protected_users(
        _command(tenant_id=" tenant-a ", usernames=[" admin ", "user-a"]),
        "bk_job",
    )
    assert dropped == []


@override_settings(PROTECTED_USERS=PROTECTED, PROTECTED_USERS_ALLOWED_APP_CODES=frozenset())
def test_blank_app_code_does_not_bypass():
    _, dropped = MessageSender._drop_protected_users(_command(usernames=["admin"]), "")
    assert dropped == ["admin"]


@override_settings(PROTECTED_USERS=PROTECTED, PROTECTED_USERS_ALLOWED_APP_CODES=frozenset())
def test_all_dropped_skips_quota_and_send(make_service, caplog, custom_sender):
    quota_guard = MagicMock()
    service = make_service(quota_guard=quota_guard)

    with (
        caplog.at_level(logging.INFO, logger="bkcmsi.biz.sending.sender"),
        pytest.raises(APIError) as exc_info,
    ):
        service.send(
            _command(usernames=["admin"]),
            SendContext({}, app_code="bk_job"),
        )

    assert exc_info.value.code == "ALL_RECEIVERS_FILTERED"
    assert exc_info.value.data is None
    quota_guard.check.assert_not_called()
    custom_sender.assert_not_called()
    assert "skip protected user tenant=tenant-a user=admin app=bk_job" in caplog.text


@override_settings(PROTECTED_USERS=PROTECTED, PROTECTED_USERS_ALLOWED_APP_CODES=frozenset())
def test_partial_drop_sends_remaining_and_counts_quota(make_service, custom_sender, user_detail_resolver):
    quota_guard = MagicMock()
    service = make_service(quota_guard=quota_guard)
    command = _command(usernames=["admin", "user-a"], extra={"title": "hello"})

    result = service.send(command, SendContext({}, app_code="bk_job"))

    assert isinstance(result, ForwardResult)
    quota_guard.check.assert_called_once_with("tenant-a", "bk_job", "mail", 1)
    user_detail_resolver.assert_called_once_with("tenant-a", "user-a")
    custom_sender.assert_called_once_with(
        "https://example.com/send",
        {"receiver": ["user-a@example.com"], "title": "hello", "invalid_usernames": []},
    )
    quota_guard.commit.assert_called_once_with("tenant-a", "bk_job", "mail", 1)


@override_settings(PROTECTED_USERS=PROTECTED, PROTECTED_USERS_ALLOWED_APP_CODES=frozenset())
def test_drops_protected_user_in_mail_cc_username(make_service, custom_sender, user_detail_resolver):
    quota_guard = MagicMock()
    service = make_service(quota_guard=quota_guard)
    command = _command(
        usernames=["user-a"],
        extra={"title": "hello"},
        cc_usernames=["admin", "user-b"],
    )

    result = service.send(command, SendContext({}, app_code="bk_job"))

    assert isinstance(result, ForwardResult)
    # 过滤掉 admin 后剩余 1 个主收件人 + 1 个抄送人 = 2
    quota_guard.check.assert_called_once_with("tenant-a", "bk_job", "mail", 2)
    quota_guard.commit.assert_called_once_with("tenant-a", "bk_job", "mail", 2)
    custom_sender.assert_called_once_with(
        "https://example.com/send",
        {
            "receiver": ["user-a@example.com"],
            "cc": ["user-b@example.com"],
            "title": "hello",
            "invalid_usernames": [],
        },
    )
    assert command.cc_usernames == ["admin", "user-b"]


@override_settings(PROTECTED_USERS=PROTECTED, PROTECTED_USERS_ALLOWED_APP_CODES=frozenset())
def test_all_primary_dropped_raises_even_with_cc(make_service, custom_sender):
    quota_guard = MagicMock()
    service = make_service(quota_guard=quota_guard)
    command = _command(usernames=["admin"], extra={"title": "hello"}, cc=["other@example.com"])

    with pytest.raises(APIError) as exc_info:
        service.send(command, SendContext({}, app_code="bk_job"))

    assert exc_info.value.code == "ALL_RECEIVERS_FILTERED"
    quota_guard.check.assert_not_called()
    custom_sender.assert_not_called()


@override_settings(PROTECTED_USERS=PROTECTED, PROTECTED_USERS_ALLOWED_APP_CODES=frozenset())
def test_quota_block_uses_remaining_count(make_service, custom_sender):
    quota_guard = MagicMock()
    quota_guard.check.side_effect = QuotaExceeded
    service = make_service(quota_guard=quota_guard)

    with pytest.raises(APIError) as exc_info:
        service.send(
            _command(usernames=["admin", "user-a"], extra={"title": "hello"}),
            SendContext({}, app_code="bk_job"),
        )

    quota_guard.check.assert_called_once_with("tenant-a", "bk_job", "mail", 1)
    quota_guard.commit.assert_not_called()
    custom_sender.assert_not_called()
    assert exc_info.value.code == "QUOTA_EXCEEDED"


@override_settings(PROTECTED_USERS=PROTECTED, PROTECTED_USERS_ALLOWED_APP_CODES=frozenset({"bk_monitor"}))
def test_allowlisted_app_does_not_log_skip(make_service, caplog, custom_sender, user_detail_resolver):
    service = make_service()
    with caplog.at_level(logging.INFO, logger="bkcmsi.biz.sending.sender"):
        service.send(
            _command(usernames=["admin"]),
            SendContext({}, app_code="bk_monitor"),
        )
    assert "skip protected user" not in caplog.text
