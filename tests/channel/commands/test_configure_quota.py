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

from bkcmsi.apps.channel.constants import QuotaScopeEnum, QuotaWindowEnum
from bkcmsi.apps.channel.models import Quota

pytestmark = pytest.mark.django_db


def test_configure_quota_creates_tenant_channel_rule():
    call_command(
        "configure_quota",
        tenant="acme",
        channel="sms",
        window="day",
        limit=200,
        remark="sms daily",
    )

    quota = Quota.objects.get()
    assert quota.scope == QuotaScopeEnum.TENANT_CHANNEL
    assert quota.tenant_id == "acme"
    assert quota.channel_type == "sms"
    assert quota.window == QuotaWindowEnum.DAY
    assert quota.limit_value == 200
    assert quota.enabled is True
    assert quota.app_code == ""
    assert quota.remark == "sms daily"


def test_configure_quota_creates_and_updates_app_scope():
    call_command("configure_quota", tenant="acme", app_code="bk-monitor", channel="sms", window="day", limit=50)
    call_command("configure_quota", tenant="acme", app_code="bk-monitor", channel="sms", window="day", limit=80)

    quota = Quota.objects.get()
    assert quota.scope == QuotaScopeEnum.TENANT_APP_CHANNEL
    assert quota.app_code == "bk-monitor"
    assert quota.limit_value == 80


def test_configure_quota_can_disable_existing_rule():
    call_command("configure_quota", tenant="acme", channel="sms", window="month", limit=1000)
    call_command("configure_quota", tenant="acme", channel="sms", window="month", disable=True)

    assert Quota.objects.get().enabled is False


def test_configure_quota_can_delete_existing_rule():
    call_command("configure_quota", tenant="acme", channel="sms", window="day", limit=10)
    call_command("configure_quota", tenant="acme", channel="sms", window="day", delete=True)

    assert not Quota.objects.exists()


def test_configure_quota_rejects_unknown_channel():
    with pytest.raises(CommandError, match="channel"):
        call_command("configure_quota", tenant="acme", channel="fax", window="day", limit=10)


def test_configure_quota_rejects_wildcard_tenant():
    with pytest.raises(CommandError):
        call_command("configure_quota", tenant="*", channel="sms", window="day", limit=10)


def test_configure_quota_requires_limit_when_creating():
    with pytest.raises(CommandError, match="limit"):
        call_command("configure_quota", tenant="acme", channel="sms", window="day")
