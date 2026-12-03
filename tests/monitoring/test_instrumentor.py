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

from pathlib import Path

import bkcmsi.monitoring.tracing.instrumentor as instrumentor_module
from bkcmsi.monitoring.tracing.instrumentor import CMSIInstrumentor


def test_cmsi_instrumentor_enables_only_approved_integrations(mocker):
    logging = mocker.patch("bkcmsi.monitoring.tracing.instrumentor.LoggingInstrumentor")
    requests = mocker.patch("bkcmsi.monitoring.tracing.instrumentor.RequestsInstrumentor")
    django = mocker.patch("bkcmsi.monitoring.tracing.instrumentor.DjangoInstrumentor")
    pymysql = mocker.patch("bkcmsi.monitoring.tracing.instrumentor.PyMySQLInstrumentor")
    instrumentor = CMSIInstrumentor()
    instrumentor._is_instrumented_by_opentelemetry = False

    instrumentor._instrument(tracer_provider="provider")

    logging.return_value.instrument.assert_called_once_with(
        set_logging_format=False,
        tracer_provider="provider",
    )
    requests.return_value.instrument.assert_called_once_with(tracer_provider="provider")
    django.return_value.instrument.assert_called_once_with(tracer_provider="provider")
    pymysql.return_value.instrument.assert_called_once_with(tracer_provider="provider")


def test_cmsi_instrumentor_disables_only_approved_integrations(mocker):
    logging = mocker.patch("bkcmsi.monitoring.tracing.instrumentor.LoggingInstrumentor")
    requests = mocker.patch("bkcmsi.monitoring.tracing.instrumentor.RequestsInstrumentor")
    django = mocker.patch("bkcmsi.monitoring.tracing.instrumentor.DjangoInstrumentor")
    pymysql = mocker.patch("bkcmsi.monitoring.tracing.instrumentor.PyMySQLInstrumentor")
    instrumentor = CMSIInstrumentor()

    instrumentor._uninstrument()

    pymysql.return_value.uninstrument.assert_called_once_with()
    django.return_value.uninstrument.assert_called_once_with()
    requests.return_value.uninstrument.assert_called_once_with()
    logging.return_value.uninstrument.assert_called_once_with()


def test_instrumentor_has_no_unapproved_integrations():
    source = Path(instrumentor_module.__file__).read_text()

    assert "Celery" not in source
    assert "Redis" not in source
    assert "Sentry" not in source
