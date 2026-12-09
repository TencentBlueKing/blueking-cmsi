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

import tomllib
from pathlib import Path

import pytest
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider as SDKTracerProvider
from opentelemetry.sdk.trace.sampling import _KNOWN_SAMPLERS
from packaging.requirements import Requirement
from packaging.specifiers import SpecifierSet

import bkcmsi.monitoring.tracing as tracing_package
from bkcmsi.monitoring.tracing import otel
from bkcmsi.monitoring.tracing.apps import TracingConfig
from bkcmsi.monitoring.tracing.instrumentor import CMSIInstrumentor
from bkcmsi.monitoring.tracing.otel import _resolve_sampler, build_resource, setup_by_settings, setup_trace_config


@pytest.fixture(autouse=True)
def reset_tracing_setup():
    CMSIInstrumentor()._is_instrumented_by_opentelemetry = False
    yield
    CMSIInstrumentor()._is_instrumented_by_opentelemetry = False


def test_setup_disabled_is_noop(settings, mocker):
    settings.ENABLE_OTEL_TRACE = False
    setup = mocker.patch("bkcmsi.monitoring.tracing.otel.setup_trace_config")

    setup_by_settings()

    setup.assert_not_called()


def test_resource_contains_only_service_name(settings):
    settings.OTEL_SERVICE_NAME = "bk-cmsi"
    settings.OTEL_DATA_TOKEN = "token"
    assert not hasattr(settings, "OTEL_ENVIRONMENT")
    assert not hasattr(settings, "OTEL_SERVICE_VERSION")

    attributes = build_resource().attributes

    assert attributes["service.name"] == "bk-cmsi"
    assert "bk.data.token" not in attributes
    assert "service.version" not in attributes
    assert "deployment.environment" not in attributes
    assert "k8s.pod.name" not in attributes
    assert "k8s.namespace.name" not in attributes
    assert "net.host.ip" not in attributes


def test_resolve_sampler_uses_known_sampler(settings):
    settings.OTEL_SAMPLER = "always_off"

    assert _resolve_sampler() is _KNOWN_SAMPLERS["always_off"]


def test_lazy_batch_span_processor_defers_worker_creation(mocker):
    batch_processor = mocker.patch("bkcmsi.monitoring.tracing.otel.BatchSpanProcessor")
    exporter = mocker.Mock()
    unsampled_span = mocker.Mock()
    unsampled_span.context.trace_flags.sampled = False
    sampled_span = mocker.Mock()
    sampled_span.context.trace_flags.sampled = True

    processor = otel.LazyBatchSpanProcessor(exporter)
    processor.on_end(unsampled_span)

    batch_processor.assert_not_called()

    processor.on_end(sampled_span)
    processor.on_end(sampled_span)

    batch_processor.assert_called_once_with(
        span_exporter=exporter,
        max_queue_size=None,
        schedule_delay_millis=None,
        max_export_batch_size=None,
        export_timeout_millis=None,
        meter_provider=None,
    )
    assert batch_processor.return_value.on_end.call_count == 2
    assert processor.force_flush(1234) is batch_processor.return_value.force_flush.return_value
    batch_processor.return_value.force_flush.assert_called_once_with(1234)
    processor.shutdown()
    batch_processor.return_value.shutdown.assert_called_once_with()


def test_lazy_batch_span_processor_shutdown_and_flush_before_init_are_noop(mocker):
    batch_processor = mocker.patch("bkcmsi.monitoring.tracing.otel.BatchSpanProcessor")
    exporter = mocker.Mock()
    sampled_span = mocker.Mock()
    sampled_span.context.trace_flags.sampled = True

    processor = otel.LazyBatchSpanProcessor(exporter)

    assert processor.force_flush() is True
    processor.shutdown()
    processor.on_end(sampled_span)

    batch_processor.assert_not_called()


def test_setup_trace_config_uses_grpc_exporter(settings, mocker):
    settings.OTEL_GRPC_URL = "collector.example.com:4317"
    settings.OTEL_DATA_TOKEN = "token"
    resource = mocker.sentinel.resource
    sampler = mocker.sentinel.sampler
    proxy_provider = trace.ProxyTracerProvider()
    provider = mocker.Mock()
    exporter = mocker.sentinel.exporter
    processor = mocker.sentinel.processor
    mocker.patch("bkcmsi.monitoring.tracing.otel.trace.get_tracer_provider", return_value=proxy_provider)
    socket_patched = mocker.patch("gevent.monkey.is_module_patched", return_value=False)
    init_gevent = mocker.patch("grpc.experimental.gevent.init_gevent")
    mocker.patch("bkcmsi.monitoring.tracing.otel.build_resource", return_value=resource)
    mocker.patch("bkcmsi.monitoring.tracing.otel._resolve_sampler", return_value=sampler)
    provider_factory = mocker.patch("bkcmsi.monitoring.tracing.otel.TracerProvider", return_value=provider)
    exporter_factory = mocker.patch("bkcmsi.monitoring.tracing.otel.OTLPSpanExporter", return_value=exporter)
    processor_factory = mocker.patch("bkcmsi.monitoring.tracing.otel.LazyBatchSpanProcessor", return_value=processor)
    set_provider = mocker.patch("bkcmsi.monitoring.tracing.otel.trace.set_tracer_provider")

    result = setup_trace_config()

    provider_factory.assert_called_once_with(resource=resource, sampler=sampler)
    socket_patched.assert_called_once_with("socket")
    init_gevent.assert_not_called()
    exporter_factory.assert_called_once_with(
        endpoint=settings.OTEL_GRPC_URL,
        headers={"x-bk-token": settings.OTEL_DATA_TOKEN},
        insecure=True,
    )
    processor_factory.assert_called_once_with(exporter)
    provider.add_span_processor.assert_called_once_with(processor)
    set_provider.assert_called_once_with(provider)
    assert result is provider


