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

"""配额的端到端链路：view → MessageSender → QuotaGuard。

与 tests/biz/sending/test_sender_quota.py 的区别在于这里不注入 QuotaGuard，
用于验证 app_code 从网关一路透传到规则匹配、以及 429 的对外响应契约。
"""

import fakeredis
import pytest

from bkcmsi.api.v1.views.send_mail import SendMailApi
from bkcmsi.apps.channel.constants import QuotaWindowEnum
from bkcmsi.apps.channel.models import Quota
from bkcmsi.biz.quota.guard import build_counter_key
from bkcmsi.biz.quota.store import RedisCounterStore
from bkcmsi.common.exception_handler import custom_exception_handler
from bkcmsi.utils.std_error import APIError
from tests.render import render_json

pytestmark = pytest.mark.django_db


@pytest.fixture
def quota_counter(mocker):
    """把默认 QuotaGuard 的计数器指向 fakeredis，避免测试触达真实 Redis。"""
    client = fakeredis.FakeRedis()
    mocker.patch("bkcmsi.biz.quota.store.get_redis_client", return_value=client)
    return RedisCounterStore(client=client)


def _create_quota(**kwargs):
    defaults = {
        "tenant_id": "tenant_a",
        "channel_type": "mail",
        "window": QuotaWindowEnum.DAY,
        "limit_value": 1,
        "enabled": True,
    }
    defaults.update(kwargs)
    quota = Quota(**defaults)
    quota.full_clean()
    quota.save()
    return quota


def _post(receivers, app_code="", cc=None):
    """线上请求必经网关鉴权，request.app 一定存在，因此这里始终构造网关应用对象。"""
    payload = {"receiver": receivers, "title": "hello", "content": "world"}
    if cc is not None:
        payload["cc"] = cc
    request = type(
        "FakePostRequest",
        (),
        {
            "tenant_id": "tenant_a",
            "data": payload,
            "headers": {},
            "app": type("FakeGatewayApp", (), {"bk_app_code": app_code})(),
        },
    )()
    try:
        return SendMailApi()._post(request)
    except APIError as exc:
        return custom_exception_handler(exc, {})


class TestSendQuotaEndToEnd:
    def test_without_rule_behaviour_is_unchanged(self, tenant_mail_channel, mock_adapter_send, quota_counter):
        response = _post(["a@example.com", "b@example.com"])

        assert response.status_code == 200
        mock_adapter_send.assert_called_once()

    def test_tenant_rule_rejects_whole_request_before_adapter(
        self, tenant_mail_channel, mock_adapter_send, quota_counter
    ):
        _create_quota(limit_value=1)

        response = _post(["a@example.com", "b@example.com"])

        assert response.status_code == 429
        assert render_json(response)["error"]["code"] == "RESOURCE_EXHAUSTED"
        assert render_json(response)["error"]["details"][0]["code"] == "QUOTA_EXCEEDED"
        mock_adapter_send.assert_not_called()

    def test_app_scoped_rule_only_binds_to_its_own_app_code(
        self, tenant_mail_channel, mock_adapter_send, quota_counter
    ):
        _create_quota(app_code="bk-monitor", limit_value=1)

        blocked = _post(["a@example.com", "b@example.com"], app_code="bk-monitor")

        assert blocked.status_code == 429
        assert render_json(blocked)["error"]["code"] == "RESOURCE_EXHAUSTED"
        assert render_json(blocked)["error"]["details"][0]["code"] == "QUOTA_EXCEEDED"
        mock_adapter_send.assert_not_called()

        allowed = _post(["a@example.com", "b@example.com"], app_code="bk-job")

        assert allowed.status_code == 200
        mock_adapter_send.assert_called_once()

    def test_successful_send_commits_succeeded_count(self, tenant_mail_channel, mock_adapter_send, quota_counter):
        rule = _create_quota(limit_value=10)

        response = _post(["a@example.com", "b@example.com"])

        assert response.status_code == 200
        # mock_adapter_send 固定返回 1 个成功接收人，配额按实际成功数而非请求数计
        assert quota_counter.get(build_counter_key(rule)) == 1

    def test_counter_accumulates_until_the_limit_is_hit(self, tenant_mail_channel, mock_adapter_send, quota_counter):
        rule = _create_quota(limit_value=2)

        assert _post(["a@example.com"]).status_code == 200
        assert _post(["b@example.com"]).status_code == 200
        assert quota_counter.get(build_counter_key(rule)) == 2

        blocked = _post(["c@example.com"])

        assert blocked.status_code == 429
        assert render_json(blocked)["error"]["code"] == "RESOURCE_EXHAUSTED"
        assert render_json(blocked)["error"]["details"][0]["code"] == "QUOTA_EXCEEDED"
        assert mock_adapter_send.call_count == 2

    def test_mail_cc_exceeding_quota_returns_429(self, tenant_mail_channel, mock_adapter_send, quota_counter):
        _create_quota(limit_value=2)

        blocked = _post(["a@example.com"], cc=["c1@example.com", "c2@example.com"])

        assert blocked.status_code == 429
        assert render_json(blocked)["error"]["details"][0]["code"] == "QUOTA_EXCEEDED"
        mock_adapter_send.assert_not_called()
