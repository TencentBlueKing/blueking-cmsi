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

from opentelemetry import trace
from opentelemetry.trace import NonRecordingSpan, SpanContext, TraceFlags, TraceState

from bkcmsi.common.log import RequestIDFilter


def test_filter_uses_empty_ids_without_active_span():
    record = logging.LogRecord("test", logging.INFO, __file__, 1, "message", (), None)
    assert RequestIDFilter().filter(record) is True
    assert record.trace_id == ""
    assert record.span_id == ""


def test_filter_formats_active_trace_and_span_ids():
    context = SpanContext(
        trace_id=0x1234,
        span_id=0x5678,
        is_remote=False,
        trace_flags=TraceFlags(TraceFlags.SAMPLED),
        trace_state=TraceState(),
    )
    record = logging.LogRecord("test", logging.INFO, __file__, 1, "message", (), None)

    with trace.use_span(NonRecordingSpan(context)):
        RequestIDFilter().filter(record)

    assert record.trace_id == f"{0x1234:032x}"
    assert record.span_id == f"{0x5678:016x}"


def test_send_event_uses_current_automatic_trace_context(caplog):
    context = SpanContext(
        trace_id=0x1234,
        span_id=0x5678,
        is_remote=False,
        trace_flags=TraceFlags(TraceFlags.SAMPLED),
        trace_state=TraceState(),
    )
    event_logger = logging.getLogger("bkcmsi.biz.sending.observability")
    request_filter = RequestIDFilter()
    event_logger.addHandler(caplog.handler)
    event_logger.addFilter(request_filter)
    try:
        with trace.use_span(NonRecordingSpan(context)):
            event_logger.info("cmsi.send", extra={"event": "cmsi.send"})
    finally:
        event_logger.removeFilter(request_filter)
        event_logger.removeHandler(caplog.handler)

    record = next(item for item in caplog.records if item.msg == "cmsi.send")
    assert record.trace_id == f"{0x1234:032x}"
    assert record.span_id == f"{0x5678:016x}"
