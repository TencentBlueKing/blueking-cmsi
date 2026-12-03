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

from bkcmsi.apps.channel.constants import RecipientType
from bkcmsi.apps.channel.models import AdapterRoute
from bkcmsi.biz.sending.recipients import AdapterRouter


@pytest.mark.django_db
class TestAdapterRouterUserRoutes:
    def test_explicit_route_and_default_fallback(self, data_source_route_partner, settings):
        settings.DEFAULT_ADAPTER_ID = "builtin"
        router = AdapterRouter(tenant_id="tenant_a", channel_type="mail")

        assert router.user_adapter_id(2) == "partner_example"
        assert router.user_adapter_id(999) == "builtin"

    def test_offshore_data_source_routes_to_its_own_adapter(self, data_source_route_offshore, settings):
        settings.DEFAULT_ADAPTER_ID = "builtin"

        assert AdapterRouter(tenant_id="tenant_a", channel_type="mail").user_adapter_id(3) == "tof_external"


@pytest.mark.django_db
class TestAdapterRouterChannelPrecedence:
    def test_channel_specific_user_route_overrides_all_channels(self, settings):
        settings.DEFAULT_ADAPTER_ID = "builtin"
        AdapterRoute.objects.create(tenant_id="tenant_a", data_source_id=1, adapter_id="tof")
        AdapterRoute.objects.create(
            tenant_id="tenant_a", channel_type="weixin", data_source_id=1, adapter_id="builtin"
        )

        assert AdapterRouter("tenant_a", "mail").user_adapter_id(1) == "tof"
        assert AdapterRouter("tenant_a", "weixin").user_adapter_id(1) == "builtin"

    def test_user_adapter_id_is_public(self, settings):
        settings.DEFAULT_ADAPTER_ID = "builtin"
        AdapterRoute.objects.create(tenant_id="tenant_a", data_source_id=3, adapter_id="tof_external")

        assert AdapterRouter("tenant_a", "mail").user_adapter_id(3) == "tof_external"
        assert AdapterRouter("tenant_a", "mail").user_adapter_id(9) == "builtin"

    def test_user_route_does_not_fall_back_to_default_tenant(self, settings):
        settings.DEFAULT_ADAPTER_ID = "builtin"
        AdapterRoute.objects.create(tenant_id="default", data_source_id=1, adapter_id="tof")

        assert AdapterRouter("tenant_a", "mail").user_adapter_id(1) == "builtin"


@pytest.mark.django_db
class TestAdapterRouterContactRoutes:
    def _contact_route(self, tenant_id, adapter_id, channel_type=""):
        AdapterRoute.objects.create(
            tenant_id=tenant_id,
            channel_type=channel_type,
            recipient_type=RecipientType.CONTACT,
            adapter_id=adapter_id,
        )

    def test_falls_back_to_default_adapter_without_routes(self, settings):
        settings.DEFAULT_ADAPTER_ID = "builtin"

        assert AdapterRouter("tenant_a", "mail").contact_adapter_id() == "builtin"

    @pytest.mark.parametrize(
        ("routes", "expected"),
        [
            ([("tenant_a", "tenant_mail", "mail"), ("tenant_a", "tenant_all", "")], "tenant_mail"),
            ([("tenant_a", "tenant_all", ""), ("default", "default_mail", "mail")], "tenant_all"),
            ([("default", "default_mail", "mail"), ("default", "default_all", "")], "default_mail"),
            ([("default", "default_all", ""), ("tenant_a", "other_channel", "sms")], "default_all"),
        ],
    )
    def test_resolves_from_most_specific_route(self, routes, expected, settings):
        settings.DEFAULT_ADAPTER_ID = "builtin"
        for tenant_id, adapter_id, channel_type in routes:
            self._contact_route(tenant_id, adapter_id, channel_type)

        assert AdapterRouter("tenant_a", "mail").contact_adapter_id() == expected

    def test_contact_route_does_not_affect_user_routes(self, settings):
        settings.DEFAULT_ADAPTER_ID = "builtin"
        self._contact_route("tenant_a", "tof")

        assert AdapterRouter("tenant_a", "mail").user_adapter_id(1) == "builtin"
