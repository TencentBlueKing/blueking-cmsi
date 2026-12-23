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

from prometheus_client import Counter, Histogram

send_requests_total = Counter(
    "cmsi_send_requests_total",
    "消息发送请求数",
    ["channel", "result"],
)
send_recipients_total = Counter(
    "cmsi_send_recipients_total",
    "消息发送收件人数",
    ["channel", "adapter", "result"],
)
send_latency_seconds = Histogram(
    "cmsi_send_latency_seconds",
    "消息发送耗时",
    ["channel"],
)
send_failures_total = Counter(
    "cmsi_send_failures_total",
    "消息发送失败数",
    ["channel", "error_code"],
)
