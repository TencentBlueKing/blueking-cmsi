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

import json

import pytest
from django.core.management import call_command

from bkcmsi.apps.channel.constants import QuotaScopeEnum, QuotaWindowEnum
from bkcmsi.apps.channel.models import Quota

pytestmark = pytest.mark.django_db


def test_list_quotas_filters_by_tenant_and_channel(capsys):
    Quota.objects.create(
        tenant_id="acme",
        channel_type="sms",
        window=QuotaWindowEnum.DAY,
        limit_value=10,
    )
    Quota.objects.create(
        tenant_id="acme",
        channel_type="mail",
        app_code="bk-monitor",
        window=QuotaWindowEnum.MONTH,
        limit_value=100,
    )
    Quota.objects.create(
        tenant_id="other",
        channel_type="sms",
        window=QuotaWindowEnum.DAY,
        limit_value=1,
    )

    call_command("list_quotas", tenant="acme", channel="sms")
    payload = json.loads(capsys.readouterr().out)

    assert len(payload) == 1
    assert payload[0]["tenant_id"] == "acme"
    assert payload[0]["channel_type"] == "sms"
    assert payload[0]["limit_value"] == 10
    assert payload[0]["scope"] == QuotaScopeEnum.TENANT_CHANNEL
