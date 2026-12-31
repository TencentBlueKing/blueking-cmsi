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

import pytest

from bkcmsi.biz.sending.models import SendCommand


class TestRecipientCount:
    """配额的计量单位：本次发送的有效接收人条数"""

    @pytest.mark.parametrize(
        ("receivers", "usernames", "expected"),
        [
            ([], [], 0),
            (["a@example.com", "b@example.com"], [], 2),
            ([], ["user_a"], 1),
        ],
    )
    def test_counts_the_effective_recipient_list(self, receivers, usernames, expected):
        command = SendCommand("acme", "sms", {}, receivers=receivers, usernames=usernames)

        assert command.recipient_count == expected

    @pytest.mark.parametrize(
        ("cc", "cc_usernames", "expected"),
        [
            (["c1@example.com", "c2@example.com"], [], 3),
            ([], ["u2", "u3"], 3),
            (["c1@example.com"], ["u2", "u3"], 2),
        ],
    )
    def test_mail_includes_cc_in_recipient_count(self, cc, cc_usernames, expected):
        command = SendCommand("acme", "mail", {}, receivers=["a@example.com"], cc=cc, cc_usernames=cc_usernames)

        assert command.recipient_count == expected
