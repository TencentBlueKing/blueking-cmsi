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
import os
import subprocess
import sys

from prometheus_client import REGISTRY

from bkcmsi.biz.sending.models import AdapterOutcome, DeliveryResult, ForwardResult, SendCommand, SendContext
from bkcmsi.biz.sending.observability import MAX_LOGGED_RECIPIENTS, _SendSignal, record_send_signals
from bkcmsi.common.error_codes import error_codes
from bkcmsi.config.settings import build_logging_config

COMMAND = SendCommand("tenant-a", "mail", {})
CONTEXT = SendContext({}, app_code="bk-monitor")


def metric(name, labels):
    return REGISTRY.get_sample_value(name, labels) or 0.0


def _record(signal, caplog, command=COMMAND, context=CONTEXT):
    event_logger = logging.getLogger("bkcmsi.biz.sending.observability")
    event_logger.addHandler(caplog.handler)
    try:
        record_send_signals(command, context, signal, 0.025)
    finally:
        event_logger.removeHandler(caplog.handler)
    return next(item for item in caplog.records if item.msg == "cmsi.send")


class TestSendSignal:
    def test_delivery_without_failures_is_success(self):
        signal = _SendSignal.from_result(DeliveryResult(channel_id=1, outcomes=[AdapterOutcome("builtin", ["u1"])]))

        assert signal.result == "success"
        assert signal.error_code == ""

    def test_delivery_with_failures_is_partial_and_appends_unrouted(self):
        result = DeliveryResult(
            channel_id=1,
            outcomes=[AdapterOutcome("builtin", ["u1"])],
            invalid_receivers=["ghost"],
        )

        signal = _SendSignal.from_result(result)

        assert signal.result == "partial"
        assert signal.failed == ["ghost"]
        assert signal.outcomes == [
            AdapterOutcome("builtin", ["u1"]),
            AdapterOutcome("unrouted", failed={"ghost": "INVALID_RECEIVER"}),
        ]

    def test_forward_is_success_without_fake_adapter_outcome(self):
        signal = _SendSignal.from_result(ForwardResult(channel_id=1, response={}, invalid_receivers=["ghost"]))

        assert signal.result == "success"
        assert signal.channel_id == 1
        assert signal.outcomes == [
            AdapterOutcome("unrouted", failed={"ghost": "INVALID_RECEIVER"}),
        ]

    def test_error_restores_adapter_and_unrouted_outcomes(self):
        error = error_codes.SEND_FAILED.set_data({"failed": ["u1", "u2", "ghost"]})
        error.details = [
            {"adapter_id": "builtin", "code": "REQUEST_ERROR", "message": "smtp down", "failed": ["u1", "u2"]}
        ]

        signal = _SendSignal.from_error(error)

        assert signal.result == "fail"
        assert signal.error_code == "SEND_FAILED"
        assert signal.failed == ["u1", "u2", "ghost"]
        assert signal.outcomes == [
            AdapterOutcome("builtin", failed={"u1": "REQUEST_ERROR", "u2": "REQUEST_ERROR"}),
            AdapterOutcome("unrouted", failed={"ghost": "INVALID_RECEIVER"}),
        ]


def test_send_event_truncates_top_level_and_adapter_recipient_lists(caplog):
    recipients = [f"user-{index}" for index in range(MAX_LOGGED_RECIPIENTS + 1)]
    command = SendCommand("tenant-a", "mail", {"title": "secret title", "content": "secret body"})
    context = SendContext({"Authorization": "secret-token"}, app_code="bk-monitor")
    result = DeliveryResult(
        channel_id=1, outcomes=[AdapterOutcome("builtin", recipients, dict.fromkeys(recipients, "REQUEST_ERROR"))]
    )

    record = _record(_SendSignal.from_result(result), caplog, command, context)

    assert record.succeeded == recipients[:MAX_LOGGED_RECIPIENTS]
    assert record.failed == recipients[:MAX_LOGGED_RECIPIENTS]
    assert record.succeeded_count == len(recipients)
    assert record.failed_count == len(recipients)
    assert record.latency_ms == 25
    assert record.adapter_outcomes == [
        {
            "adapter_id": "builtin",
            "succeeded": recipients[:MAX_LOGGED_RECIPIENTS],
            "failed": recipients[:MAX_LOGGED_RECIPIENTS],
            "succeeded_count": len(recipients),
            "failed_count": len(recipients),
        }
    ]
    assert not hasattr(record, "title")
    assert not hasattr(record, "content")
    assert not hasattr(record, "Authorization")


def test_logging_failure_does_not_stop_metrics(mocker):
    mocker.patch("bkcmsi.biz.sending.observability.logger.info", side_effect=RuntimeError("log unavailable"))
    requests_labels = {"channel": "mail", "result": "success"}
    before = metric("cmsi_send_requests_total", requests_labels)

    record_send_signals(
        COMMAND, CONTEXT, _SendSignal.from_result(DeliveryResult(1, [AdapterOutcome("builtin", ["u1"])])), 0.01
    )

    assert metric("cmsi_send_requests_total", requests_labels) == before + 1


