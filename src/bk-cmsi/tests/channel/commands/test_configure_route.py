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
from django.core.management import CommandError, call_command

from bkcmsi.apps.channel.constants import RecipientType
from bkcmsi.apps.channel.models import AdapterRoute
from bkcmsi.plugins.base import ChannelAdapter
from bkcmsi.plugins.constants import AddressType
from bkcmsi.plugins.models import AdapterSendResult
from bkcmsi.plugins.registry import _adapter_cls_map, register_adapter


class _MockAdapter(ChannelAdapter):
    id = "custom_test"
    accepted_address_types = {"mail": AddressType.EMAIL, "sms": AddressType.LOGIN_NAME}

    def send(self, *args, **kwargs):
        return AdapterSendResult()


@pytest.fixture(scope="module", autouse=True)
def _register_mock_adapter():
    original = dict(_adapter_cls_map)
    register_adapter(_MockAdapter)
    yield
    _adapter_cls_map.clear()
    _adapter_cls_map.update(original)


@pytest.mark.django_db
class TestConfigureRouteCommand:
    def test_create_route(self):
        call_command("configure_route", "tenant_a", "--data-source-id", "1", "--adapter-id", "custom_test")
        assert AdapterRoute.objects.filter(tenant_id="tenant_a", data_source_id=1, adapter_id="custom_test").exists()

    def test_update_existing_route(self):
        AdapterRoute.objects.create(tenant_id="tenant_a", data_source_id=1, adapter_id="partner_example")
        call_command("configure_route", "tenant_a", "--data-source-id", "1", "--adapter-id", "custom_test")
        route = AdapterRoute.objects.get(tenant_id="tenant_a", data_source_id=1)
        assert route.adapter_id == "custom_test"

    def test_nonexistent_adapter_raises(self):
        with pytest.raises(CommandError, match="not registered"):
            call_command("configure_route", "tenant_a", "--data-source-id", "1", "--adapter-id", "nonexistent")

    def test_create_contact_route_for_channel(self):
        call_command(
            "configure_route", "tenant_a", "--contact", "--channel-type", "mail", "--adapter-id", "custom_test"
        )

        route = AdapterRoute.objects.get(tenant_id="tenant_a", recipient_type=RecipientType.CONTACT)
        assert route.channel_type == "mail"
        assert route.data_source_id == 0
        assert route.adapter_id == "custom_test"

    def test_route_without_channel_type_applies_to_all_channels(self):
        call_command("configure_route", "tenant_a", "--data-source-id", "1", "--adapter-id", "custom_test")

        assert AdapterRoute.objects.get(tenant_id="tenant_a", data_source_id=1).channel_type == ""

    def test_channel_routes_are_independent(self):
        call_command("configure_route", "tenant_a", "--data-source-id", "1", "--adapter-id", "custom_test")
        call_command(
            "configure_route",
            "tenant_a",
            "--data-source-id",
            "1",
            "--channel-type",
            "mail",
            "--adapter-id",
            "custom_test",
        )

        assert AdapterRoute.objects.filter(tenant_id="tenant_a", data_source_id=1).count() == 2

    def test_channel_must_be_declared_in_accepted_address_types(self):
        with pytest.raises(CommandError, match="does not support channel 'voice'"):
            call_command(
                "configure_route",
                "tenant_a",
                "--data-source-id",
                "1",
                "--channel-type",
                "voice",
                "--adapter-id",
                "custom_test",
            )

    def test_contact_route_requires_adapter_to_accept_contact_address(self):
        with pytest.raises(CommandError, match="does not accept phone on 'sms'. Accepted: login_name"):
            call_command(
                "configure_route", "tenant_a", "--contact", "--channel-type", "sms", "--adapter-id", "custom_test"
            )

    def test_user_route_only_requires_channel_support(self):
        call_command(
            "configure_route",
            "tenant_a",
            "--data-source-id",
            "1",
            "--channel-type",
            "sms",
            "--adapter-id",
            "custom_test",
        )

        assert AdapterRoute.objects.filter(tenant_id="tenant_a", channel_type="sms").exists()

    def test_data_source_and_contact_are_mutually_exclusive(self):
        with pytest.raises(CommandError):
            call_command(
                "configure_route", "tenant_a", "--contact", "--data-source-id", "1", "--adapter-id", "custom_test"
            )

    def test_use_contact_info_option_is_removed(self):
        with pytest.raises(CommandError):
            call_command(
                "configure_route",
                "tenant_a",
                "--data-source-id",
                "1",
                "--adapter-id",
                "custom_test",
                "--use-contact-info",
            )
