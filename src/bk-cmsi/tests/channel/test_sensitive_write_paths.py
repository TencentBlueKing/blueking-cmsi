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
from django.contrib.admin.sites import AdminSite
from django.core.management import call_command

from bkcmsi.apps.channel.admin import TenantChannelAdmin
from bkcmsi.apps.channel.constants import SENSITIVE_MASK
from bkcmsi.apps.channel.models import TenantChannel, TenantChannelSensitiveInfo

pytestmark = pytest.mark.django_db


class TestObjectsCreate:
    def test_create_with_settings_encrypts(self, mail_channel_type, db):
        channel = TenantChannel.objects.create(
            tenant_id="t1", channel_type=mail_channel_type, settings={"smtp_pwd": "s3cret"}
        )

        channel.refresh_from_db()
        assert channel.settings["smtp_pwd"] == SENSITIVE_MASK
        assert TenantChannelSensitiveInfo.objects.get(channel=channel, key="smtp_pwd").value == "s3cret"

    def test_create_without_settings_still_works(self, mail_channel_type, db):
        channel = TenantChannel.objects.create(tenant_id="t2", channel_type=mail_channel_type, settings={})

        assert channel.settings == {}

    def test_get_or_create_encrypts(self, mail_channel_type, db):
        channel, created = TenantChannel.objects.get_or_create(
            tenant_id="t3",
            channel_type=mail_channel_type,
            defaults={"settings": {"smtp_pwd": "s3cret"}},
        )

        assert created is True
        channel.refresh_from_db()
        assert channel.settings["smtp_pwd"] == SENSITIVE_MASK

    def test_manager_lookup_still_works(self, mail_channel_type, db):
        found = TenantChannel.objects.get_tenant_or_default_channel("unknown-tenant", "mail")
        assert found is not None
        assert found.tenant_id == "default"


class TestConfigureChannelCommand:
    def test_command_encrypts_settings(self, mail_channel_type, db):
        call_command(
            "configure_channel",
            "t4",
            "--config",
            '{"channel_type": "mail", "settings": {"smtp_host": "h", "smtp_pwd": "s3cret"}}',
        )

        channel = TenantChannel.objects.get(tenant_id="t4", channel_type=mail_channel_type)
        assert channel.settings["smtp_pwd"] == SENSITIVE_MASK
        assert channel.settings["smtp_host"] == "h"
        assert channel.get_settings()["smtp_pwd"] == "s3cret"

    def test_command_preserves_other_fields(self, mail_channel_type, db):
        """回归：set_settings 只落 settings 列，enabled/custom_channel_url 不能被丢弃"""
        call_command(
            "configure_channel",
            "t5",
            "--config",
            '{"channel_type": "mail", "enabled": false, "custom_channel_url": "http://x/send",'
            ' "settings": {"smtp_pwd": "s3cret"}}',
        )

        channel = TenantChannel.objects.get(tenant_id="t5", channel_type=mail_channel_type)
        assert channel.enabled is False
        assert channel.custom_channel_url == "http://x/send"
        assert channel.settings["smtp_pwd"] == SENSITIVE_MASK

    def test_command_update_existing(self, mail_channel_type, db):
        TenantChannel.objects.create(tenant_id="t6", channel_type=mail_channel_type, settings={"smtp_pwd": "old"})

        call_command(
            "configure_channel",
            "t6",
            "--config",
            '{"channel_type": "mail", "settings": {"smtp_pwd": "new"}}',
        )

        channel = TenantChannel.objects.get(tenant_id="t6", channel_type=mail_channel_type)
        assert channel.get_settings()["smtp_pwd"] == "new"


class TestAdminSaveModel:
    def test_admin_save_encrypts(self, mail_channel_type, db, rf):
        admin = TenantChannelAdmin(TenantChannel, AdminSite())
        obj = TenantChannel(tenant_id="t7", channel_type=mail_channel_type, settings={"smtp_pwd": "s3cret"})

        admin.save_model(rf.post("/"), obj, form=None, change=False)

        obj.refresh_from_db()
        assert obj.settings["smtp_pwd"] == SENSITIVE_MASK
        assert TenantChannelSensitiveInfo.objects.get(channel=obj, key="smtp_pwd").value == "s3cret"

    def test_admin_form_prefills_mask(self, mail_channel_type, db, rf, admin_user):
        channel = TenantChannel.objects.create(
            tenant_id="t8", channel_type=mail_channel_type, settings={"smtp_pwd": "s3cret"}
        )
        request = rf.get("/")
        request.user = admin_user

        fresh = TenantChannel.objects.get(pk=channel.pk)
        form_cls = TenantChannelAdmin(TenantChannel, AdminSite()).get_form(request, fresh)
        form = form_cls(instance=fresh)
        assert form.initial["settings"]["smtp_pwd"] == SENSITIVE_MASK


class TestKnownGapRegression:
    def test_direct_assignment_does_not_encrypt(self, mail_channel_type, db):
        """守护已知敞口：手写 channel.settings = {...}; save() 会绕过 set_settings()。

        本用例断言当前行为，一旦有人在 save() 中加入隐式加密或引入其他兜底，
        此处会提示行为已变更，需同步更新设计文档。
        """
        channel = TenantChannel.objects.create(tenant_id="gap1", channel_type=mail_channel_type, settings={})

        channel.settings = {"smtp_pwd": "leaked"}
        channel.save(update_fields=["settings"])

        channel.refresh_from_db()
        assert channel.settings["smtp_pwd"] == "leaked"
        assert not TenantChannelSensitiveInfo.objects.filter(channel=channel).exists()
