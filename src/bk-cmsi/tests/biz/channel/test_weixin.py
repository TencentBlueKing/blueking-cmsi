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

from bkcmsi.biz.channel.channel_resolver import ResolvedChannel
from bkcmsi.biz.channel.weixin import WeixinChannelHandler
from bkcmsi.plugins.builtin.exceptions import BuiltinConfigError, BuiltinWeixinApiError
from bkcmsi.utils.std_error import APIError


def _channel(custom_channel_url=""):
    return ResolvedChannel(
        id=1, tenant_id="t", channel_type="weixin", settings={"wx_type": "qy"}, custom_channel_url=custom_channel_url
    )


@pytest.fixture
def resolve_channel(mocker):
    return mocker.patch("bkcmsi.biz.channel.weixin.resolve_channel", return_value=_channel())


@pytest.fixture
def weixin_client(mocker):
    return mocker.patch("bkcmsi.biz.channel.weixin.get_weixin_client").return_value


class TestGetWeixinToken:
    def test_returns_token(self, resolve_channel, weixin_client):
        weixin_client.get_token.return_value = {"access_token": "tok", "expires_in": 7200}

        assert WeixinChannelHandler.get_token("t") == {"access_token": "tok", "expires_in": 7200}

    def test_custom_channel_has_no_token(self, resolve_channel, weixin_client):
        resolve_channel.return_value = _channel("https://example.com/send")

        with pytest.raises(APIError) as exc_info:
            WeixinChannelHandler.get_token("t")

        assert exc_info.value.code == "CHANNEL_CUSTOMIZED"
        weixin_client.get_token.assert_not_called()

    @pytest.mark.parametrize("error", [BuiltinWeixinApiError("invalid credential"), BuiltinConfigError("missing")])
    def test_adapter_error_becomes_get_token_failed(self, resolve_channel, weixin_client, error):
        weixin_client.get_token.side_effect = error

        with pytest.raises(APIError) as exc_info:
            WeixinChannelHandler.get_token("t")

        assert exc_info.value.code == "GET_TOKEN_FAILED"
        assert exc_info.value.message == f"Failed to get token: {error}"
