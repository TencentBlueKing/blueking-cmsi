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

import pytest
from django.conf import settings as django_settings
from django.core.cache import caches
from django_redis import get_redis_connection

from bkcmsi.apps.weixin.models import WeixinMpAccessToken
from bkcmsi.plugins.builtin.exceptions import BuiltinConfigError, BuiltinWeixinApiError
from bkcmsi.plugins.builtin.weixin import (
    BuiltinWeixinChannelHandler,
    WeixinMPClient,
    WeixinQYClient,
    get_weixin_client,
)
from bkcmsi.plugins.constants import AddressType
from bkcmsi.plugins.models import Address

QY_SETTINGS = {"corp_id": "corp", "corp_secret": "secret", "agent_id": "agent"}


@pytest.fixture(autouse=True)
def _clear_redis_cache():
    caches["redis"].clear()
    yield
    caches["redis"].clear()


def _token_response(access_token="tok", expires_in=7200):
    return True, {"errcode": 0, "access_token": access_token, "expires_in": expires_in}


class TestGetWeixinClient:
    def test_mp_type(self):
        settings = {"wx_type": "mp", "wx_app_id": "app", "wx_secret": "secret", "wx_template_id": "tpl"}
        client = get_weixin_client(settings)
        assert isinstance(client, WeixinMPClient)

    def test_qy_type(self):
        settings = {"wx_type": "qy", "corp_id": "corp", "corp_secret": "secret", "agent_id": "agent"}
        client = get_weixin_client(settings)
        assert isinstance(client, WeixinQYClient)

    def test_qywx_type(self):
        settings = {"wx_type": "qywx", "corp_id": "corp", "corp_secret": "secret", "agent_id": "agent"}
        client = get_weixin_client(settings)
        assert isinstance(client, WeixinQYClient)

    def test_invalid_type_raises(self):
        with pytest.raises(BuiltinConfigError) as exc_info:
            get_weixin_client({"wx_type": "invalid"})
        assert "Invalid wx_type" in str(exc_info.value)


class TestBuiltinWeixinChannelHandler:
    def test_handle_calls_send_message(self, mocker):
        mock_client = mocker.MagicMock()
        mock_client.send_message.return_value = "ok"
        mock_get_client = mocker.patch(
            "bkcmsi.plugins.builtin.weixin.get_weixin_client",
            return_value=mock_client,
        )

        handler = BuiltinWeixinChannelHandler()
        settings = {"wx_type": "mp"}
        receivers = [Address(AddressType.WEIXIN_ID, "openid1")]
        message_data = {"heading": "h", "message": "m"}

        result = handler.handle(settings, receivers, message_data)

        mock_get_client.assert_called_once_with(settings)
        mock_client.send_message.assert_called_once_with(["openid1"], {"heading": "h", "message": "m"})
        assert message_data == {"heading": "h", "message": "m"}
        assert result == {"message": "ok"}


