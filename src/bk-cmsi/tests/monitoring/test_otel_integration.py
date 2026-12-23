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
import re
import signal
import socket
import ssl
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from collections.abc import Iterator
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
import trustme

TRACEPARENT_PATTERN = re.compile(r"^00-[0-9a-f]{32}-[0-9a-f]{16}-[0-9a-f]{2}$")
PROCESS_GROUP_TERM_TIMEOUT = 2.0
PROCESS_GROUP_KILL_TIMEOUT = 5.0
PROCESS_GROUP_POLL_INTERVAL = 0.05
MASTER_WAIT_TIMEOUT = 5.0
HOST_ENV_KEYS = (
    "GUNICORN_CMD_ARGS",
    "OTEL_SDK_DISABLED",
    "HTTP_PROXY",
    "HTTPS_PROXY",
    "ALL_PROXY",
    "http_proxy",
    "https_proxy",
    "all_proxy",
)


def _isolated_env(**overrides: str) -> dict[str, str]:
    env = os.environ.copy()
    for key in HOST_ENV_KEYS:
        env.pop(key, None)
    env["NO_PROXY"] = "localhost"
    env["no_proxy"] = env["NO_PROXY"]
    env.update(overrides)
    return env


@contextmanager
def _prebound_listener() -> Iterator[socket.socket]:
    listener = socket.socket()
    try:
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        listener.bind(("localhost", 0))
        listener.listen()
        yield listener
    finally:
        listener.close()


@contextmanager
def _https_probe_server() -> Iterator[tuple[ThreadingHTTPServer, threading.Thread, Path]]:
    ca = trustme.CA()
    certificate = ca.issue_cert("localhost")
    tls_context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    certificate.configure_cert(tls_context)
    server = ThreadingHTTPServer(("localhost", 0), HTTPSProbeHandler)
    thread = None
    started = False
    try:
        server.socket = tls_context.wrap_socket(server.socket, server_side=True)
        HTTPSProbeHandler.traceparent = ""
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        started = True
        with ca.cert_pem.tempfile() as ca_path:
            yield server, thread, Path(ca_path)
    finally:
        try:
            if started:
                server.shutdown()
        finally:
            server.server_close()
            if started:
                thread.join(timeout=5)
        if started and thread.is_alive():
            raise RuntimeError("HTTPS probe server thread did not stop")


def test_isolated_subprocess_env_removes_host_overrides(monkeypatch):
    for key in HOST_ENV_KEYS:
        monkeypatch.setenv(key, "host-value")

    env = _isolated_env()

    assert all(key not in env for key in HOST_ENV_KEYS)
    assert "localhost" in env["NO_PROXY"]
    assert env["no_proxy"] == env["NO_PROXY"]
    assert env["PATH"] == os.environ["PATH"]


def test_prebound_listener_is_listening_and_always_closes():
    listener = None

    def exercise_listener():
        nonlocal listener
        with _prebound_listener() as listener:
            assert listener.getsockopt(socket.SOL_SOCKET, socket.SO_ACCEPTCONN) == 1
            raise RuntimeError("probe")

    with pytest.raises(RuntimeError, match="probe"):
        exercise_listener()

    assert listener is not None
    assert listener.fileno() == -1


def test_https_probe_server_always_stops_and_closes():
    server = None
    thread = None

    def exercise_server():
        nonlocal server, thread
        with _https_probe_server() as (server, thread, _):
            raise RuntimeError("probe")

    with pytest.raises(RuntimeError, match="probe"):
        exercise_server()

    assert server is not None
    assert server.fileno() == -1
    assert thread is not None
    assert not thread.is_alive()


def test_https_probe_server_start_failure_only_closes_server(mocker):
    module = sys.modules[__name__]
    server = mocker.Mock()
    server.socket = mocker.Mock()
    mocker.patch.object(module, "ThreadingHTTPServer", return_value=server)
    tls_context = mocker.patch.object(ssl, "SSLContext").return_value
    tls_context.wrap_socket.return_value = mocker.Mock()
    ca = mocker.patch.object(trustme, "CA").return_value
    ca.issue_cert.return_value = mocker.Mock()
    thread = mocker.patch.object(threading, "Thread").return_value
    thread.start.side_effect = RuntimeError("start failed")

    with pytest.raises(RuntimeError, match="start failed"), _https_probe_server():
        pass

    server.shutdown.assert_not_called()
    server.server_close.assert_called_once_with()
    thread.join.assert_not_called()


