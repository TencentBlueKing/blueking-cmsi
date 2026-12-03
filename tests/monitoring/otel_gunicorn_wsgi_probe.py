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

import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

# pylint: disable=wrong-import-position
from gevent import monkey

GEVENT_SOCKET_PATCHED_BEFORE_PROBE_IMPORTS = monkey.is_module_patched("socket")
GEVENT_SSL_PATCHED_BEFORE_PROBE_IMPORTS = monkey.is_module_patched("ssl")

import requests
from django.apps import apps
from django.conf import settings
from django.core.wsgi import get_wsgi_application
from opentelemetry import trace

from bkcmsi.monitoring.tracing.apps import TracingConfig

django_application = get_wsgi_application()


def application(environ, start_response):
    response = requests.get(
        os.environ["OTEL_GUNICORN_PROBE_HTTPS_URL"],
        verify=os.environ["OTEL_GUNICORN_PROBE_CA_FILE"],
        timeout=2,
    )
    tracing_config = apps.get_app_config("tracing")
    payload = json.dumps(
        {
            "gevent_socket_patched_before_probe_imports": GEVENT_SOCKET_PATCHED_BEFORE_PROBE_IMPORTS,
            "gevent_ssl_patched_before_probe_imports": GEVENT_SSL_PATCHED_BEFORE_PROBE_IMPORTS,
            "appconfig_enabled": (
                settings.ENABLE_OTEL_TRACE and isinstance(tracing_config, TracingConfig) and apps.ready
            ),
            "otel_initialized": not isinstance(trace.get_tracer_provider(), trace.ProxyTracerProvider),
            "https_status": response.status_code,
        }
    ).encode()
    start_response(
        "200 OK",
        [
            ("Content-Type", "application/json"),
            ("Content-Length", str(len(payload))),
        ],
    )
    return [payload]
