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

"""自定义渠道的端到端链路：view → MessageSender → custom_channel_url。

验证转发请求体对齐 README《custom_channel_url 自定义消息发送渠道接口协议》。
"""

import json

import fakeredis
import pytest

from bkcmsi.api.v1.views.send_mail import SendMailApi
from bkcmsi.common.exception_handler import custom_exception_handler
from bkcmsi.components.bk_user import get_user_detail_infos
from bkcmsi.utils.std_error import APIError
from tests.render import render_json

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def quota_counter(mocker):
    mocker.patch("bkcmsi.biz.quota.store.get_redis_client", return_value=fakeredis.FakeRedis())


@pytest.fixture
def bk_user_api(mocker):
    get_user_detail_infos.cache.clear()
    yield mocker.patch(
        "bkcmsi.components.bk_user.call_bk_user_api",
        return_value=[{"bk_username": "alice", "data_source_id": 1, "email": "alice@example.com"}],
    )
    get_user_detail_infos.cache.clear()


@pytest.fixture
def custom_http_post(mocker):
    return mocker.patch("bkcmsi.biz.sending.custom_channel.http_post", return_value=(True, {"result": "ok"}))


def _post(data):
    request = type(
        "FakePostRequest",
        (),
        {
            "tenant_id": "tenant_custom",
            "data": data,
            "headers": {},
            "app": type("FakeGatewayApp", (), {"bk_app_code": "app_a"})(),
        },
    )()
    try:
        return SendMailApi()._post(request)
    except APIError as exc:
        return custom_exception_handler(exc, {})


class TestSendMailViaCustomChannel:
    def test_receiver_usernames_are_forwarded_as_emails(self, custom_mail_channel, bk_user_api, custom_http_post):
        response = _post({"receiver__username": ["alice", "ghost"], "title": "hello", "content": "world"})

        assert response.status_code == 200
        url, payload = custom_http_post.call_args.args
        assert url == "http://custom-mail.example.com/send"
        assert payload["receiver"] == ["alice@example.com"]
        assert payload["invalid_usernames"] == ["ghost"]
        assert "receiver__username" not in payload
        assert "custom-mail.example.com" not in json.dumps(render_json(response))

    def test_forwarding_failure_does_not_expose_url_or_downstream_error(
        self, custom_mail_channel, bk_user_api, custom_http_post
    ):
        custom_http_post.return_value = (
            False,
            {"error": "HTTPConnectionPool(host='upstream.example.invalid', port=8080): Max retries exceeded"},
        )

        response = _post({"receiver__username": ["alice"], "title": "hello", "content": "world"})

        body = render_json(response)
        dumped = json.dumps(body)
        assert response.status_code == 500
        assert body["error"]["details"][0]["code"] == "CALL_CUSTOM_CHANNEL_FAILED"
        assert body["error"]["data"] == {}
        assert "custom-mail.example.com" not in dumped
        assert "upstream.example.invalid" not in dumped

    def test_all_invalid_receivers_return_400_without_forwarding(
        self, custom_mail_channel, bk_user_api, custom_http_post
    ):
        response = _post({"receiver__username": ["ghost"], "title": "hello", "content": "world"})

        assert response.status_code == 400
        assert render_json(response)["error"]["code"] == "INVALID_REQUEST"
        assert render_json(response)["error"]["details"][0]["code"] == "INVALID_RECEIVER"
        custom_http_post.assert_not_called()
