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
from bkcmsi.biz.sending.recipients import DeliveryBatch, Resolution, resolve_recipients
from bkcmsi.components.bk_user import BkUserProfile
from bkcmsi.plugins.constants import AddressType, RecipientFailureReason
from bkcmsi.plugins.models import Address, DeliveryItem


class _Adapter:
    def __init__(self, accepted_address_types):
        self.accepted_address_types = accepted_address_types


ADAPTERS = {
    "builtin": _Adapter({"mail": AddressType.EMAIL, "sms": AddressType.PHONE}),
    "tof": _Adapter({"mail": AddressType.LOGIN_NAME, "sms": AddressType.LOGIN_NAME}),
}


def _adapter_cls(adapter_id):
    if adapter_id not in ADAPTERS:
        raise NotImplementedError(f"Adapter '{adapter_id}' not registered")
    return ADAPTERS[adapter_id]


MODULE = "bkcmsi.biz.sending.recipients"


@pytest.fixture(autouse=True)
def _registered_adapters(mocker):
    mocker.patch(f"{MODULE}.get_adapter_cls", side_effect=_adapter_cls)


@pytest.fixture
def given_routes(mocker):
    def given(contact_adapter="builtin", user_routes=None, profiles=None):
        router = mocker.patch(f"{MODULE}.AdapterRouter").return_value
        router.contact_adapter_id.return_value = contact_adapter
        router.user_adapter_id.side_effect = lambda data_source_id: (user_routes or {}).get(data_source_id, "builtin")
        mocker.patch(f"{MODULE}.get_user_detail_infos", return_value=profiles or {})

    return given


def _profile(username, data_source_id=1, **fields):
    return BkUserProfile(username=username, data_source_id=data_source_id, **fields)


class TestContacts:
    def test_mail_contacts_become_email_items(self, given_routes):
        given_routes()
        resolution = resolve_recipients(SendCommand("t", "mail", {}, receivers=["a@x.com"]))

        assert resolution == Resolution(
            batches=[DeliveryBatch("builtin", items=[DeliveryItem("a@x.com", Address(AddressType.EMAIL, "a@x.com"))])]
        )

    def test_phone_contacts_keep_country_code_and_use_number_as_key(self, given_routes):
        command = SendCommand("t", "sms", {}, receivers=[{"phone": "13800138000", "phone_country_code": "852"}])

        given_routes()

        batch = resolve_recipients(command).batches[0]

        assert batch.items == [DeliveryItem("13800138000", Address(AddressType.PHONE, "13800138000", "852"))]

    @pytest.mark.parametrize(
        ("channel_type", "contact", "key", "address_type"),
        [
            ("sms", {"phone": "13800138000", "phone_country_code": "86"}, "13800138000", "phone"),
            ("mail", "a@x.com", "a@x.com", "email"),
        ],
    )
    def test_adapter_not_accepting_contact_type_rejects_whole_batch(
        self, given_routes, channel_type, contact, key, address_type
    ):
        command = SendCommand("t", channel_type, {}, receivers=[contact])

        given_routes(contact_adapter="tof")

        batch = resolve_recipients(command).batches[0]

        assert batch.items == []
        assert batch.rejected == {key: RecipientFailureReason.CHANNEL_ERROR}
        assert batch.message == f"[tof] does not accept {address_type} on {channel_type}"


class TestUsers:
    def test_users_are_grouped_by_routed_adapter(self, given_routes):
        profiles = {
            "u1": _profile("u1", 1, email="u1@x.com"),
            "u2": _profile("u2", 2, login_name="u2_login"),
        }
        command = SendCommand("t", "mail", {}, usernames=["u1", "u2"])

        given_routes(user_routes={2: "tof"}, profiles=profiles)

        resolution = resolve_recipients(command)

        assert resolution.batches == [
            DeliveryBatch("builtin", items=[DeliveryItem("u1", Address(AddressType.EMAIL, "u1@x.com"))]),
            DeliveryBatch("tof", items=[DeliveryItem("u2", Address(AddressType.LOGIN_NAME, "u2_login"))]),
        ]

    def test_does_not_fall_back_to_other_address_types(self, given_routes):
        profiles = {"u1": _profile("u1", 1, email="u1@x.com")}
        command = SendCommand("t", "mail", {}, usernames=["u1"])

        given_routes(user_routes={1: "tof"}, profiles=profiles)

        batch = resolve_recipients(command).batches[0]

        assert batch.items == []
        assert batch.rejected == {"u1": RecipientFailureReason.INVALID_RECEIVER}
        assert batch.message == "Some users are missing login_name"

    def test_phone_defaults_country_code_to_86(self, given_routes):
        profiles = {"u1": _profile("u1", 1, phone="13800138000")}
        command = SendCommand("t", "sms", {}, usernames=["u1"])

        given_routes(profiles=profiles)

        batch = resolve_recipients(command).batches[0]

        assert batch.items == [DeliveryItem("u1", Address(AddressType.PHONE, "13800138000", "86"))]

    def test_missing_address_is_rejected_as_invalid_receiver(self, given_routes):
        profiles = {"u1": _profile("u1", 1, email="u1@x.com"), "u2": _profile("u2", 1)}
        command = SendCommand("t", "mail", {}, usernames=["u1", "u2"])

        given_routes(profiles=profiles)

        batch = resolve_recipients(command).batches[0]

        assert [item.key for item in batch.items] == ["u1"]
        assert batch.rejected == {"u2": RecipientFailureReason.INVALID_RECEIVER}
        assert batch.message == "Some users are missing email"

    @pytest.mark.parametrize("adapter_id", ["builtin", "unregistered"])
    def test_unsupported_channel_or_unregistered_adapter_rejects_batch(self, given_routes, adapter_id):
        profiles = {"u1": _profile("u1", 1, wx_userid="wx1")}
        command = SendCommand("t", "weixin", {}, usernames=["u1"])

        given_routes(user_routes={1: adapter_id}, profiles=profiles)

        batch = resolve_recipients(command).batches[0]

        assert batch.rejected == {"u1": RecipientFailureReason.CHANNEL_ERROR}
        assert batch.message == f"[{adapter_id}] does not support channel weixin"

    def test_unknown_usernames_are_not_found(self, given_routes):
        command = SendCommand("t", "mail", {}, usernames=["ghost"])

        given_routes(profiles={})

        resolution = resolve_recipients(command)

        assert resolution == Resolution(batches=[], not_found=["ghost"])

    def test_queries_bk_user_once_with_sorted_usernames(self, given_routes, mocker):
        given_routes()
        get_user_detail_infos = mocker.patch(f"{MODULE}.get_user_detail_infos", return_value={})

        resolve_recipients(SendCommand("t", "mail", {}, usernames=["b", "a"]))

        get_user_detail_infos.assert_called_once_with("t", "a,b")