def test_setup_trace_config_initializes_grpc_gevent_before_exporter(settings, mocker):
    settings.OTEL_GRPC_URL = "collector.example.com:4317"
    events = []
    proxy_provider = trace.ProxyTracerProvider()
    provider = mocker.Mock()
    exporter = mocker.sentinel.exporter
    mocker.patch("bkcmsi.monitoring.tracing.otel.trace.get_tracer_provider", return_value=proxy_provider)
    mocker.patch("gevent.monkey.is_module_patched", return_value=True)
    init_gevent = mocker.patch(
        "grpc.experimental.gevent.init_gevent",
        side_effect=lambda: events.append("init_gevent"),
    )
    exporter_factory = mocker.patch(
        "bkcmsi.monitoring.tracing.otel.OTLPSpanExporter",
        side_effect=lambda **kwargs: events.append("exporter") or exporter,
    )
    mocker.patch("bkcmsi.monitoring.tracing.otel.TracerProvider", return_value=provider)
    mocker.patch("bkcmsi.monitoring.tracing.otel.LazyBatchSpanProcessor")
    mocker.patch("bkcmsi.monitoring.tracing.otel.trace.set_tracer_provider")

    setup_trace_config()

    init_gevent.assert_called_once_with()
    exporter_factory.assert_called_once()
    assert events == ["init_gevent", "exporter"]


def test_setup_trace_config_reuses_existing_sdk_provider(mocker):
    existing_provider = SDKTracerProvider()
    mocker.patch("bkcmsi.monitoring.tracing.otel.trace.get_tracer_provider", return_value=existing_provider)
    build_resource_mock = mocker.patch("bkcmsi.monitoring.tracing.otel.build_resource")
    resolve_sampler_mock = mocker.patch("bkcmsi.monitoring.tracing.otel._resolve_sampler")
    exporter_factory = mocker.patch("bkcmsi.monitoring.tracing.otel.OTLPSpanExporter")
    set_provider = mocker.patch("bkcmsi.monitoring.tracing.otel.trace.set_tracer_provider")

    result = setup_trace_config()

    assert result is existing_provider
    build_resource_mock.assert_not_called()
    resolve_sampler_mock.assert_not_called()
    exporter_factory.assert_not_called()
    set_provider.assert_not_called()


def test_setup_by_settings_initializes_only_once(settings, mocker):
    settings.ENABLE_OTEL_TRACE = True
    proxy_provider = trace.ProxyTracerProvider()
    provider = mocker.Mock()
    provider_factory = mocker.patch("bkcmsi.monitoring.tracing.otel.TracerProvider", return_value=provider)
    mocker.patch("bkcmsi.monitoring.tracing.otel.build_resource")
    mocker.patch("bkcmsi.monitoring.tracing.otel._resolve_sampler")
    exporter_factory = mocker.patch("bkcmsi.monitoring.tracing.otel.OTLPSpanExporter")
    mocker.patch("bkcmsi.monitoring.tracing.otel.LazyBatchSpanProcessor")
    mocker.patch("bkcmsi.monitoring.tracing.otel.trace.set_tracer_provider")
    mocker.patch("bkcmsi.monitoring.tracing.otel.trace.get_tracer_provider", side_effect=[proxy_provider, provider])
    mocker.patch("gevent.monkey.is_module_patched", return_value=False)
    instrument = mocker.patch.object(CMSIInstrumentor, "_instrument")

    setup_by_settings()
    setup_by_settings()

    provider_factory.assert_called_once()
    exporter_factory.assert_called_once()
    instrument.assert_called_once_with(tracer_provider=provider)


def test_tracing_config_ready_sets_up_tracing(mocker):
    setup = mocker.patch("bkcmsi.monitoring.tracing.apps.setup_by_settings")
    config = TracingConfig("bkcmsi.monitoring.tracing", tracing_package)

    config.ready()

    setup.assert_called_once_with()


def test_otel_dependencies_pin_private_api_compatibility_window():
    project = tomllib.loads(Path("pyproject.toml").read_text())
    requirements = {
        requirement.name: requirement
        for requirement in (Requirement(value) for value in project["project"]["dependencies"])
    }

    assert requirements["opentelemetry-sdk"].specifier == SpecifierSet(">=1.46.1,<1.47")
    assert requirements["opentelemetry-exporter-otlp"].specifier == SpecifierSet(">=1.46.1,<1.47")
    for package in (
        "opentelemetry-instrumentation-django",
        "opentelemetry-instrumentation-requests",
        "opentelemetry-instrumentation-pymysql",
        "opentelemetry-instrumentation-logging",
    ):
        assert requirements[package].specifier == SpecifierSet(">=0.67b1,<0.68")
