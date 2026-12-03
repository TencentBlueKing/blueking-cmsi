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
from bkcmsi.plugins.builtin.sms import BuiltinSMSChannelHandler
from bkcmsi.plugins.constants import AddressType
from bkcmsi.plugins.models import Address


class TestBuiltinSMSChannelHandler:
    """Test BuiltinSMSChannelHandler"""

    def test_group_by_phone_country_code_default_only(self):
        """All 86 → one group"""
        handler = BuiltinSMSChannelHandler()
        telephones = [
            Address(AddressType.PHONE, "13800138000", "86"),
            Address(AddressType.PHONE, "13900139000", "86"),
        ]

        groups = handler._group_by_phone_country_code(telephones)

        assert groups == [telephones]

    def test_group_by_phone_country_code_mixed(self):
        """86 + other → two groups"""
        handler = BuiltinSMSChannelHandler()
        telephones = [
            Address(AddressType.PHONE, "13800138000", "86"),
            Address(AddressType.PHONE, "1234567890", "1"),
        ]

        groups = handler._group_by_phone_country_code(telephones)

        # "default" < "other" in sorted order
        assert groups == [[telephones[0]], [telephones[1]]]

    def test_calculate_signature(self):
        """Verify SHA256 output"""
        handler = BuiltinSMSChannelHandler()
        app_key = "test_key"
        rnd = 123456
        cur_time = 1700000000
        mobiles = ["13800138000", "13900139000"]

        text = "appkey=%s&random=%s&time=%s&mobile=%s" % (app_key, rnd, cur_time, ",".join(mobiles))
        expected = hashlib.sha256(force_bytes(text)).hexdigest()

        result = handler._calculate_signature(app_key, rnd, cur_time, mobiles)

        assert result == expected

    def test_missing_config_raises(self):
        """No qcloud_app_id → BuiltinConfigError"""
        handler = BuiltinSMSChannelHandler()
        settings = {}
        receivers = [Address(AddressType.PHONE, "13800138000")]
        message_data = {"content": "test"}

        with pytest.raises(
            BuiltinConfigError,
            match="QCloud SMS configuration is incomplete",
        ):
            handler.handle(settings, receivers, message_data)

        settings = {"qcloud_app_id": "app123"}  # missing qcloud_app_key
        with pytest.raises(
            BuiltinConfigError,
            match="QCloud SMS configuration is incomplete",
        ):
            handler.handle(settings, receivers, message_data)

    def test_send_success(self, mocker, sms_settings):
        """Mock http_post to return (True, {'result': 0}), verify success"""
        mocker.patch("bkcmsi.plugins.builtin.sms.http_post", return_value=(True, {"result": 0}))

        handler = BuiltinSMSChannelHandler()
        receivers = [Address(AddressType.PHONE, "13800138000", "86")]
        message_data = {
            "content": "test message",
        }

        result = handler.handle(sms_settings, receivers, message_data)

        assert result == {"message": "ok"}

    def test_send_api_failure(self, mocker, sms_settings):
        """Mock http_post to return (False, {'errmsg': 'fail'}), verify BuiltinQCloudApiError"""
        mocker.patch("bkcmsi.plugins.builtin.sms.http_post", return_value=(False, {"errmsg": "fail"}))

        handler = BuiltinSMSChannelHandler()
        receivers = [Address(AddressType.PHONE, "13800138000", "86")]
        message_data = {
            "content": "test message",
        }

        with pytest.raises(BuiltinQCloudApiError, match="fail"):
            handler.handle(sms_settings, receivers, message_data)

    def test_send_api_result_nonzero_raises(self, mocker, sms_settings):
        """When result != 0, raises BuiltinQCloudApiError"""
        mocker.patch("bkcmsi.plugins.builtin.sms.http_post", return_value=(True, {"result": 1, "errmsg": "invalid"}))

        handler = BuiltinSMSChannelHandler()
        receivers = [Address(AddressType.PHONE, "13800138000", "86")]
        message_data = {
            "content": "test message",
        }

        with pytest.raises(BuiltinQCloudApiError, match="invalid"):
            handler.handle(sms_settings, receivers, message_data)

    def test_sms_sign_prepended(self, mocker, sms_settings):
        """When content doesn't start with '【', sign is prepended"""
        mock_http_post = mocker.patch("bkcmsi.plugins.builtin.sms.http_post", return_value=(True, {"result": 0}))

        handler = BuiltinSMSChannelHandler()
        receivers = [Address(AddressType.PHONE, "13800138000", "86")]
        message_data = {
            "content": "hello world",
        }
        sms_settings["qcloud_sms_sign"] = "mysign"

        handler.handle(sms_settings, receivers, message_data)

        call_args = mock_http_post.call_args
        params = call_args[1]["data"]
        assert params["msg"] == "【mysign】hello world"
        assert params["tel"] == [{"nationcode": "86", "mobile": "13800138000"}]
