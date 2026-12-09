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

import threading

import gevent.monkey
import grpc.experimental.gevent
from django.conf import settings
from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
from opentelemetry.metrics import MeterProvider
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import ReadableSpan, SpanProcessor, TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor, SpanExporter
from opentelemetry.sdk.trace.sampling import _KNOWN_SAMPLERS, Sampler

from bkcmsi.monitoring.tracing.instrumentor import CMSIInstrumentor


class LazyBatchSpanProcessor(SpanProcessor):
    def __init__(
        self,
        span_exporter: SpanExporter,
        max_queue_size: int | None = None,
        schedule_delay_millis: float | None = None,
        max_export_batch_size: int | None = None,
        export_timeout_millis: float | None = None,
        meter_provider: MeterProvider | None = None,
    ):
        self._span_exporter = span_exporter
        self._max_queue_size = max_queue_size
        self._schedule_delay_millis = schedule_delay_millis
        self._max_export_batch_size = max_export_batch_size
        self._export_timeout_millis = export_timeout_millis
        self._meter_provider = meter_provider
        self._processor: BatchSpanProcessor | None = None
        self._shutdown = False
        self._lock = threading.Lock()

    def _get_processor(self) -> BatchSpanProcessor | None:
        if self._processor is None and not self._shutdown:
            with self._lock:
                if self._processor is None and not self._shutdown:
                    self._processor = BatchSpanProcessor(
                        span_exporter=self._span_exporter,
                        max_queue_size=self._max_queue_size,
                        schedule_delay_millis=self._schedule_delay_millis,
                        max_export_batch_size=self._max_export_batch_size,
                        export_timeout_millis=self._export_timeout_millis,
                        meter_provider=self._meter_provider,
                    )
        return self._processor

    def on_end(self, span: ReadableSpan) -> None:
        if not (span.context and span.context.trace_flags.sampled):
            return
        processor = self._get_processor()
        if processor is not None:
            processor.on_end(span)

    def shutdown(self) -> None:
        with self._lock:
            self._shutdown = True
            processor = self._processor
        if processor is not None:
            processor.shutdown()

    def force_flush(self, timeout_millis: int = 30000) -> bool:
        with self._lock:
            processor = self._processor
        if processor is None:
            return True
        return processor.force_flush(timeout_millis)


_setup_lock = threading.Lock()


def build_resource() -> Resource:
    return Resource.create({"service.name": settings.OTEL_SERVICE_NAME})


def _resolve_sampler() -> Sampler:
    return _KNOWN_SAMPLERS[settings.OTEL_SAMPLER]


def setup_trace_config() -> TracerProvider:
    with _setup_lock:
        current_provider = trace.get_tracer_provider()
        if not isinstance(current_provider, trace.ProxyTracerProvider):
            return current_provider  # type: ignore[return-value]

        provider = TracerProvider(resource=build_resource(), sampler=_resolve_sampler())
        if gevent.monkey.is_module_patched("socket"):
            grpc.experimental.gevent.init_gevent()
        exporter = OTLPSpanExporter(
            endpoint=settings.OTEL_GRPC_URL,
            headers={"x-bk-token": settings.OTEL_DATA_TOKEN},
            insecure=True,
        )
        provider.add_span_processor(LazyBatchSpanProcessor(exporter))
        trace.set_tracer_provider(provider)
        return provider


def setup_by_settings() -> None:
    if not settings.ENABLE_OTEL_TRACE:
        return

    provider = setup_trace_config()
    CMSIInstrumentor().instrument(tracer_provider=provider)
