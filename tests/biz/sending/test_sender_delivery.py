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

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from bkcmsi.biz.channel.channel_resolver import ResolvedChannel
from bkcmsi.biz.sending.models import AdapterFailure, AdapterOutcome, DeliveryResult, SendCommand, SendContext
from bkcmsi.biz.sending.recipients import DeliveryBatch, Resolution
from bkcmsi.biz.sending.sender import MessageSender
from bkcmsi.plugins.builtin.exceptions import BuiltinConfigError
from bkcmsi.plugins.constants import AddressType, RecipientFailureReason
from bkcmsi.plugins.models import AdapterSendResult, Address, DeliveryItem, Sender
from bkcmsi.utils.std_error import APIError

SENDER_MODULE = "bkcmsi.biz.sending.sender"
ROBOT_KEY_SENTINEL = "robot-webhook-key-0123456789abcdef0123456789abcdef"
CUSTOM_URL = "https://example.com/send"


def _channel(custom_channel_url=""):
    return ResolvedChannel(
        id=1,
        tenant_id="tenant_a",
        channel_type="mail",
        settings={"smtp_host": "smtp.example.com"},
        custom_channel_url=custom_channel_url,
    )


def _command(message_data, tenant_id="tenant_a", channel_type="mail"):
    """按 v1 接口层的方式，把收件人字段从消息内容中拆出来"""
    data = dict(message_data)
    receivers = data.pop("receiver", None) or []
    usernames = data.pop("receiver__username", None) or []
    return SendCommand(tenant_id, channel_type, data, receivers=receivers, usernames=usernames)


@pytest.fixture
def make_service(mocker, sender_deps):
    """返回 send 与各协作函数的 mock；投递走真实的 _deliver_batches，只替换 adapter 注册表"""

    def make(batches=(), adapters=None, not_found=(), channel=None, sender=None, credential_headers=None):
        adapters = adapters or {}

        def resolve_adapter(adapter_id):
            adapter = adapters[adapter_id]
            if isinstance(adapter, Exception):
                raise adapter
            return MagicMock(return_value=adapter)

        mocker.patch(f"{SENDER_MODULE}.get_adapter_cls", side_effect=resolve_adapter)
        mocker.patch(f"{SENDER_MODULE}.get_all_credential_headers", return_value=credential_headers or {})
        sender_deps.resolve_channel.return_value = channel or _channel()
        sender_deps.get_bound_sender.return_value = sender
        sender_deps.resolve_recipients.return_value = Resolution(batches=list(batches), not_found=list(not_found))
        return SimpleNamespace(send=MessageSender().send, **vars(sender_deps))

    return make


def _item(key, value=None):
    return DeliveryItem(key, Address(AddressType.EMAIL, value or f"{key}@example.com"))


def _adapter(**result):
    adapter = MagicMock()
    adapter.send.return_value = AdapterSendResult(**result)
    return adapter


class TestCustomChannel:
    def test_forwards_without_resolving_recipients_or_sender(self, make_service):
        service = make_service(channel=_channel(CUSTOM_URL))
        command = _command({"title": "hello"})

        result = service.send(command, SendContext({}))

        assert result is service.forward_to_custom_channel.return_value
        service.forward_to_custom_channel.assert_called_once_with(command, service.resolve_channel.return_value)
        service.resolve_recipients.assert_not_called()
        service.get_bound_sender.assert_not_called()


