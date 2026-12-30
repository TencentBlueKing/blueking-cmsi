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

import logging

import pytest

from bkcmsi.plugins.builtin.exceptions import BuiltinSmtpError
from bkcmsi.plugins.builtin.toolkit.smtp import SMTPClient


class TestSMTPClient:
    """Test SMTPClient"""

    def test_missing_required_field_raises(self):
        """Missing sender/receiver/title/content → BuiltinSmtpError"""
        client = SMTPClient(smtp_host="smtp.example.com", smtp_port=25)

        for field in ["sender", "receiver", "title", "content"]:
            kwargs = {"sender": "a@b.com", "receiver": ["c@d.com"], "title": "t", "content": "c"}
            kwargs.pop(field)

            with pytest.raises(BuiltinSmtpError, match=f"Missing required field: {field}"):
                client.send_mail(kwargs)

    def test_no_recipients_raises(self):
        """Empty receiver + no cc → BuiltinSmtpError (raises Missing required field first)"""
        client = SMTPClient(smtp_host="smtp.example.com", smtp_port=25)
        kwargs = {"sender": "a@b.com", "receiver": [], "title": "t", "content": "c"}

        # Empty receiver fails required-fields check before "No recipients specified"
        with pytest.raises(BuiltinSmtpError, match="Missing required field: receiver"):
            client.send_mail(kwargs)

    def test_send_success(self, mocker):
        """Mock smtplib.SMTP, verify sendmail called"""
        mock_smtp = mocker.MagicMock()
        mocker.patch("bkcmsi.plugins.builtin.toolkit.smtp.smtplib.SMTP", return_value=mock_smtp)

        client = SMTPClient(smtp_host="smtp.example.com", smtp_port=25)
        kwargs = {
            "sender": "from@example.com",
            "receiver": ["to@example.com"],
            "title": "Test",
            "content": "Hello",
        }

        client.send_mail(kwargs)

        mock_smtp.sendmail.assert_called_once()
        call_args = mock_smtp.sendmail.call_args
        assert call_args[0][0] == "from@example.com"
        assert call_args[0][1] == ["to@example.com"]
        mock_smtp.quit.assert_called_once()

    def test_send_ssl(self, mocker):
        """Mock smtplib.SMTP_SSL when smtp_usessl=True"""
        mock_smtp_instance = mocker.MagicMock()
        smtp_ssl_patch = mocker.patch(
            "bkcmsi.plugins.builtin.toolkit.smtp.smtplib.SMTP_SSL",
            return_value=mock_smtp_instance,
        )

        client = SMTPClient(
            smtp_host="smtp.example.com",
            smtp_port=465,
            smtp_usessl=True,
        )
        kwargs = {
            "sender": "from@example.com",
            "receiver": ["to@example.com"],
            "title": "Test",
            "content": "Hello",
        }

        client.send_mail(kwargs)

        smtp_ssl_patch.assert_called_once_with("smtp.example.com", 465, timeout=10)
        mock_smtp_instance.sendmail.assert_called_once()

    def test_send_tls(self, mocker):
        """Verify ehlo+starttls+ehlo called when smtp_usetls=True"""
        mock_smtp = mocker.MagicMock()
        mocker.patch("bkcmsi.plugins.builtin.toolkit.smtp.smtplib.SMTP", return_value=mock_smtp)

        client = SMTPClient(
            smtp_host="smtp.example.com",
            smtp_port=25,
            smtp_usetls=True,
        )
        kwargs = {
            "sender": "from@example.com",
            "receiver": ["to@example.com"],
            "title": "Test",
            "content": "Hello",
        }

        client.send_mail(kwargs)

        mock_smtp.ehlo.assert_called()
        mock_smtp.starttls.assert_called_once()
        assert mock_smtp.ehlo.call_count >= 2

    def test_smtp_exception_raises(self, mocker):
        """Mock smtp.sendmail to raise Exception → BuiltinSmtpError"""
        mock_smtp = mocker.MagicMock()
        original_error = ConnectionError("Connection refused")
        mock_smtp.sendmail.side_effect = original_error
        mocker.patch("bkcmsi.plugins.builtin.toolkit.smtp.smtplib.SMTP", return_value=mock_smtp)

        client = SMTPClient(smtp_host="smtp.example.com", smtp_port=25)
        kwargs = {
            "sender": "from@example.com",
            "receiver": ["to@example.com"],
            "title": "Test",
            "content": "Hello",
        }

        with pytest.raises(BuiltinSmtpError, match="Failed to send mail") as exc_info:
            client.send_mail(kwargs)

        assert exc_info.value.__cause__ is original_error

    def test_smtp_exception_log_omits_mail_content(self, mocker, caplog):
        mock_smtp = mocker.MagicMock()
        mock_smtp.sendmail.side_effect = ConnectionError("Connection refused")
        mocker.patch("bkcmsi.plugins.builtin.toolkit.smtp.smtplib.SMTP", return_value=mock_smtp)
        kwargs = {
            "sender": "from@example.com",
            "receiver": ["to@example.com"],
            "title": "Test",
            "content": "verification-code-123456",
        }

        with caplog.at_level(logging.ERROR, logger="component"), pytest.raises(BuiltinSmtpError):
            SMTPClient(smtp_host="smtp.example.com", smtp_port=25).send_mail(kwargs)

        assert "receiver_count: 1" in caplog.text
        assert "verification-code-123456" not in caplog.text
        assert "Content-Type" not in caplog.text
