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

from prometheus_client import REGISTRY

from bkcmsi.monitoring.metrics import (
    send_failures_total,
    send_latency_seconds,
    send_recipients_total,
    send_requests_total,
)


def value(name, labels):
    return REGISTRY.get_sample_value(name, labels) or 0.0


def test_metric_contract():
    labels = {"channel": "mail", "result": "success"}
    before = value("cmsi_send_requests_total", labels)
    send_requests_total.labels(**labels).inc()
    assert value("cmsi_send_requests_total", labels) == before + 1

    send_latency_seconds.labels(channel="mail").observe(0.25)
    assert value("cmsi_send_latency_seconds_count", {"channel": "mail"}) >= 1

    send_recipients_total.labels(channel="mail", adapter="builtin", result="success").inc(2)
    send_failures_total.labels(channel="mail", error_code="OTHER").inc()