def test_metrics_failure_is_fail_open_and_logs_warning(mocker, caplog):
    mocker.patch(
        "bkcmsi.biz.sending.observability.send_failures_total.labels",
        side_effect=RuntimeError("metrics unavailable"),
    )
    error = error_codes.INVALID_RECEIVER.set_data({"failed": ["ghost"]})

    _record(_SendSignal.from_error(error), caplog)

    assert any(
        record.levelno == logging.WARNING and record.getMessage() == "failed to record send observability metrics"
        for record in caplog.records
    )


def test_partial_result_logs_recipients_and_updates_metrics(caplog):
    result = DeliveryResult(
        channel_id=1, outcomes=[AdapterOutcome("builtin", ["user_a"])], invalid_receivers=["ghost"]
    )
    request_labels = {"channel": "mail", "result": "partial"}
    before = metric("cmsi_send_requests_total", request_labels)

    record = _record(_SendSignal.from_result(result), caplog)

    assert record.result == "partial"
    assert record.error_code == ""
    assert record.succeeded == ["user_a"]
    assert record.failed == ["ghost"]
    assert record.adapter_outcomes == [
        {"adapter_id": "builtin", "succeeded": ["user_a"], "failed": [], "succeeded_count": 1, "failed_count": 0},
        {"adapter_id": "unrouted", "succeeded": [], "failed": ["ghost"], "succeeded_count": 0, "failed_count": 1},
    ]
    assert metric("cmsi_send_requests_total", request_labels) == before + 1
    assert metric("cmsi_send_recipients_total", {"channel": "mail", "adapter": "builtin", "result": "success"}) >= 1
    assert metric("cmsi_send_recipients_total", {"channel": "mail", "adapter": "unrouted", "result": "fail"}) >= 1


def test_failed_send_increments_failure_and_recipient_metrics(caplog):
    error = error_codes.SEND_FAILED.set_data({"failed": ["u1", "ghost"]})
    error.details = [{"adapter_id": "tof", "code": "REQUEST_ERROR", "message": "timeout", "failed": ["u1"]}]
    request_labels = {"channel": "mail", "result": "fail"}
    failure_labels = {"channel": "mail", "error_code": "SEND_FAILED"}
    tof_fail_labels = {"channel": "mail", "adapter": "tof", "result": "fail"}
    unrouted_fail_labels = {"channel": "mail", "adapter": "unrouted", "result": "fail"}
    before_requests = metric("cmsi_send_requests_total", request_labels)
    before_failures = metric("cmsi_send_failures_total", failure_labels)
    before_tof = metric("cmsi_send_recipients_total", tof_fail_labels)
    before_unrouted = metric("cmsi_send_recipients_total", unrouted_fail_labels)

    record = _record(_SendSignal.from_error(error), caplog)

    assert record.result == "fail"
    assert record.error_code == "SEND_FAILED"
    assert record.failed_count == 2
    assert record.adapter_ids == ["tof", "unrouted"]
    assert metric("cmsi_send_requests_total", request_labels) == before_requests + 1
    assert metric("cmsi_send_failures_total", failure_labels) == before_failures + 1
    assert metric("cmsi_send_recipients_total", tof_fail_labels) == before_tof + 1
    assert metric("cmsi_send_recipients_total", unrouted_fail_labels) == before_unrouted + 1


def test_send_event_logger_remains_info_with_global_error_level():
    config = build_logging_config("ERROR", True, None, "json", "json")
    event_logger = config["loggers"]["bkcmsi.biz.sending.observability"]

    assert event_logger["level"] == "INFO"
    assert event_logger["handlers"] == config["root"]["handlers"]
    assert all(
        logging._nameToLevel[config["handlers"][name]["level"]] <= logging.INFO for name in event_logger["handlers"]
    )


def test_send_event_is_emitted_with_production_error_log_level():
    env = {
        **os.environ,
        "LOG_LEVEL": "ERROR",
        "LOGGING_CONSOLE_FORMAT": "json",
        "BK_APP_SECRET": "test-secret",
        "BK_API_URL_TMPL": "http://bkapi.example.com/api/{api_name}/",
    }
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            (
                "import logging, logging.config; "
                "from bkcmsi.config.settings import LOGGING; "
                "logging.config.dictConfig(LOGGING); "
                "logging.getLogger('bkcmsi.biz.sending.observability').info("
                "'cmsi.send', extra={'event': 'cmsi.send'})"
            ),
        ],
        check=True,
        capture_output=True,
        text=True,
        env=env,
    )

    assert '"event": "cmsi.send"' in result.stderr


def test_success_result_increments_request_metric_by_one():
    result = DeliveryResult(channel_id=1, outcomes=[AdapterOutcome("builtin", ["user_a"])])
    request_labels = {"channel": "mail", "result": "success"}
    before = metric("cmsi_send_requests_total", request_labels)

    record_send_signals(COMMAND, CONTEXT, _SendSignal.from_result(result), 0.1)

    assert metric("cmsi_send_requests_total", request_labels) == before + 1
