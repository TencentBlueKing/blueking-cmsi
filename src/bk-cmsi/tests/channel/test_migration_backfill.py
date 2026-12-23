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

from importlib import import_module

import pytest
from django.apps import apps

from bkcmsi.apps.channel.constants import SENSITIVE_MASK
from bkcmsi.apps.channel.models import TenantChannel, TenantChannelSensitiveInfo

pytestmark = pytest.mark.django_db

# 迁移模块名以数字开头，无法用 import 语句直接引用
migration = import_module("bkcmsi.apps.channel.migrations.0012_backfill_sensitive_settings")


def make_legacy_channel(channel_type, tenant_id, settings) -> TenantChannel:
    """构造一条「存量」渠道：settings 里是未加密的明文，敏感表为空"""
    channel = TenantChannel.objects.create(tenant_id=tenant_id, channel_type=channel_type, settings={})
    TenantChannel.objects.filter(pk=channel.pk).update(settings=settings)
    return TenantChannel.objects.get(pk=channel.pk)


def run_backfill():
    migration.backfill_sensitive_infos(apps, None)


def run_reverse():
    migration.restore_plaintext_settings(apps, None)


class TestBackfill:
    def test_plaintext_moved_into_sensitive_table(self, mail_channel_type):
        channel = make_legacy_channel(
            mail_channel_type, "legacy1", {"smtp_host": "smtp.example.com", "smtp_pwd": "s3cret"}
        )

        run_backfill()

        channel.refresh_from_db()
        assert channel.settings == {"smtp_host": "smtp.example.com", "smtp_pwd": SENSITIVE_MASK}
        assert TenantChannelSensitiveInfo.objects.get(channel=channel, key="smtp_pwd").value == "s3cret"
        assert TenantChannel.objects.get(pk=channel.pk).get_settings()["smtp_pwd"] == "s3cret"

    def test_multiple_fields_and_channels(self, mail_channel_type, weixin_channel_type):
        mail = make_legacy_channel(mail_channel_type, "legacy2", {"smtp_pwd": "mail-pwd"})
        weixin = make_legacy_channel(
            weixin_channel_type,
            "legacy2",
            {"corp_id": "corp", "corp_secret": "cs", "wx_secret": "ws", "wx_token": "wt"},
        )

        run_backfill()

        assert TenantChannelSensitiveInfo.objects.filter(channel=mail).count() == 1
        assert set(TenantChannelSensitiveInfo.objects.filter(channel=weixin).values_list("key", flat=True)) == {
            "corp_secret",
            "wx_secret",
            "wx_token",
        }
        weixin.refresh_from_db()
        assert weixin.settings["corp_id"] == "corp"

    def test_is_idempotent(self, mail_channel_type):
        channel = make_legacy_channel(mail_channel_type, "legacy3", {"smtp_pwd": "s3cret"})

        run_backfill()
        run_backfill()

        assert TenantChannelSensitiveInfo.objects.filter(channel=channel).count() == 1
        assert TenantChannelSensitiveInfo.objects.get(channel=channel, key="smtp_pwd").value == "s3cret"

    def test_already_masked_channel_untouched(self, mail_channel_type):
        """已经走过 set_settings() 的渠道再跑迁移，掩码不能被当成真实凭证写入"""
        channel = TenantChannel.objects.create(tenant_id="legacy4", channel_type=mail_channel_type, settings={})
        channel.set_settings({"smtp_pwd": "s3cret"})

        run_backfill()

        assert TenantChannelSensitiveInfo.objects.get(channel=channel, key="smtp_pwd").value == "s3cret"

    def test_empty_value_skipped(self, mail_channel_type):
        channel = make_legacy_channel(mail_channel_type, "legacy5", {"smtp_host": "h", "smtp_pwd": ""})

        run_backfill()

        assert not TenantChannelSensitiveInfo.objects.filter(channel=channel).exists()
        channel.refresh_from_db()
        assert channel.settings["smtp_pwd"] == ""

    def test_non_sensitive_channel_untouched(self, mail_channel_type):
        channel = make_legacy_channel(mail_channel_type, "legacy6", {"smtp_host": "smtp.example.com"})

        run_backfill()

        assert not TenantChannelSensitiveInfo.objects.filter(channel=channel).exists()
        channel.refresh_from_db()
        assert channel.settings == {"smtp_host": "smtp.example.com"}


class TestReverse:
    def test_restores_plaintext_and_clears_table(self, mail_channel_type):
        channel = make_legacy_channel(
            mail_channel_type, "legacy7", {"smtp_host": "smtp.example.com", "smtp_pwd": "s3cret"}
        )
        run_backfill()

        run_reverse()

        channel.refresh_from_db()
        assert channel.settings == {"smtp_host": "smtp.example.com", "smtp_pwd": "s3cret"}
        assert not TenantChannelSensitiveInfo.objects.exists()

    def test_restores_value_left_empty_by_non_overriding_write(self, mail_channel_type):
        """传空值表示「不覆盖」，主表会留下空串而敏感表仍有真实值，回滚时同样要还原"""
        channel = TenantChannel.objects.create(tenant_id="legacy9", channel_type=mail_channel_type, settings={})
        channel.set_settings({"smtp_pwd": "s3cret"})
        channel.set_settings({"smtp_pwd": ""})

        run_reverse()

        channel.refresh_from_db()
        assert channel.settings["smtp_pwd"] == "s3cret"

    def test_round_trip_is_lossless(self, weixin_channel_type):
        original = {"corp_id": "corp", "corp_secret": "cs", "wx_secret": "ws", "wx_token": "wt"}
        channel = make_legacy_channel(weixin_channel_type, "legacy8", original)

        run_backfill()
        run_reverse()

        channel.refresh_from_db()
        assert channel.settings == original
