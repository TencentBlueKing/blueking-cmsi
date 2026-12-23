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

from types import SimpleNamespace

import pytest

from bkcmsi.biz.sending.sender import MessageSender

SENDER_MODULE = "bkcmsi.biz.sending.sender"


@pytest.fixture
def sender_deps(mocker):
    """把 MessageSender 的外部依赖替换为 mock，保留 MessageSender 自身编排与批次投递逻辑"""

    def patch(name):
        return mocker.patch(f"{SENDER_MODULE}.{name}")

    return SimpleNamespace(
        resolve_channel=patch("resolve_channel"),
        get_bound_sender=mocker.patch.object(MessageSender, "_get_bound_sender", return_value=None),
        resolve_recipients=patch("resolve_recipients"),
        forward_to_custom_channel=patch("forward_to_custom_channel"),
        quota_guard=patch("QuotaGuard").return_value,
    )
