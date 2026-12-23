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

import os
import subprocess
from pathlib import Path

import pytest

HOST_ENV_KEYS = (
    "GUNICORN_CMD_ARGS",
    "GUNICORN_BIND",
    "OTEL_SDK_DISABLED",
    "PROMETHEUS_MULTIPROC_DIR",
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


@pytest.fixture
def fake_bin(tmp_path: Path) -> Path:
    executable = tmp_path / "gunicorn"
    executable.write_text(
        ("#!/bin/sh\nprintf 'EXECUTABLE=%s\\n' \"$0\"\nprintf 'ARGV=%s\\n' \"$@\"\n"),
        encoding="utf-8",
    )
    executable.chmod(0o755)
    return tmp_path


def run_start(fake_bin: Path, **env_overrides: str) -> str:
    env = _isolated_env(PATH=os.pathsep.join((str(fake_bin), os.defpath)), **env_overrides)
    env.pop("DJANGO_SETTINGS_MODULE", None)
    result = subprocess.run(
        ["/bin/bash", "bin/start.sh"],
        check=True,
        capture_output=True,
        text=True,
        env=env,
        timeout=10,
    )
    return result.stdout


@pytest.mark.parametrize("enable_otel", ["false", "true"])
def test_start_always_calls_gunicorn_directly(fake_bin, enable_otel):
    output = run_start(fake_bin, ENABLE_OTEL_TRACE=enable_otel)
    argv = [line.removeprefix("ARGV=") for line in output.splitlines() if line.startswith("ARGV=")]
    assert argv == [
        "bkcmsi.wsgi",
        "--config",
        "bkcmsi/config/gunicorn.py",
        "-k",
        "gevent",
        "-w",
        "4",
        "-b",
        "[::]:5000",
        "--max-requests",
        "10240",
        "--timeout",
        "65",
        "--access-logfile",
        "-",
        "--error-logfile",
        "-",
        "--access-logformat",
        '[%(h)s] %({request_id}i)s %(u)s %(t)s "%(r)s" %(s)s %(D)s %(b)s "%(f)s" "%(a)s"',
    ]
    assert "EXECUTABLE=" in output
    assert "opentelemetry-instrument" not in output


def test_start_uses_configured_gunicorn_bind(fake_bin):
    output = run_start(fake_bin, GUNICORN_BIND="fd://42")

    assert "ARGV=fd://42" in output.splitlines()


def test_start_clears_configured_prometheus_multiprocess_directory(fake_bin, tmp_path):
    metrics_dir = tmp_path / "prometheus"
    metrics_dir.mkdir()
    stale = metrics_dir / "counter_123.db"
    stale.write_text("stale", encoding="utf-8")

    output = run_start(fake_bin, PROMETHEUS_MULTIPROC_DIR=str(metrics_dir))

    assert not stale.exists()
    assert "ARGV=bkcmsi/config/gunicorn.py" in output.splitlines()
