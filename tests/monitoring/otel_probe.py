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
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

# pylint: disable=wrong-import-position
import pymysql
import requests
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

    def log_message(self, format, *args):
        return


class FakeCursor:
    rowcount = 1

    def execute(self, statement):
        return 1


class FakePyMySQLConnection:
    db = b"probe"
    host = "localhost"
    port = 3306
    user = b"probe"

    def cursor(self):
        return FakeCursor()


def span_record(span):
    return {
        "name": span.name,
        "kind": span.kind.name,
        "trace_id": format(span.context.trace_id, "032x"),
        "span_id": format(span.context.span_id, "016x"),
        "attributes": dict(span.attributes),
    }


def main():
    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    instrumentor = CMSIInstrumentor()
    original_connect = pymysql.connect
    pymysql.connect = lambda **kwargs: FakePyMySQLConnection()

    server = ThreadingHTTPServer(("localhost", 0), TraceparentHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    try:
        instrumentor.instrument(tracer_provider=provider)
        with provider.get_tracer(__name__).start_as_current_span("probe.parent"):
            response = requests.get(
                f"http://localhost:{server.server_port}/probe",
                timeout=2,
            )
            assert response.status_code == 200

        connection = pymysql.connect(
            host="localhost",
            port=3306,
            user="probe",
            database="probe",
        )
        connection.cursor().execute("SELECT 1")
    finally:
        server.shutdown()
        thread.join(timeout=2)
        provider.force_flush()
        instrumentor.uninstrument()
        pymysql.connect = original_connect
        provider.shutdown()

    spans = exporter.get_finished_spans()
    requests_client_spans = [
        span_record(span)
        for span in spans
        if span.kind is SpanKind.CLIENT
        and ("http.request.method" in span.attributes or "http.method" in span.attributes)
    ]
    pymysql_client_spans = [
        span_record(span)
        for span in spans
        if span.kind is SpanKind.CLIENT
        and (span.attributes.get("db.system.name") == "mysql" or span.attributes.get("db.system") == "mysql")
    ]
    print(
        json.dumps(
            {
                "requests_client_spans": requests_client_spans,
                "pymysql_client_spans": pymysql_client_spans,
                "traceparent": TraceparentHandler.traceparent,
            }
        )
    )


if __name__ == "__main__":
    main()
