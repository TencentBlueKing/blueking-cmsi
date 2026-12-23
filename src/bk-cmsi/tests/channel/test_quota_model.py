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
from django.core.exceptions import ValidationError
from django.db.utils import IntegrityError

from bkcmsi.apps.channel.constants import QuotaScopeEnum, QuotaWindowEnum
from bkcmsi.apps.channel.models import Quota

pytestmark = pytest.mark.django_db


def _quota(**kwargs):
    defaults = {
        "tenant_id": "acme",
        "channel_type": "sms",
        "window": QuotaWindowEnum.DAY,
        "limit_value": 100,
    }
    defaults.update(kwargs)
    return Quota(**defaults)


class TestQuotaScope:
    def test_scope_is_tenant_channel_without_app_code(self):
        quota = _quota()
        quota.full_clean()
        quota.save()

        assert quota.app_code == ""
        assert quota.scope == QuotaScopeEnum.TENANT_CHANNEL

    def test_scope_is_tenant_app_channel_with_app_code(self):
        quota = _quota(app_code="bk-monitor")
        quota.full_clean()
        quota.save()

        saved = Quota.objects.get()
        assert saved.app_code == "bk-monitor"
        assert saved.scope == QuotaScopeEnum.TENANT_APP_CHANNEL


class TestQuotaUniqueness:
    def test_same_tenant_channel_window_is_unique(self):
        _quota().save()

        with pytest.raises(IntegrityError):
            _quota().save()

    def test_same_tenant_app_channel_window_is_unique(self):
        _quota(app_code="bk-monitor").save()

        with pytest.raises(IntegrityError):
            _quota(app_code="bk-monitor").save()

    def test_different_windows_can_coexist(self):
        _quota(window=QuotaWindowEnum.DAY).save()
        _quota(window=QuotaWindowEnum.MONTH).save()

        assert Quota.objects.count() == 2

    def test_tenant_and_app_scopes_can_coexist(self):
        _quota().save()
        _quota(app_code="bk-monitor").save()

        assert Quota.objects.count() == 2


class TestQuotaLimit:
    def test_limit_must_be_positive(self):
        quota = _quota(limit_value=0)

        with pytest.raises(ValidationError):
            quota.full_clean()