class TestWeixinQYClient:
    def test_get_token_missing_config_raises(self):
        client = WeixinQYClient({"agent_id": "agent"})
        with pytest.raises(BuiltinConfigError) as exc_info:
            client.get_token()
        assert "corp_id and corp_secret are required" in str(exc_info.value)

    def test_get_token_success(self, mocker):
        mocker.patch(
            "bkcmsi.plugins.builtin.weixin.http_get",
            return_value=(True, {"errcode": 0, "access_token": "tok", "expires_in": 7200}),
        )

        client = WeixinQYClient(
            {
                "corp_id": "corp",
                "corp_secret": "secret",
                "agent_id": "agent",
            }
        )
        assert client.get_token() == {"access_token": "tok", "expires_in": 7200}

    def test_get_token_http_failure(self, mocker):
        mocker.patch(
            "bkcmsi.plugins.builtin.weixin.http_get",
            return_value=(False, {"error": "fail"}),
        )

        client = WeixinQYClient(
            {
                "corp_id": "corp",
                "corp_secret": "secret",
                "agent_id": "agent",
            }
        )
        with pytest.raises(BuiltinWeixinApiError) as exc_info:
            client.get_token()
        assert "fail" in str(exc_info.value)

    def test_get_token_api_error(self, mocker):
        mocker.patch(
            "bkcmsi.plugins.builtin.weixin.http_get",
            return_value=(True, {"errcode": 40001, "errmsg": "invalid"}),
        )

        client = WeixinQYClient(
            {
                "corp_id": "corp",
                "corp_secret": "secret",
                "agent_id": "agent",
            }
        )
        with pytest.raises(BuiltinWeixinApiError) as exc_info:
            client.get_token()
        assert "invalid" in str(exc_info.value)

    def test_send_message_success(self, mocker):
        mocker.patch(
            "bkcmsi.plugins.builtin.weixin.http_get",
            return_value=(True, {"errcode": 0, "access_token": "tok", "expires_in": 7200}),
        )
        http_post = mocker.patch(
            "bkcmsi.plugins.builtin.weixin.http_post",
            return_value=(True, {"errcode": 0}),
        )

        client = WeixinQYClient(
            {
                "corp_id": "corp",
                "corp_secret": "secret",
                "agent_id": "agent",
            }
        )
        message_data = {"heading": "h", "message": "m"}
        result = client.send_message(["user1", "user2"], message_data)

        assert result == "ok"
        params = http_post.call_args.kwargs["data"]
        assert params["touser"] == "user1|user2"
        assert params["agentid"] == "agent"
        assert message_data == {"heading": "h", "message": "m"}

    def test_send_message_prefers_agent_id_from_message(self, mocker):
        mocker.patch(
            "bkcmsi.plugins.builtin.weixin.http_get",
            return_value=(True, {"errcode": 0, "access_token": "tok", "expires_in": 7200}),
        )
        http_post = mocker.patch("bkcmsi.plugins.builtin.weixin.http_post", return_value=(True, {"errcode": 0}))
        client = WeixinQYClient({"corp_id": "corp", "corp_secret": "secret", "agent_id": "agent"})
        message_data = {"heading": "h", "message": "m", "wx_qy_agentid": "custom-agent"}

        client.send_message(["user1"], message_data)

        assert http_post.call_args.kwargs["data"]["agentid"] == "custom-agent"
        assert message_data["wx_qy_agentid"] == "custom-agent"

    def test_token_is_cached_per_corp_secret(self, mocker):
        http_get = mocker.patch(
            "bkcmsi.plugins.builtin.weixin.http_get",
            side_effect=[_token_response("tok-a"), _token_response("tok-b")],
        )
        client = WeixinQYClient(QY_SETTINGS)

        assert client.get_token() == {"access_token": "tok-a", "expires_in": 7200}
        assert client.get_token() == {"access_token": "tok-a", "expires_in": 7200}
        assert client.get_token(custom_corp_secret="other")["access_token"] == "tok-b"
        assert http_get.call_count == 2

    def test_cache_expires_with_token(self, mocker):
        mocker.patch("bkcmsi.plugins.builtin.weixin.http_get", return_value=_token_response(expires_in=600))
        client = WeixinQYClient(QY_SETTINGS)

        client.get_token()

        cache_key = client._token_cache_key("corp", "secret")
        assert 0 < caches["redis"].ttl(cache_key) <= 600
        assert "secret" not in cache_key

    def test_redis_cache_uses_json_serializer(self, mocker):
        assert (
            django_settings.CACHES["redis"]["OPTIONS"]["SERIALIZER"] == "django_redis.serializers.json.JSONSerializer"
        )
        mocker.patch("bkcmsi.plugins.builtin.weixin.http_get", return_value=_token_response("tok-json"))
        client = WeixinQYClient(QY_SETTINGS)

        client.get_token()

        raw_key = caches["redis"].make_key(client._token_cache_key("corp", "secret"))
        raw_value = get_redis_connection("redis").get(raw_key)
        assert json.loads(raw_value.decode()) == "tok-json"

    def test_need_refresh_bypasses_cache(self, mocker):
        http_get = mocker.patch(
            "bkcmsi.plugins.builtin.weixin.http_get",
            side_effect=[_token_response("old"), _token_response("new")],
        )
        client = WeixinQYClient(QY_SETTINGS)

        client.get_token()

        assert client.get_token(need_refresh=True)["access_token"] == "new"
        assert client.get_token()["access_token"] == "new"
        assert http_get.call_count == 2

    def test_failed_fetch_is_not_cached(self, mocker):
        http_get = mocker.patch(
            "bkcmsi.plugins.builtin.weixin.http_get",
            side_effect=[(True, {"errcode": 40001, "errmsg": "invalid credential"}), _token_response()],
        )
        client = WeixinQYClient(QY_SETTINGS)

        with pytest.raises(BuiltinWeixinApiError):
            client.get_token()

        assert client.get_token()["access_token"] == "tok"
        assert http_get.call_count == 2

    def test_send_message_prefers_corp_secret_from_message_and_does_not_log_it(self, mocker):
        http_get = mocker.patch(
            "bkcmsi.plugins.builtin.weixin.http_get",
            return_value=(True, {"errcode": 0, "access_token": "tok", "expires_in": 7200}),
        )
        mocker.patch("bkcmsi.plugins.builtin.weixin.http_post", return_value=(True, {"errcode": 0}))
        logger = mocker.patch("bkcmsi.plugins.builtin.weixin.logger")
        client = WeixinQYClient({"corp_id": "corp", "corp_secret": "channel-secret", "agent_id": "agent"})

        client.send_message(["user1"], {"heading": "h", "message": "m", "wx_qy_corpsecret": "custom-secret"})

        assert http_get.call_args.kwargs["data"] == {"corpid": "corp", "corpsecret": "custom-secret"}
        assert logger.debug.called
        assert "custom-secret" not in str(logger.mock_calls)


