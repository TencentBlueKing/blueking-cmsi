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
import sys
from pathlib import Path

from django.test import RequestFactory
from django.urls import resolve
from prometheus_client.parser import text_string_to_metric_families

# 子进程必须以仓库根目录为工作目录导入 bkcmsi.monitoring.metrics，不依赖 pytest 的启动目录。
REPO_ROOT = Path(__file__).resolve().parents[2]

RECORD_SAMPLES = (
    "import sys\n"
    "from bkcmsi.monitoring.metrics import send_latency_seconds, send_requests_total\n"
    "amount = float(sys.argv[1])\n"
    'send_requests_total.labels(channel="mail", result="success").inc(amount)\n'
    'send_latency_seconds.labels(channel="mail").observe(amount)\n'
)


def sample_value(payload, name, labels):
    for family in text_string_to_metric_families(payload):
        for sample in family.samples:
            if sample.name == name and sample.labels == labels:
                return sample.value
    raise AssertionError(f"sample not found: {name}{labels}")


def sample_names(payload):
    return {sample.name for family in text_string_to_metric_families(payload) for sample in family.samples}


def record_in_subprocess(metrics_dir, amount):
    env = os.environ.copy()
    env["PROMETHEUS_MULTIPROC_DIR"] = str(metrics_dir)
    subprocess.run(
        [sys.executable, "-c", RECORD_SAMPLES, amount],
        check=True,
        env=env,
        cwd=str(REPO_ROOT),
        timeout=10,
    )


def scrape_metrics_view():
    """走真实 URLconf 解析出的 django-prometheus /metrics 视图，命中其多进程分支。"""
    match = resolve("/metrics")
    response = match.func(RequestFactory().get("/metrics"))
    assert response.status_code == 200
    return response.content.decode("utf-8")


def test_metrics_view_aggregates_counter_and_histogram_across_processes(monkeypatch, tmp_path):
    metrics_dir = tmp_path / "prometheus"
    metrics_dir.mkdir()
    monkeypatch.delenv("prometheus_multiproc_dir", raising=False)
    monkeypatch.setenv("PROMETHEUS_MULTIPROC_DIR", str(metrics_dir))

    for amount in ("1", "2"):
        record_in_subprocess(metrics_dir, amount)

    payload = scrape_metrics_view()

    assert (
        sample_value(
            payload,
            "cmsi_send_requests_total",
            {"channel": "mail", "result": "success"},
        )
        == 3
    )
    assert sample_value(payload, "cmsi_send_latency_seconds_count", {"channel": "mail"}) == 2
    assert sample_value(payload, "cmsi_send_latency_seconds_sum", {"channel": "mail"}) == 3
    # 1s 落在 le="1" 桶内，2s 只落在更大的桶，跨进程聚合后累积计数必须区分开。
    assert sample_value(payload, "cmsi_send_latency_seconds_bucket", {"channel": "mail", "le": "1.0"}) == 1
    assert sample_value(payload, "cmsi_send_latency_seconds_bucket", {"channel": "mail", "le": "+Inf"}) == 2


def test_metrics_view_omits_default_process_collectors_in_multiprocess_mode(monkeypatch, tmp_path):
    """多进程模式下 /metrics 使用全新 registry，默认进程/解释器指标不再导出。"""
    metrics_dir = tmp_path / "prometheus"
    metrics_dir.mkdir()
    monkeypatch.delenv("prometheus_multiproc_dir", raising=False)
    monkeypatch.setenv("PROMETHEUS_MULTIPROC_DIR", str(metrics_dir))

    record_in_subprocess(metrics_dir, "1")

    names = sample_names(scrape_metrics_view())

    assert "cmsi_send_requests_total" in names
    assert not [name for name in names if name.startswith(("process_", "python_"))]
