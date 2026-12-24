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

from bkcmsi.plugins.builtin.exceptions import BuiltinConfigError
from bkcmsi.plugins.builtin.mail import BuiltinMailChannelHandler
from bkcmsi.plugins.constants import AddressType
from bkcmsi.plugins.models import Address


class TestBuiltinMailChannelHandler:
    """Test BuiltinMailChannelHandler"""

    def test_incomplete_config_raises(self):
        """Missing smtp_host/port/user/pwd → BuiltinConfigError"""
        handler = BuiltinMailChannelHandler()
        settings = {"smtp_host": "smtp.example.com"}  # missing port, user, pwd
        receivers = [Address(AddressType.EMAIL, "a@b.com")]

        with pytest.raises(BuiltinConfigError, match="SMTP configuration is incomplete"):
            handler.handle(settings, receivers, {"title": "t", "content": "c"})

        settings = {"smtp_host": "smtp.example.com", "smtp_port": 25}  # missing user, pwd
        with pytest.raises(BuiltinConfigError, match="SMTP configuration is incomplete"):
            handler.handle(settings, receivers, {"title": "t", "content": "c"})

    def test_default_sender_applied(self, mocker, mail_settings):
        """When message_data has no 'sender', mail_sender from settings is used"""
        mock_smtp = mocker.MagicMock()
        mocker.patch("bkcmsi.plugins.builtin.mail.SMTPClient", return_value=mock_smtp)

        handler = BuiltinMailChannelHandler()
        receivers = [Address(AddressType.EMAIL, "a@b.com")]
        message_data = {"title": "t", "content": "c"}

        handler.handle(mail_settings, receivers, message_data)

        assert message_data["sender"] == mail_settings["mail_sender"]
        assert message_data["receiver"] == ["a@b.com"]
        mock_smtp.send_mail.assert_called_once_with(message_data)

    def test_empty_mail_sender_falls_back_to_default(self, mocker, mail_settings):
        """mail_sender 配置为空串时，回退到默认发件人"""
        mock_smtp = mocker.MagicMock()
        mocker.patch("bkcmsi.plugins.builtin.mail.SMTPClient", return_value=mock_smtp)

        handler = BuiltinMailChannelHandler()
        message_data = {"title": "t", "content": "c"}
        handler.handle({**mail_settings, "mail_sender": ""}, [Address(AddressType.EMAIL, "a@b.com")], message_data)

        assert message_data["sender"] == handler.default_mail_sender

    def test_custom_sender_preserved(self, mocker, mail_settings):
        """When message_data already has 'sender', it's kept"""
        mock_smtp = mocker.MagicMock()
        mocker.patch("bkcmsi.plugins.builtin.mail.SMTPClient", return_value=mock_smtp)

        handler = BuiltinMailChannelHandler()
        custom_sender = "custom@example.com"
        receivers = [Address(AddressType.EMAIL, "a@b.com")]
        message_data = {"sender": custom_sender, "title": "t", "content": "c"}

        handler.handle(mail_settings, receivers, message_data)

        assert message_data["sender"] == custom_sender
        assert message_data["receiver"] == ["a@b.com"]
        mock_smtp.send_mail.assert_called_once_with(message_data)

    def test_send_success(self, mocker, mail_settings):
        """Mock SMTPClient.send_mail, verify it's called, returns {'message': 'ok'}"""
        mock_smtp = mocker.MagicMock()
        mocker.patch("bkcmsi.plugins.builtin.mail.SMTPClient", return_value=mock_smtp)

        handler = BuiltinMailChannelHandler()
        receivers = [Address(AddressType.EMAIL, "a@b.com")]
        message_data = {"title": "t", "content": "c"}

        result = handler.handle(mail_settings, receivers, message_data)

        assert result == {"message": "ok"}
        mock_smtp.send_mail.assert_called_once_with(message_data)