class TestWeixinMPClient:
    def test_get_token_missing_config_raises(self):
        client = WeixinMPClient({"wx_template_id": "tpl"})
        with pytest.raises(BuiltinConfigError) as exc_info:
            client.get_token()
        assert "wx_app_id and wx_secret are required" in str(exc_info.value)

    @pytest.mark.django_db
    def test_get_token_from_api(self, mocker):
        real_get = WeixinMpAccessToken.objects.get
        call_count = [0]

        def mock_get(*args, **kwargs):
            call_count[0] += 1
            if call_count[0] == 1:
                raise WeixinMpAccessToken.DoesNotExist
            return real_get(*args, **kwargs)

        mocker.patch.object(WeixinMpAccessToken.objects, "get", side_effect=mock_get)
        mock_get_wx = mocker.patch.object(
            WeixinMPClient,
            "_get_wx_access_token",
            return_value={"access_token": "tok", "expires_in": 7200},
        )

        client = WeixinMPClient(
            {
                "wx_app_id": "app123",
                "wx_secret": "secret",
                "wx_template_id": "tpl",
            }
        )
        token_info = client.get_token()

        assert token_info["access_token"] == "tok"
        mock_get_wx.assert_called_once_with("app123", "secret")

        # Verify DB save
        token = WeixinMpAccessToken.objects.get(wx_app_id="app123")
        assert token.access_token == "tok"

    def test_get_token_api_error_raises(self, mocker):
        mocker.patch(
            "bkcmsi.plugins.builtin.weixin.http_get",
            return_value=(True, {"errcode": 40013, "errmsg": "invalid appid"}),
        )
        client = WeixinMPClient({"wx_app_id": "app", "wx_secret": "secret"})

        with pytest.raises(BuiltinWeixinApiError, match="invalid appid"):
            client._get_wx_access_token("app", "secret")

    def test_send_message_success(self, mocker):
        mocker.patch.object(
            WeixinMPClient,
            "get_token",
            return_value={"access_token": "tok", "expires_in": 7200},
        )
        patched_send_msg = mocker.patch.object(
            WeixinMPClient,
            "_send_msg",
            return_value=(True, "ok", 0),
        )

        client = WeixinMPClient(
            {
                "wx_app_id": "app",
                "wx_secret": "secret",
                "wx_template_id": "tpl",
            }
        )
        result = client.send_message(["openid1", "openid2"], {"heading": "h", "message": "m"})

        assert result == "ok"
        assert [call.args[1]["touser"] for call in patched_send_msg.call_args_list] == ["openid1", "openid2"]
        assert patched_send_msg.call_args.args[1]["url"] == ""

    def test_send_message_uses_url_from_message(self, mocker):
        mocker.patch.object(WeixinMPClient, "get_token", return_value={"access_token": "tok"})
        send_msg = mocker.patch.object(WeixinMPClient, "_send_msg", return_value=(True, "ok", 0))
        client = WeixinMPClient({"wx_app_id": "app", "wx_secret": "secret", "wx_template_id": "tpl"})

        client.send_message(["openid1"], {"heading": "h", "message": "m", "url": "https://example.com/alarm/1"})

        assert send_msg.call_args.args[1]["url"] == "https://example.com/alarm/1"

    def test_get_token_does_not_log_secret(self, mocker):
        mocker.patch(
            "bkcmsi.plugins.builtin.weixin.http_get",
            return_value=(True, {"errcode": 0, "access_token": "mp-tok-secret", "expires_in": 7200}),
        )
        logger = mocker.patch("bkcmsi.plugins.builtin.weixin.logger")
        client = WeixinMPClient({"wx_app_id": "app", "wx_secret": "mp-secret"})

        client._get_wx_access_token("app", "mp-secret")

        assert logger.debug.called
        assert "mp-secret" not in str(logger.mock_calls)
        assert "mp-tok-secret" not in str(logger.mock_calls)

    def test_expired_token_is_refreshed_and_retried(self, mocker):
        get_token = mocker.patch.object(
            WeixinMPClient,
            "get_token",
            side_effect=[{"access_token": "stale"}, {"access_token": "fresh"}],
        )
        send_msg = mocker.patch.object(
            WeixinMPClient,
            "_send_msg",
            side_effect=[(False, "expired", 42001), (True, "ok", 0)],
        )
        client = WeixinMPClient({"wx_app_id": "app", "wx_secret": "secret", "wx_template_id": "tpl"})

        assert client.send_message(["openid1"], {"heading": "h", "message": "m"}) == "ok"
        assert get_token.call_args_list[1].kwargs == {"need_refresh": True}
        assert [call.args[0] for call in send_msg.call_args_list] == ["stale", "fresh"]

    def test_send_message_partial_failure(self, mocker):
        mocker.patch.object(
            WeixinMPClient,
            "get_token",
            return_value={"access_token": "tok", "expires_in": 7200},
        )
        mocker.patch.object(
            WeixinMPClient,
            "_send_msg",
            side_effect=[
                (True, "ok", 0),
                (False, "err", 40002),
            ],
        )

        client = WeixinMPClient(
            {
                "wx_app_id": "app",
                "wx_secret": "secret",
                "wx_template_id": "tpl",
            }
        )
        with pytest.raises(BuiltinWeixinApiError) as exc_info:
            client.send_message(["openid1", "openid2"], {"heading": "h", "message": "m"})
        assert "openid2" in str(exc_info.value)