def test_stop_process_group_signals_group_after_master_exit(mocker):
    process = mocker.Mock(pid=1234)
    process.poll.return_value = 0

    def killpg_side_effect(pgid, sig):
        if sig == 0:
            raise ProcessLookupError

    killpg = mocker.patch.object(os, "killpg", side_effect=killpg_side_effect)

    _stop_process_group(process)

    assert killpg.call_args_list == [
        mocker.call(1234, signal.SIGTERM),
        mocker.call(1234, 0),
    ]
    process.wait.assert_called_once_with(timeout=MASTER_WAIT_TIMEOUT)


def test_stop_process_group_tolerates_missing_group(mocker):
    process = mocker.Mock(pid=1234)
    killpg = mocker.patch.object(os, "killpg", side_effect=ProcessLookupError)

    _stop_process_group(process)

    assert killpg.call_count == 2
    process.wait.assert_called_once_with(timeout=MASTER_WAIT_TIMEOUT)


def test_stop_process_group_waits_for_background_child_after_master_exit(tmp_path: Path):
    ready_file = tmp_path / "background-child-ready"
    process = subprocess.Popen(
        [
            "/bin/bash",
            "-c",
            (
                '/bin/bash -c \'trap "" TERM; : > "$READY_FILE"; '
                "while :; do /bin/sleep 1; done' & "
                'while [ ! -f "$READY_FILE" ]; do /bin/sleep 0.01; done'
            ),
        ],
        env=_isolated_env(READY_FILE=str(ready_file)),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
        text=True,
    )
    pgid = process.pid
    try:
        process.wait(timeout=5)
        os.killpg(pgid, 0)

        _stop_process_group(process)

        with pytest.raises(ProcessLookupError):
            os.killpg(pgid, 0)
    finally:
        try:
            os.killpg(pgid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        try:
            process.wait(timeout=2)
        except ChildProcessError, subprocess.TimeoutExpired:
            pass
        if not _wait_for_process_group_exit(pgid, PROCESS_GROUP_KILL_TIMEOUT):
            raise RuntimeError(f"test cleanup could not remove process group {pgid}")


def test_managed_process_cleans_group_before_outer_context_exit(mocker):
    events = []
    process = mocker.patch.object(subprocess, "Popen").return_value
    stop = mocker.patch(
        f"{__name__}._stop_process_group",
        side_effect=lambda child: events.append(("stop", child)),
    )

    @contextmanager
    def exploding_outer_context():
        try:
            yield
        finally:
            events.append(("outer-exit", None))
            raise RuntimeError("outer exit failed")

    with (
        pytest.raises(RuntimeError, match="outer exit failed"),
        exploding_outer_context(),
        _managed_process_group(
            ["gunicorn"],
            env={},
            stdout=subprocess.DEVNULL,
            pass_fds=(7,),
        ),
    ):
        pass

    assert events == [("stop", process), ("outer-exit", None)]
    stop.assert_called_once_with(process)
    subprocess.Popen.assert_called_once_with(
        ["gunicorn"],
        env={},
        stdout=subprocess.DEVNULL,
        stderr=subprocess.STDOUT,
        pass_fds=(7,),
        start_new_session=True,
        text=True,
    )


def test_instrumentation_probe_has_total_timeout(mocker):
    run = mocker.patch.object(
        subprocess,
        "run",
        return_value=subprocess.CompletedProcess([], 0, "{}\n", ""),
    )

    run_instrumentation_probe("probe.py")

    assert run.call_args.kwargs["timeout"] == 15


def run_instrumentation_probe(script):
    env = _isolated_env()
    env.pop("DJANGO_SETTINGS_MODULE", None)
    result = subprocess.run(
        [sys.executable, script],
        check=True,
        capture_output=True,
        text=True,
        env=env,
        timeout=15,
    )
    return result, json.loads(result.stdout.splitlines()[-1])


def assert_client_traceparent(payload):
    assert payload["requests_client_spans"]
    assert all(span["kind"] == "CLIENT" for span in payload["requests_client_spans"])
    assert TRACEPARENT_PATTERN.fullmatch(payload["traceparent"])
    _, trace_id, parent_id, _ = payload["traceparent"].split("-")
    assert trace_id != "0" * 32
    assert parent_id != "0" * 16
    client_span = payload["requests_client_spans"][0]
    assert client_span["trace_id"] == trace_id
    assert client_span["span_id"] == parent_id


def _wait_for_process_group_exit(pgid: int, timeout: float) -> bool:
    deadline = time.monotonic() + timeout
    while True:
        try:
            os.killpg(pgid, 0)
        except ProcessLookupError:
            return True
        if time.monotonic() >= deadline:
            return False
        time.sleep(PROCESS_GROUP_POLL_INTERVAL)


def _wait_for_master(process: subprocess.Popen, timeout: float) -> bool:
    try:
        process.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        return False
    except ChildProcessError:
        pass
    return True


def _stop_process_group(process: subprocess.Popen) -> None:
    pgid = process.pid
    try:
        os.killpg(pgid, signal.SIGTERM)
    except ProcessLookupError:
        pass

    master_reaped = _wait_for_master(process, MASTER_WAIT_TIMEOUT)
    if _wait_for_process_group_exit(pgid, PROCESS_GROUP_TERM_TIMEOUT):
        if not master_reaped and not _wait_for_master(process, MASTER_WAIT_TIMEOUT):
            raise RuntimeError(f"master process {process.pid} could not be reaped")
        return

    try:
        os.killpg(pgid, signal.SIGKILL)
    except ProcessLookupError:
        pass

    if not master_reaped:
        master_reaped = _wait_for_master(process, MASTER_WAIT_TIMEOUT)
    group_gone = _wait_for_process_group_exit(pgid, PROCESS_GROUP_KILL_TIMEOUT)
    if not group_gone:
        raise RuntimeError(f"process group {pgid} did not exit after SIGKILL")
    if not master_reaped and not _wait_for_master(process, MASTER_WAIT_TIMEOUT):
        raise RuntimeError(f"master process {process.pid} could not be reaped")


@contextmanager
def _managed_process_group(
    command: list[str],
    env: dict[str, str],
    stdout,
    pass_fds: tuple[int, ...],
) -> Iterator[subprocess.Popen]:
    process = subprocess.Popen(
        command,
        env=env,
        stdout=stdout,
        stderr=subprocess.STDOUT,
        pass_fds=pass_fds,
        start_new_session=True,
        text=True,
    )
    try:
        yield process
    finally:
        _stop_process_group(process)


def test_requests_and_pymysql_explicit_instrumentation():
    _, payload = run_instrumentation_probe("tests/monitoring/otel_probe.py")

    assert_client_traceparent(payload)
    assert payload["pymysql_client_spans"]
    assert all(span["kind"] == "CLIENT" for span in payload["pymysql_client_spans"])
    assert any(
        span["attributes"].get("db.system.name") == "mysql" or span["attributes"].get("db.system") == "mysql"
        for span in payload["pymysql_client_spans"]
    )


def test_gevent_https_explicit_instrumentation():
    result, payload = run_instrumentation_probe("tests/monitoring/otel_gevent_tls_probe.py")

    assert payload["gevent_ssl_patched_before_probe_imports"] is True
    assert payload["https_status"] == 200
    assert "MonkeyPatchWarning" not in result.stderr
    assert_client_traceparent(payload)


class HTTPSProbeHandler(BaseHTTPRequestHandler):
    traceparent = ""

    def do_GET(self):  # noqa: N802  # pylint: disable=invalid-name
        type(self).traceparent = self.headers.get("traceparent", "")
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"ok")

    def log_message(self, format, *args):
        return


