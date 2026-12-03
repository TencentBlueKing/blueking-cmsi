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

import functools
import logging
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field

from bkcmsi.biz.sending.models import AdapterOutcome, DeliveryResult, ForwardResult, SendCommand, SendContext
from bkcmsi.monitoring.metrics import (
    send_failures_total,
    send_latency_seconds,
    send_recipients_total,
    send_requests_total,
)
from bkcmsi.utils.std_error import APIError

logger = logging.getLogger(__name__)

SEND_EVENT = "cmsi.send"
RESULT_SUCCESS = "success"
RESULT_PARTIAL = "partial"
RESULT_FAIL = "fail"
MAX_LOGGED_RECIPIENTS = 100
UNROUTED_ADAPTER_LABEL = "unrouted"

SendOutput = DeliveryResult | ForwardResult


@dataclass(frozen=True)
class _SendSignal:
    """一次发送用于观测的统一视图：成功、部分成功来自返回结果，失败来自抛出的 APIError"""

    result: str
    error_code: str = ""
    channel_id: int | None = None
    succeeded: list[str] = field(default_factory=list)
    failed: list[str] = field(default_factory=list)
    outcomes: list[AdapterOutcome] = field(default_factory=list)

    @classmethod
    def from_result(cls, result: SendOutput) -> "_SendSignal":
        if isinstance(result, ForwardResult):
            return cls(
                result=RESULT_SUCCESS,
                channel_id=result.channel_id,
                failed=list(result.invalid_receivers),
                outcomes=_unrouted_outcomes(result.invalid_receivers),
            )
        return cls(
            result=RESULT_PARTIAL if result.failed else RESULT_SUCCESS,
            channel_id=result.channel_id,
            succeeded=result.succeeded,
            failed=result.failed,
            outcomes=[*result.outcomes, *_unrouted_outcomes(result.invalid_receivers)],
        )

    @classmethod
    def from_error(cls, error: APIError) -> "_SendSignal":
        failed = list((error.data or {}).get("failed", []))
        outcomes = _outcomes_from_details(error.details, failed)
        return cls(result=RESULT_FAIL, error_code=error.code, failed=failed, outcomes=outcomes)


def _unrouted_outcomes(invalid_receivers: Sequence[str]) -> list[AdapterOutcome]:
    if not invalid_receivers:
        return []
    return [AdapterOutcome(UNROUTED_ADAPTER_LABEL, failed=dict.fromkeys(invalid_receivers, "INVALID_RECEIVER"))]


def _outcomes_from_details(details: Sequence[dict], failed: Sequence[str]) -> list[AdapterOutcome]:
    """从错误明细还原各 adapter 的失败收件人，补齐路由阶段即失败的未归属收件人"""
    by_adapter: dict[str, dict[str, str]] = {}
    for item in details:
        if adapter_id := item.get("adapter_id"):
            bucket = by_adapter.setdefault(adapter_id, {})
            for recipient in item.get("failed", ()):
                bucket[recipient] = item.get("code", "")

    routed = {recipient for bucket in by_adapter.values() for recipient in bucket}
    unrouted = [recipient for recipient in failed if recipient not in routed]
    outcomes = [AdapterOutcome(adapter_id, failed=bucket) for adapter_id, bucket in by_adapter.items()]
    return [*outcomes, *_unrouted_outcomes(unrouted)]


def _truncate(values: Sequence[str]) -> list[str]:
    return list(values[:MAX_LOGGED_RECIPIENTS])


def _serialize_outcome(outcome: AdapterOutcome) -> dict:
    return {
        "adapter_id": outcome.adapter_id,
        "succeeded": _truncate(outcome.succeeded),
        "failed": _truncate(list(outcome.failed)),
        "succeeded_count": len(outcome.succeeded),
        "failed_count": len(outcome.failed),
    }


def record_send_signals(
    command: SendCommand,
    context: SendContext,
    signal: _SendSignal,
    elapsed_seconds: float,
) -> None:
    event = {
        "event": SEND_EVENT,
        "tenant_id": command.tenant_id,
        "app_code": context.app_code,
        "channel": command.channel_type,
        "channel_id": signal.channel_id,
        "adapter_ids": [item.adapter_id for item in signal.outcomes],
        "result": signal.result,
        "error_code": signal.error_code,
        "succeeded_count": len(signal.succeeded),
        "failed_count": len(signal.failed),
        "succeeded": _truncate(signal.succeeded),
        "failed": _truncate(signal.failed),
        "adapter_outcomes": [_serialize_outcome(item) for item in signal.outcomes],
        "latency_ms": round(elapsed_seconds * 1000),
    }
    try:
        logger.info(SEND_EVENT, extra=event)
    except Exception:  # pylint: disable=broad-except
        logger.warning("failed to log send observability event", exc_info=True)

    try:
        channel = command.channel_type
        send_requests_total.labels(channel=channel, result=signal.result).inc()
        send_latency_seconds.labels(channel=channel).observe(elapsed_seconds)
        for outcome in signal.outcomes:
            if outcome.succeeded:
                send_recipients_total.labels(channel=channel, adapter=outcome.adapter_id, result=RESULT_SUCCESS).inc(
                    len(outcome.succeeded)
                )
            if outcome.failed:
                send_recipients_total.labels(channel=channel, adapter=outcome.adapter_id, result=RESULT_FAIL).inc(
                    len(outcome.failed)
                )
        if signal.error_code:
            send_failures_total.labels(channel=channel, error_code=signal.error_code).inc()
    except Exception:  # pylint: disable=broad-except
        logger.warning("failed to record send observability metrics", exc_info=True)


def observe_send(send: Callable[..., SendOutput]) -> Callable[..., SendOutput]:
    """为发送方法记录观测信号：APIError 记录后原样抛出，非 APIError 不记录；观测失败不影响发送结果"""

    @functools.wraps(send)
    def wrapper(self, command: SendCommand, context: SendContext) -> SendOutput:
        started_at = time.monotonic()
        try:
            result = send(self, command, context)
        except APIError as error:
            _record_safely(command, context, error, started_at)
            raise
        _record_safely(command, context, result, started_at)
        return result

    return wrapper


def _record_safely(
    command: SendCommand, context: SendContext, outcome: SendOutput | APIError, started_at: float
) -> None:
    elapsed_seconds = time.monotonic() - started_at
    try:
        signal = _SendSignal.from_error(outcome) if isinstance(outcome, APIError) else _SendSignal.from_result(outcome)
        record_send_signals(command, context, signal, elapsed_seconds)
    except Exception:  # pylint: disable=broad-except
        logger.warning("failed to record send observability signals", exc_info=True)
