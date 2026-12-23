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

from bkcmsi.plugins.builtin.adapter import BuiltinAdapter
from bkcmsi.plugins.builtin.exceptions import BuiltinConfigError, BuiltinSmtpError
from bkcmsi.plugins.constants import AddressType, RecipientFailureReason
from bkcmsi.plugins.exceptions import UnsupportedChannelError
from bkcmsi.plugins.models import Address, DeliveryItem


@pytest.fixture
def mock_handler(mocker):
    handler = mocker.MagicMock()
    handler.handle.return_value = {"message": "sent"}
    mocker.patch.object(BuiltinAdapter, "_get_handler_cls", return_value=mocker.MagicMock(return_value=handler))
    return handler


def _email(key, value):
    return DeliveryItem(key, Address(AddressType.EMAIL, value))


class TestBuiltinAdapterSend:
    def test_unsupported_channel_type_raises_channel_error(self):
        with pytest.raises(UnsupportedChannelError) as exc_info:
            BuiltinAdapter().send("unsupported_type", {}, [_email("u1", "u1@x.com")], {})

        assert exc_info.value.code == RecipientFailureReason.CHANNEL_ERROR

    def test_email_items_are_sent_and_reported_by_key(self, mock_handler, mail_settings):
        items = [_email("user_a", "user_a@example.com"), _email("user_b", "user_b@example.com")]

        result = BuiltinAdapter().send("mail", mail_settings, items, {"subject": "test"})

        assert result.succeeded == ["user_a", "user_b"]
        assert result.failed == {}
        assert result.message == "sent"
        assert mock_handler.handle.call_args[0][1] == [item.address for item in items]

    def test_phone_items_are_passed_to_handler_as_addresses(self, mock_handler, mail_settings):
        address = Address(AddressType.PHONE, "13800138000", "852")

        result = BuiltinAdapter().send("sms", mail_settings, [DeliveryItem("13800138000", address)], {"content": "hi"})

        assert result.succeeded == ["13800138000"]
        assert mock_handler.handle.call_args[0][1] == [address]

    @pytest.mark.parametrize(
        ("error", "expected_code"),
        [
            (BuiltinConfigError("Missing SMTP config"), RecipientFailureReason.CONFIG_ERROR),
            (BuiltinSmtpError("Connection refused"), RecipientFailureReason.REQUEST_ERROR),
        ],
    )
    def test_handler_errors_propagate_with_their_code(self, mock_handler, mail_settings, error, expected_code):
        mock_handler.handle.side_effect = error

        with pytest.raises(type(error)) as exc_info:
            BuiltinAdapter().send("mail", mail_settings, [_email("user_a", "user_a@example.com")], {})

        assert exc_info.value.code == expected_code


class TestBuiltinCapabilities:
    def test_declares_address_type_per_channel(self):
        assert BuiltinAdapter.accepted_address_types == {
            "mail": AddressType.EMAIL,
            "sms": AddressType.PHONE,
            "voice": AddressType.PHONE,
            "weixin": AddressType.WEIXIN_ID,
        }

    def test_every_declared_channel_has_a_handler(self):
        assert set(BuiltinAdapter.accepted_address_types) <= set(BuiltinAdapter.channel_handler_map)