class TestDelivery:
    def test_sends_items_with_credentials_and_without_receiver_fields(self, make_service):
        adapter = _adapter(succeeded=["a@example.com"], message="sent")
        service = make_service(
            [DeliveryBatch("tof", items=[_item("a@example.com", "a@example.com")])],
            {"tof": adapter},
            credential_headers={"token": "X-Adapter-Token", "missing": "X-Missing"},
        )
        command = _command({"receiver": ["a@example.com"], "title": "hello"})

        result = service.send(command, SendContext({"X-Adapter-Token": "secret"}))

        assert result == DeliveryResult(channel_id=1, outcomes=[AdapterOutcome("tof", ["a@example.com"], {}, "sent")])
        channel_type, settings, items, message_data, context = adapter.send.call_args.args
        assert (channel_type, settings) == ("mail", {"smtp_host": "smtp.example.com"})
        assert items == [_item("a@example.com", "a@example.com")]
        assert message_data == {"title": "hello"}
        assert context.extra_credentials == {"token": "secret"}

    def test_adapter_receives_sender_bound_to_calling_app(self, make_service):
        adapter = _adapter(succeeded=["u1"])
        sender = Sender(ROBOT_KEY_SENTINEL, type="robot")
        service = make_service([DeliveryBatch("builtin", items=[_item("u1")])], {"builtin": adapter}, sender=sender)

        service.send(_command({"receiver": ["u1"]}), SendContext({}, app_code="bk-monitor"))

        service.get_bound_sender.assert_called_once_with("tenant_a", "bk-monitor", "mail")
        assert adapter.send.call_args.args[4].sender is sender

    @pytest.mark.parametrize(
        ("reason", "expected_code", "expected_status", "expected_message"),
        [
            (RecipientFailureReason.REQUEST_ERROR, "SEND_FAILED", 500, "Failed to send to some or all receivers"),
            (RecipientFailureReason.INVALID_RECEIVER, "INVALID_RECEIVER", 400, "Invalid receiver"),
        ],
    )
    def test_direct_total_failure_raises_with_adapter_details(
        self, make_service, reason, expected_code, expected_status, expected_message
    ):
        adapter = _adapter(failed={"a@example.com": reason}, message="SMTP down")
        service = make_service(
            [DeliveryBatch("builtin", items=[_item("a@example.com", "a@example.com")])], {"builtin": adapter}
        )

        with pytest.raises(APIError) as exc_info:
            service.send(_command({"receiver": ["a@example.com"]}), SendContext({}))

        error = exc_info.value
        assert (error.code, error.status_code, error.message) == (expected_code, expected_status, expected_message)
        assert error.details == [
            {"adapter_id": "builtin", "code": reason, "message": "SMTP down", "failed": ["a@example.com"]}
        ]
        assert error.data["failed"] == ["a@example.com"]

    def test_multiple_adapters_can_partially_succeed(self, make_service):
        service = make_service(
            [DeliveryBatch("builtin", items=[_item("user_a")]), DeliveryBatch("partner", items=[_item("user_b")])],
            {
                "builtin": _adapter(succeeded=["user_a"], message="sent"),
                "partner": _adapter(failed={"user_b": RecipientFailureReason.REQUEST_ERROR}, message="request failed"),
            },
        )

        result = service.send(_command({"receiver__username": ["user_a", "user_b"]}), SendContext({}))

        assert result.succeeded == ["user_a"]
        assert result.failed == ["user_b"]
        assert not result.has_only_invalid_receivers

    @pytest.mark.parametrize("crash_at", ["resolve", "send"])
    def test_crashing_adapter_fails_only_its_batch(self, make_service, crash_at):
        partner = MagicMock()
        partner.send.side_effect = RuntimeError("boom")
        service = make_service(
            [
                DeliveryBatch("builtin", items=[_item("user_a")]),
                DeliveryBatch("partner", items=[_item("user_b"), _item("user_c")]),
            ],
            {
                "builtin": _adapter(succeeded=["user_a"], message="sent"),
                "partner": NotImplementedError("Adapter 'partner' not registered")
                if crash_at == "resolve"
                else partner,
            },
        )

        result = service.send(_command({"receiver__username": ["user_a", "user_b", "user_c"]}), SendContext({}))

        assert result.adapter_failures == [
            AdapterFailure(
                "partner",
                "SEND_FAILED",
                "[partner] An unexpected error occurred while sending mail message",
                ["user_b", "user_c"],
            )
        ]

    def test_adapter_error_fails_the_whole_batch_with_its_code(self, make_service):
        adapter = MagicMock()
        adapter.send.side_effect = BuiltinConfigError("smtp host missing")
        service = make_service([DeliveryBatch("builtin", items=[_item("a"), _item("b")])], {"builtin": adapter})

        with pytest.raises(APIError) as exc_info:
            service.send(_command({"receiver": ["a", "b"]}), SendContext({}))

        assert exc_info.value.details == [
            {"adapter_id": "builtin", "code": "CONFIG_ERROR", "message": "smtp host missing", "failed": ["a", "b"]}
        ]

    def test_local_rejections_are_merged_into_adapter_outcome(self, make_service):
        adapter = _adapter(succeeded=["u1"], message="sent")
        batch = DeliveryBatch(
            "builtin",
            items=[_item("u1")],
            rejected={"u2": RecipientFailureReason.INVALID_RECEIVER},
            message="Some users are missing email",
        )
        service = make_service([batch], {"builtin": adapter})

        result = service.send(_command({"receiver__username": ["u1", "u2"]}), SendContext({}))

        assert result.outcomes == [
            AdapterOutcome("builtin", ["u1"], {"u2": "INVALID_RECEIVER"}, "Some users are missing email")
        ]

    def test_batch_without_items_does_not_call_adapter(self, make_service, mocker):
        batch = DeliveryBatch(
            "tof",
            rejected={"13800138000": RecipientFailureReason.CHANNEL_ERROR},
            message="[tof] does not accept phone on sms",
        )
        service = make_service([batch])
        get_adapter_cls = mocker.patch(f"{SENDER_MODULE}.get_adapter_cls")

        with pytest.raises(APIError) as exc_info:
            service.send(_command({"receiver": ["13800138000"]}), SendContext({}))

        get_adapter_cls.assert_not_called()
        assert exc_info.value.code == "SEND_FAILED"
        assert exc_info.value.details == [
            {
                "adapter_id": "tof",
                "code": "CHANNEL_ERROR",
                "message": "[tof] does not accept phone on sms",
                "failed": ["13800138000"],
            }
        ]

    def test_not_found_usernames_make_partial_success_without_details(self, make_service):
        service = make_service(
            [DeliveryBatch("builtin", items=[_item("user_a")])],
            {"builtin": _adapter(succeeded=["user_a"])},
            not_found=["ghost"],
        )

        result = service.send(_command({"receiver__username": ["user_a", "ghost"]}), SendContext({}))

        assert result.failed == ["ghost"]
        assert result.has_only_invalid_receivers
        assert result.adapter_failures == []

    def test_all_not_found_raises_invalid_receiver(self, make_service):
        service = make_service(not_found=["ghost"])

        with pytest.raises(APIError) as exc_info:
            service.send(_command({"receiver__username": ["ghost"]}), SendContext({}))

        assert (exc_info.value.code, exc_info.value.message, exc_info.value.details) == (
            "INVALID_RECEIVER",
            "Invalid receiver",
            [],
        )

    def test_mixed_failure_reasons_are_grouped_per_code(self, make_service):
        service = make_service(
            [DeliveryBatch("tof", items=[_item("u1"), _item("u2")])],
            {
                "tof": _adapter(
                    failed={"u1": RecipientFailureReason.CHANNEL_ERROR, "u2": RecipientFailureReason.INVALID_RECEIVER},
                    message="partial",
                )
            },
        )

        with pytest.raises(APIError) as exc_info:
            service.send(_command({"receiver__username": ["u1", "u2"]}), SendContext({}))

        assert exc_info.value.details == [
            {"adapter_id": "tof", "code": "CHANNEL_ERROR", "message": "partial", "failed": ["u1"]},
            {"adapter_id": "tof", "code": "INVALID_RECEIVER", "message": "partial", "failed": ["u2"]},
        ]