def test_real_gevent_worker_runs_wsgi_instrumented_https_request(tmp_path: Path):
    output = tmp_path / "gunicorn-https-probe.log"
    with _https_probe_server() as (https_server, _, ca_path):
        env = _isolated_env(
            DJANGO_SETTINGS_MODULE="bkcmsi.config.settings",
            ENABLE_OTEL_TRACE="true",
            OTEL_SAMPLER="always_off",
            OTEL_HTTP_URL="http://localhost:4318/v1/traces",
            OTEL_DATA_TOKEN="test-token",
            BK_APP_SECRET="test-secret",
            BK_API_URL_TMPL="http://bkapi.example.com/api/{api_name}/",
            IS_LOCAL="true",
            OTEL_GUNICORN_PROBE_HTTPS_URL=f"https://localhost:{https_server.server_port}/probe",
            OTEL_GUNICORN_PROBE_CA_FILE=str(ca_path),
        )
        with _prebound_listener() as listener:
            gunicorn_port = listener.getsockname()[1]
            listener_fd = listener.fileno()
            with (
                output.open("w", encoding="utf-8") as stream,
                _managed_process_group(
                    [
                        sys.executable,
                        "-m",
                        "gunicorn",
                        "--worker-class",
                        "gevent",
                        "--workers",
                        "1",
                        "--bind",
                        f"fd://{listener_fd}",
                        "--chdir",
                        "tests/monitoring",
                        "otel_gunicorn_wsgi_probe:application",
                    ],
                    env=env,
                    stdout=stream,
                    pass_fds=(listener_fd,),
                ) as process,
            ):
                deadline = time.monotonic() + 20
                response = None
                while time.monotonic() < deadline:
                    if process.poll() is not None:
                        pytest.fail(f"gunicorn exited early ({process.returncode}):\n{output.read_text()}")
                    try:
                        response = urllib.request.urlopen(f"http://localhost:{gunicorn_port}/", timeout=1)
                        break
                    except urllib.error.URLError, TimeoutError, ConnectionError:
                        time.sleep(0.1)

                assert response is not None, output.read_text()
                with response:
                    assert response.status == 200
                    payload = json.loads(response.read())

    assert payload["gevent_socket_patched_before_probe_imports"] is True
    assert payload["gevent_ssl_patched_before_probe_imports"] is True
    assert payload["wsgi_enabled"] is True
    assert payload["otel_initialized"] is True
    assert payload["https_status"] == 200
    assert TRACEPARENT_PATTERN.fullmatch(HTTPSProbeHandler.traceparent)
    assert "MonkeyPatchWarning" not in output.read_text()
    assert process.poll() is not None
    with pytest.raises(ProcessLookupError):
        os.killpg(process.pid, 0)


