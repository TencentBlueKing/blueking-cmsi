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

import pytest

from bkcmsi.apps.channel.constants import ChannelTypeEnum
from bkcmsi.biz.channel.channel_resolver import ResolvedChannel
from bkcmsi.biz.sending.custom_channel import (
    build_custom_channel_payload,
    call_custom_channel_url,
    forward_to_custom_channel,
)
from bkcmsi.biz.sending.models import ForwardResult, SendCommand
from bkcmsi.components.bk_user import BkUserProfile
from bkcmsi.utils.std_error import APIError

USER_DETAILS = {
    "alice": BkUserProfile(
        username="alice",
        data_source_id=1,
        login_name="alice_login",
        email="alice@example.com",
        phone="13800000001",
        phone_country_code="86",
        wx_userid="alice_wx",
    ),
    "bob": BkUserProfile(username="bob", data_source_id=1, login_name="bob_login", phone_country_code="86"),
}


CUSTOM_CHANNEL = ResolvedChannel(1, "tenant_a", "mail", {}, custom_channel_url="https://example.com/send")
CUSTOM_CHANNEL_MODULE = "bkcmsi.biz.sending.custom_channel"


def _command(channel_type, message_data):
    """按 v1 接口层的方式，把收件人字段从消息内容中拆出来"""
    data = dict(message_data)
    receivers = data.pop("receiver", None) or []
    usernames = data.pop("receiver__username", None) or []
    cc = data.pop("cc", None) or []
    cc_usernames = data.pop("cc__username", None) or []
    return SendCommand(
        "tenant_a", channel_type, data, receivers=receivers, usernames=usernames, cc=cc, cc_usernames=cc_usernames
    )


@pytest.fixture
def user_lookup(mocker):
    def _lookup(tenant_id: str, usernames_csv: str) -> dict[str, BkUserProfile]:
        return {name: USER_DETAILS[name] for name in usernames_csv.split(",") if name in USER_DETAILS}

    return mocker.patch(f"{CUSTOM_CHANNEL_MODULE}.get_user_detail_infos", side_effect=_lookup)


class TestBuildCustomChannelPayload:
    def test_mail_resolves_receiver_and_cc_usernames_to_emails(self, user_lookup):
        payload, invalid = build_custom_channel_payload(
            _command(
                "mail",
                {"title": "t", "content": "c", "receiver__username": ["alice", "ghost"], "cc__username": ["alice"]},
            )
        )

        assert payload == {
            "title": "t",
            "content": "c",
            "receiver": ["alice@example.com"],
            "cc": ["alice@example.com"],
            "invalid_usernames": ["ghost"],
        }
        assert invalid == ["ghost"]

    def test_mail_keeps_direct_receiver_and_resolves_cc_usernames(self, user_lookup):
        payload, invalid = build_custom_channel_payload(
            _command("mail", {"title": "t", "receiver": ["x@example.com"], "cc__username": ["alice"]})
        )

        assert payload["receiver"] == ["x@example.com"]
        assert payload["cc"] == ["alice@example.com"]
        assert "cc__username" not in payload
        assert invalid == []

    def test_user_without_contact_info_is_invalid(self, user_lookup):
        payload, invalid = build_custom_channel_payload(_command("mail", {"receiver__username": ["alice", "bob"]}))

        assert payload["receiver"] == ["alice@example.com"]
        assert payload["invalid_usernames"] == ["bob"]
        assert invalid == ["bob"]

    @pytest.mark.parametrize("channel_type", ["sms", "voice"])
    def test_phone_channels_resolve_to_readme_phone_objects(self, channel_type, user_lookup):
        payload, invalid = build_custom_channel_payload(
            _command(channel_type, {"content": "c", "receiver__username": ["alice", "bob"]})
        )

        assert payload == {
            "content": "c",
            "receiver": [{"phone": "13800000001", "phone_country_code": "86"}],
            "invalid_usernames": ["bob"],
        }
        assert invalid == ["bob"]

    def test_weixin_resolves_to_wx_userids(self, user_lookup):
        payload, invalid = build_custom_channel_payload(
            _command("weixin", {"heading": "h", "message": "m", "receiver__username": ["alice", "ghost"]})
        )

        assert payload == {
            "heading": "h",
            "message": "m",
            "receiver": ["alice_wx"],
            "invalid_usernames": ["ghost"],
        }
        assert invalid == ["ghost"]

    def test_rtx_is_forwarded_unchanged(self, user_lookup):
        message_data = {"title": "t", "content": "c", "receiver__username": ["alice"]}

        payload, invalid = build_custom_channel_payload(_command("rtx", message_data))

        assert payload == message_data
        assert invalid == []
        user_lookup.assert_not_called()

    def test_direct_receiver_is_forwarded_unchanged_without_resolving(self, user_lookup):
        message_data = {"content": "c", "receiver": [{"phone": "13800000009", "phone_country_code": "86"}]}

        payload, invalid = build_custom_channel_payload(_command("sms", message_data))

        assert payload == message_data
        assert invalid == []
        user_lookup.assert_not_called()

    def test_mail_usernames_are_resolved_in_one_lookup(self, user_lookup):
        build_custom_channel_payload(_command("mail", {"receiver__username": ["alice"], "cc__username": ["bob"]}))

        user_lookup.assert_called_once_with("tenant_a", "alice,bob")

    def test_channel_type_enum_member_is_accepted(self, user_lookup):
        payload, _ = build_custom_channel_payload(_command(ChannelTypeEnum.WEIXIN, {"receiver__username": ["alice"]}))

        assert payload["receiver"] == ["alice_wx"]

    def test_command_is_not_mutated(self, user_lookup):
        command = SendCommand("tenant_a", "mail", {"title": "t"}, usernames=["alice"], cc_usernames=["alice"])

        build_custom_channel_payload(command)

        assert command.message_data == {"title": "t"}
        assert command.usernames == ["alice"]
        assert command.cc_usernames == ["alice"]


