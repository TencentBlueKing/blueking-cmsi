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

"""Tests for bkcmsi.plugins.models - AdapterContext and AdapterSendResult dataclasses."""

from dataclasses import FrozenInstanceError

import pytest

import bkcmsi.plugins.models as plugin_models
from bkcmsi.plugins.constants import AddressType, RecipientFailureReason
from bkcmsi.plugins.models import AdapterContext, AdapterSendResult


class TestAdapterContext:
    """Tests for AdapterContext dataclass."""

    def test_default_values(self):
        ctx = AdapterContext()
        assert ctx.extra_credentials == {}

    def test_custom_credentials(self):
        creds = {"api_key": "secret", "token": "abc123"}
        ctx = AdapterContext(extra_credentials=creds)
        assert ctx.extra_credentials == creds

    def test_empty_dict_vs_default(self):
        ctx = AdapterContext(extra_credentials={})
        assert ctx.extra_credentials == {}
        assert ctx.extra_credentials is not None

    def test_sender_defaults_to_none(self):
        assert AdapterContext().sender is None


class TestSender:
    def test_type_defaults_to_empty(self):
        assert plugin_models.Sender("notice").type == ""

    def test_sender_is_immutable(self):
        with pytest.raises(FrozenInstanceError):
            plugin_models.Sender("notice").value = "other"


class TestAdapterSendResult:
    def test_default_values(self):
        result = AdapterSendResult()
        assert result.succeeded == []
        assert result.failed == {}
        assert result.message == ""

    def test_failed_recipients_carry_their_own_reason(self):
        result = AdapterSendResult(
            succeeded=["user1"],
            failed={"user2": RecipientFailureReason.INVALID_RECEIVER, "user3": RecipientFailureReason.CHANNEL_ERROR},
        )
        assert result.failed["user2"] == RecipientFailureReason.INVALID_RECEIVER
        assert result.failed["user3"] == RecipientFailureReason.CHANNEL_ERROR

    def test_result_is_immutable(self):
        with pytest.raises(FrozenInstanceError):
            AdapterSendResult().message = "changed"


class TestDeliveryItem:
    def test_phone_address_keeps_country_code(self):
        item = plugin_models.DeliveryItem(
            key="13800138000",
            address=plugin_models.Address(AddressType.PHONE, "13800138000", country_code="86"),
        )
        assert item.address.type == AddressType.PHONE
        assert item.address.country_code == "86"

    def test_delivery_item_is_immutable(self):
        item = plugin_models.DeliveryItem("u1", plugin_models.Address(AddressType.EMAIL, "u1@example.com"))
        with pytest.raises(FrozenInstanceError):
            item.key = "u2"