def test_wsgi_instrumentation_starts_real_gevent_gunicorn(tmp_path: Path):
    output = tmp_path / "start-otel.log"
    env = _isolated_env(
        ENABLE_OTEL_TRACE="true",
        OTEL_SAMPLER="always_off",
        OTEL_HTTP_URL="http://localhost:4318/v1/traces",
        OTEL_DATA_TOKEN="test-token",
        BK_APP_SECRET="test-secret",
        BK_API_URL_TMPL="http://bkapi.example.com/api/{api_name}/",
        IS_LOCAL="true",
    )
    env.pop("DJANGO_SETTINGS_MODULE", None)

    with _prebound_listener() as listener:
        port = listener.getsockname()[1]
        listener_fd = listener.fileno()
        env["GUNICORN_BIND"] = f"fd://{listener_fd}"
        with (
            output.open("w", encoding="utf-8") as stream,
            _managed_process_group(
                ["/bin/bash", "bin/start.sh"],
                env=env,
                stdout=stream,
                pass_fds=(listener_fd,),
            ) as process,
        ):
            deadline = time.monotonic() + 20
            response = None
            while time.monotonic() < deadline:
                if process.poll() is not None:
                    pytest.fail(f"start.sh exited early ({process.returncode}):\n{output.read_text()}")
                try:
                    response = urllib.request.urlopen(f"http://localhost:{port}/ping", timeout=1)
                    break
                except urllib.error.URLError, TimeoutError, ConnectionError:
                    time.sleep(0.1)

            assert response is not None, output.read_text()
            with response:
                assert response.status == 200
                assert response.geturl() == f"http://localhost:{port}/ping"

    log_output = output.read_text()
    assert "MonkeyPatchWarning" not in log_output
    assert process.poll() is not None
    with pytest.raises(ProcessLookupError):
        os.killpg(process.pid, 0)
