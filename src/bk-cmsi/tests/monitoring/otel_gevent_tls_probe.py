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
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

# pylint: disable=wrong-import-position
from gevent import monkey

monkey.patch_all()
GEVENT_SSL_PATCHED_BEFORE_PROBE_IMPORTS = monkey.is_module_patched("ssl")

# pylint: disable=wrong-import-order,wrong-import-position
import ssl
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import requests
import trustme
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import (
    InMemorySpanExporter,
)
from opentelemetry.trace import SpanKind

from bkcmsi.monitoring.tracing.instrumentor import CMSIInstrumentor


class TraceparentHandler(BaseHTTPRequestHandler):
    traceparent = ""

    def do_GET(self):  # noqa: N802  # pylint: disable=invalid-name
        type(self).traceparent = self.headers.get("traceparent", "")
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"ok")

    def log_message(self, format, *args):
        return


def span_record(span):
    return {
        "name": span.name,
        "kind": span.kind.name,
        "trace_id": format(span.context.trace_id, "032x"),
        "span_id": format(span.context.span_id, "016x"),
    }


def main():
    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    instrumentor = CMSIInstrumentor()

    ca = trustme.CA()
    certificate = ca.issue_cert("localhost")
    tls_context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    certificate.configure_cert(tls_context)

    server = ThreadingHTTPServer(("localhost", 0), TraceparentHandler)
    server.socket = tls_context.wrap_socket(server.socket, server_side=True)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    try:
        instrumentor.instrument(tracer_provider=provider)
        with ca.cert_pem.tempfile() as ca_path:
            response = requests.get(
                f"https://localhost:{server.server_port}/probe",
                verify=ca_path,
                timeout=2,
            )
        assert response.status_code == 200
    finally:
        server.shutdown()
        thread.join(timeout=2)
        provider.force_flush()
        instrumentor.uninstrument()
        provider.shutdown()

    client_spans = [span_record(span) for span in exporter.get_finished_spans() if span.kind is SpanKind.CLIENT]
    print(
        json.dumps(
            {
                "gevent_ssl_patched_before_probe_imports": (GEVENT_SSL_PATCHED_BEFORE_PROBE_IMPORTS),
                "https_status": response.status_code,
                "requests_client_spans": client_spans,
                "traceparent": TraceparentHandler.traceparent,
            }
        )
    )


if __name__ == "__main__":
    main()
