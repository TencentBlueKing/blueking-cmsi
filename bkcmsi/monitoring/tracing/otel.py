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
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.sdk.trace.sampling import _KNOWN_SAMPLERS, Sampler

from bkcmsi.monitoring.tracing.instrumentor import CMSIInstrumentor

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
        provider.add_span_processor(BatchSpanProcessor(exporter))
        trace.set_tracer_provider(provider)
        return provider


def setup_by_settings() -> None:
    if not settings.ENABLE_OTEL_TRACE:
        return

    provider = setup_trace_config()
    CMSIInstrumentor().instrument(tracer_provider=provider)