@pytest.fixture
def custom_sender(mocker):
    return mocker.patch(f"{CUSTOM_CHANNEL_MODULE}.call_custom_channel_url", return_value=(True, {"result": "ok"}))


class TestForwardToCustomChannel:
    def test_forwards_message_data(self, custom_sender):
        command = SendCommand("tenant_a", "mail", {"title": "hello"})

        result = forward_to_custom_channel(command, CUSTOM_CHANNEL)

        assert result == ForwardResult(
            channel_id=1,
            response={"result": "ok"},
            message="Called the custom channel service successfully",
        )
        custom_sender.assert_called_once_with("https://example.com/send", {"title": "hello"})

    def test_forwards_resolved_receivers_and_keeps_invalid_ones(self, custom_sender, mocker):
        user_detail_resolver = mocker.patch(
            f"{CUSTOM_CHANNEL_MODULE}.get_user_detail_infos",
            return_value={"alice": BkUserProfile(username="alice", data_source_id=1, email="alice@example.com")},
        )
        command = SendCommand("tenant_a", "mail", {"title": "hello"}, usernames=["alice", "ghost"])

        result = forward_to_custom_channel(command, CUSTOM_CHANNEL)

        assert result.invalid_receivers == ["ghost"]
        user_detail_resolver.assert_called_once_with("tenant_a", "alice,ghost")
        custom_sender.assert_called_once_with(
            "https://example.com/send",
            {"title": "hello", "receiver": ["alice@example.com"], "invalid_usernames": ["ghost"]},
        )

    def test_failure_raises_without_url_or_downstream_error(self, custom_sender):
        custom_sender.return_value = (False, {"error": "HTTPConnectionPool(host='upstream.example.invalid')"})

        with pytest.raises(APIError) as exc_info:
            forward_to_custom_channel(SendCommand("tenant_a", "mail", {"title": "hello"}), CUSTOM_CHANNEL)

        error = exc_info.value
        assert error.code == "CALL_CUSTOM_CHANNEL_FAILED"
        assert error.status_code == 500
        assert error.message == "Failed to call the custom channel"
        assert error.data is None

    def test_all_invalid_receivers_raise_without_calling(self, custom_sender, mocker):
        mocker.patch(f"{CUSTOM_CHANNEL_MODULE}.get_user_detail_infos", return_value={})

        with pytest.raises(APIError) as exc_info:
            forward_to_custom_channel(
                SendCommand("tenant_a", "mail", {"title": "hello"}, usernames=["ghost"]), CUSTOM_CHANNEL
            )

        custom_sender.assert_not_called()
        assert exc_info.value.code == "INVALID_RECEIVER"
        assert exc_info.value.status_code == 400
        assert exc_info.value.data == {"failed": ["ghost"]}


def test_call_custom_channel_url_masks_sensitive_log_fields(mocker, caplog):
    http_post = mocker.patch(f"{CUSTOM_CHANNEL_MODULE}.http_post", return_value=(True, {"token": "resp-secret"}))
    url = "https://example.com/send?key=url-secret&x=1"
    data = {"content": "hello", "wx_qy_corpsecret": "body-secret"}

    with caplog.at_level(logging.DEBUG, logger=CUSTOM_CHANNEL_MODULE):
        ok, response = call_custom_channel_url(url, data)

    assert ok is True
    assert response == {"token": "resp-secret"}
    http_post.assert_called_once_with(url, data, timeout=30)
    assert "hello" in caplog.text
    assert "url=https://example.com/send," in caplog.text
    for secret in ("url-secret", "body-secret", "resp-secret"):
        assert secret not in caplog.text


def test_custom_channel_failure_logs_only_error_at_info(mocker, caplog):
    mocker.patch(f"{CUSTOM_CHANNEL_MODULE}.http_post", return_value=(False, {"error": "timeout"}))

    with caplog.at_level(logging.INFO, logger=CUSTOM_CHANNEL_MODULE):
        call_custom_channel_url("https://example.com/send", {"content": "hello"})

    assert "timeout" in caplog.text
    assert "hello" not in caplog.text
    assert [record.levelno for record in caplog.records if record.name == CUSTOM_CHANNEL_MODULE] == [logging.ERROR]
