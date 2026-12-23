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
from types import SimpleNamespace

import pytest

from bkcmsi.biz.channel.channel_resolver import ResolvedChannel
from bkcmsi.biz.sending.models import AdapterOutcome, DeliveryResult, SendCommand, SendContext
from bkcmsi.biz.sending.recipients import Resolution
from bkcmsi.biz.sending.sender import MessageSender
from bkcmsi.common.error_codes import error_codes
from bkcmsi.utils.std_error import APIError

RECORD_SEND_SIGNALS = "bkcmsi.biz.sending.observability.record_send_signals"
OBSERVABILITY_LOGGER = "bkcmsi.biz.sending.observability"

CHANNEL = ResolvedChannel(id=1, tenant_id="tenant_a", channel_type="mail", settings={}, custom_channel_url="")
EXPECTED = DeliveryResult(channel_id=1, outcomes=[AdapterOutcome("builtin", ["user_a"])])


@pytest.fixture
def make_service(mocker, sender_deps):
    """返回 send 与各协作对象的 mock"""

    def make(channel_error=None, deliver_error=None):
        deliver_batches = mocker.patch.object(
            MessageSender, "_deliver_batches", return_value=EXPECTED.outcomes, side_effect=deliver_error
        )
        sender_deps.resolve_channel.return_value = CHANNEL
        sender_deps.resolve_channel.side_effect = channel_error
        sender_deps.resolve_recipients.return_value = Resolution(batches=[])
        return SimpleNamespace(send=MessageSender().send, deliver_batches=deliver_batches, **vars(sender_deps))

    return make


class TestMessageSender:
    def test_raises_channel_resolution_failure_before_anything_else(self, make_service):
        failure = error_codes.CHANNEL_NOT_CONFIGURED
        service = make_service(channel_error=failure)

        with pytest.raises(APIError) as exc_info:
            service.send(SendCommand("tenant_a", "mail", {"title": "hello"}), SendContext({}))

        assert exc_info.value is failure
        service.quota_guard.check.assert_not_called()
        service.get_bound_sender.assert_not_called()
        service.deliver_batches.assert_not_called()


class TestMessageSenderObservability:
    def test_send_records_exactly_one_boundary_result(self, make_service, mocker):
        record_send_signals = mocker.patch(RECORD_SEND_SIGNALS)
        command = SendCommand("tenant_a", "mail", {}, usernames=["user_a"])
        context = SendContext({}, app_code="bk-monitor")

        result = make_service().send(command, context)

        assert result == EXPECTED
        record_send_signals.assert_called_once()
        assert record_send_signals.call_args.args[:2] == (command, context)
        assert record_send_signals.call_args.args[2].succeeded == ["user_a"]
        assert record_send_signals.call_args.args[3] >= 0

    def test_channel_failure_records_signals(self, make_service, mocker):
        record_send_signals = mocker.patch(RECORD_SEND_SIGNALS)
        failure = error_codes.CHANNEL_NOT_CONFIGURED
        command = SendCommand("tenant_a", "mail", {"title": "hello"})
        context = SendContext({}, app_code="bk-monitor")

        with pytest.raises(APIError) as exc_info:
            make_service(channel_error=failure).send(command, context)

        assert exc_info.value is failure
        record_send_signals.assert_called_once()
        call_args = record_send_signals.call_args[0]
        assert call_args[0] is command
        assert call_args[1] is context
        assert call_args[2].result == "fail"
        assert call_args[2].error_code == "CHANNEL_NOT_CONFIGURED"

    def test_business_exception_propagates_without_recording_signals(self, make_service, mocker):
        record_send_signals = mocker.patch(RECORD_SEND_SIGNALS)
        service = make_service(deliver_error=RuntimeError("deliver failed"))

        with pytest.raises(RuntimeError, match="deliver failed"):
            service.send(SendCommand("tenant_a", "mail", {}, usernames=["user_a"]), SendContext({}))

        record_send_signals.assert_not_called()

    def test_send_returns_result_when_record_send_signals_raises(self, make_service, mocker, caplog):
        mocker.patch(RECORD_SEND_SIGNALS, side_effect=RuntimeError("metrics unavailable"))

        event_logger = logging.getLogger(OBSERVABILITY_LOGGER)
        event_logger.addHandler(caplog.handler)
        try:
            result = make_service().send(SendCommand("tenant_a", "mail", {}, usernames=["user_a"]), SendContext({}))
        finally:
            event_logger.removeHandler(caplog.handler)

        assert result == EXPECTED
        assert "failed to record send observability signals" in caplog.text
