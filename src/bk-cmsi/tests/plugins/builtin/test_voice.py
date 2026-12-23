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

import hashlib

import pytest
from django.utils.encoding import force_bytes

from bkcmsi.plugins.builtin.exceptions import BuiltinConfigError, BuiltinQCloudApiError
from bkcmsi.plugins.builtin.voice import BuiltinVoiceChannelHandler
from bkcmsi.plugins.constants import AddressType
from bkcmsi.plugins.models import Address


class TestBuiltinVoiceChannelHandler:
    """Test BuiltinVoiceChannelHandler"""

    def test_generate_sig(self):
        """Verify SHA256 output"""
        handler = BuiltinVoiceChannelHandler()
        qcloud_app_key = "test_key"
        mobile = "13800138000"
        random_int = 12345
        now = 1700000000

        text = "appkey={}&random={}&time={}&mobile={}".format(qcloud_app_key, random_int, now, mobile)
        expected = hashlib.sha256(force_bytes(text)).hexdigest()

        result = handler._generate_sig(qcloud_app_key, mobile, random_int, now)

        assert result == expected

    def test_missing_config_raises(self):
        """BuiltinConfigError when qcloud_app_id or qcloud_app_key missing"""
        handler = BuiltinVoiceChannelHandler()
        settings = {}
        receivers = [Address(AddressType.PHONE, "13800138000")]
        message_data = {
            "auto_read_message": "test.mp3",
        }

        with pytest.raises(
            BuiltinConfigError,
            match="QCloud Voice configuration is incomplete",
        ):
            handler.handle(settings, receivers, message_data)

        settings = {"qcloud_app_id": "app123"}  # missing qcloud_app_key
        with pytest.raises(
            BuiltinConfigError,
            match="QCloud Voice configuration is incomplete",
        ):
            handler.handle(settings, receivers, message_data)

    def test_send_success(self, mocker):
        """Mock http_post → success"""
        mocker.patch("bkcmsi.plugins.builtin.voice.http_post", return_value=(True, {"result": 0}))

        handler = BuiltinVoiceChannelHandler()
        settings = {"qcloud_app_id": "app123", "qcloud_app_key": "key456"}
        receivers = [Address(AddressType.PHONE, "13800138000", "86")]
        message_data = {
            "auto_read_message": "test.mp3",
        }

        result = handler.handle(settings, receivers, message_data)

        assert result == {"message": "ok"}

    def test_country_code_is_sent_as_nationcode(self, mocker):
        mock_http_post = mocker.patch("bkcmsi.plugins.builtin.voice.http_post", return_value=(True, {"result": 0}))
        settings = {"qcloud_app_id": "app123", "qcloud_app_key": "key456"}

        BuiltinVoiceChannelHandler().handle(
            settings, [Address(AddressType.PHONE, "51234567", "852")], {"auto_read_message": "test.mp3"}
        )

        assert mock_http_post.call_args[1]["data"]["tel"] == {"mobile": "51234567", "nationcode": "852"}

    def test_send_api_failure(self, mocker):
        """Mock http_post → failure raises BuiltinQCloudApiError"""
        mocker.patch(
            "bkcmsi.plugins.builtin.voice.http_post",
            return_value=(False, {"errmsg": "QCloud Voice API request failed"}),
        )

        handler = BuiltinVoiceChannelHandler()
        settings = {"qcloud_app_id": "app123", "qcloud_app_key": "key456"}
        receivers = [Address(AddressType.PHONE, "13800138000", "86")]
        message_data = {
            "auto_read_message": "test.mp3",
        }

        with pytest.raises(BuiltinQCloudApiError, match="QCloud Voice API request failed"):
            handler.handle(settings, receivers, message_data)
