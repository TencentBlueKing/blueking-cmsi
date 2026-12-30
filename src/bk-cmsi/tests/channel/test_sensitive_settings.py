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

import time

import pytest
from django.db import connection

from bkcmsi.apps.channel.constants import SENSITIVE_MASK
from bkcmsi.apps.channel.models import TenantChannel, TenantChannelSensitiveInfo

pytestmark = pytest.mark.django_db


@pytest.fixture
def channel(mail_channel_type, db):
    return TenantChannel.objects.create(tenant_id="t1", channel_type=mail_channel_type, settings={})


def read_raw_value(info_id: int) -> str:
    """绕过 EncryptField 的自动解密，直接读库内原始值"""
    with connection.cursor() as cur:
        cur.execute("SELECT value FROM channel_tenantchannelsensitiveinfo WHERE id = %s", [info_id])
        return cur.fetchone()[0]


class TestSetSettings:
    def test_sensitive_field_masked_in_main_table(self, channel):
        channel.set_settings({"smtp_host": "smtp.example.com", "smtp_port": 25, "smtp_pwd": "s3cret"})

        channel.refresh_from_db()
        assert channel.settings["smtp_pwd"] == SENSITIVE_MASK
        assert channel.settings["smtp_host"] == "smtp.example.com"
        assert channel.settings["smtp_port"] == 25

    def test_sensitive_value_stored_encrypted(self, channel):
        channel.set_settings({"smtp_pwd": "s3cret"})

        info = TenantChannelSensitiveInfo.objects.get(channel=channel, key="smtp_pwd")
        assert info.value == "s3cret"
        assert read_raw_value(info.id) != "s3cret"

    def test_non_sensitive_field_not_stored(self, channel):
        channel.set_settings({"smtp_host": "smtp.example.com"})

        assert not TenantChannelSensitiveInfo.objects.filter(channel=channel, key="smtp_host").exists()

    def test_does_not_mutate_input_dict(self, channel):
        raw = {"smtp_pwd": "s3cret"}
        channel.set_settings(raw)

        assert raw == {"smtp_pwd": "s3cret"}

    def test_empty_value_skipped(self, channel):
        channel.set_settings({"smtp_pwd": ""})

        assert not TenantChannelSensitiveInfo.objects.filter(channel=channel).exists()
        assert channel.settings["smtp_pwd"] == ""

    def test_empty_value_means_no_override(self, channel):
        """空值与掩码同义：都表示「本次不覆盖」，已有凭证继续生效"""
        channel.set_settings({"smtp_pwd": "s3cret"})
        channel.set_settings({"smtp_pwd": ""})

        assert TenantChannel.objects.get(pk=channel.pk).get_settings()["smtp_pwd"] == "s3cret"

    def test_mask_input_preserves_existing_value(self, channel):
        channel.set_settings({"smtp_pwd": "s3cret"})
        channel.set_settings({"smtp_pwd": SENSITIVE_MASK})

        info = TenantChannelSensitiveInfo.objects.get(channel=channel, key="smtp_pwd")
        assert info.value == "s3cret"

    def test_repeated_set_is_stable(self, channel):
        channel.set_settings({"smtp_pwd": "s3cret"})
        channel.set_settings({"smtp_pwd": "s3cret"})

        assert TenantChannelSensitiveInfo.objects.filter(channel=channel, key="smtp_pwd").count() == 1
        assert TenantChannel.objects.get(pk=channel.pk).get_settings()["smtp_pwd"] == "s3cret"

    def test_value_update(self, channel):
        channel.set_settings({"smtp_pwd": "old"})
        channel.set_settings({"smtp_pwd": "new"})

        info = TenantChannelSensitiveInfo.objects.get(channel=channel, key="smtp_pwd")
        assert info.value == "new"

    def test_multiple_sensitive_fields(self, weixin_channel_type, db):
        ch = TenantChannel.objects.create(tenant_id="t2", channel_type=weixin_channel_type, settings={})
        ch.set_settings(
            {
                "corp_id": "corp",
                "corp_secret": "cs",
                "wx_secret": "ws",
                "agent_id": "1",
                "default_sender": "robot-webhook-key",
                "default_sender_type": "robot",
            }
        )

        ch.refresh_from_db()
        assert ch.settings["corp_secret"] == SENSITIVE_MASK
        assert ch.settings["wx_secret"] == SENSITIVE_MASK
        assert ch.settings["default_sender"] == SENSITIVE_MASK
        assert ch.settings["default_sender_type"] == "robot"
        assert ch.settings["corp_id"] == "corp"
        assert ch.settings["agent_id"] == "1"

        fresh = TenantChannel.objects.get(pk=ch.pk)
        assert fresh.get_settings()["default_sender"] == "robot-webhook-key"


class TestGetSettings:
    def test_returns_plaintext(self, channel):
        channel.set_settings({"smtp_host": "smtp.example.com", "smtp_pwd": "s3cret"})

        fresh = TenantChannel.objects.get(pk=channel.pk)
        assert fresh.get_settings() == {"smtp_host": "smtp.example.com", "smtp_pwd": "s3cret"}

    def test_main_table_is_masked_before_call(self, channel):
        channel.set_settings({"smtp_pwd": "s3cret"})

        fresh = TenantChannel.objects.get(pk=channel.pk)
        assert fresh.settings["smtp_pwd"] == SENSITIVE_MASK

    def test_returns_copy_and_keeps_instance_masked(self, channel):
        channel.set_settings({"smtp_pwd": "s3cret"})

        fresh = TenantChannel.objects.get(pk=channel.pk)
        returned = fresh.get_settings()
        assert returned["smtp_pwd"] == "s3cret"
        assert fresh.settings["smtp_pwd"] == SENSITIVE_MASK

        fresh.save()
        fresh.refresh_from_db()
        assert fresh.settings["smtp_pwd"] == SENSITIVE_MASK

    def test_orphan_key_skipped(self, channel):
        """主表已无该键时不 merge，避免白名单缩小后写回失效字段"""
        channel.set_settings({"smtp_pwd": "s3cret"})
        channel.settings = {"smtp_host": "smtp.example.com"}
        channel.save(update_fields=["settings"])

        fresh = TenantChannel.objects.get(pk=channel.pk)
        assert fresh.get_settings() == {"smtp_host": "smtp.example.com"}

    def test_no_sensitive_info(self, channel):
        channel.set_settings({"smtp_host": "smtp.example.com"})

        fresh = TenantChannel.objects.get(pk=channel.pk)
        assert fresh.get_settings() == {"smtp_host": "smtp.example.com"}


class TestCascadeDelete:
    def test_sensitive_info_deleted_with_channel(self, channel):
        channel.set_settings({"smtp_pwd": "s3cret"})
        channel_id = channel.id

        channel.delete()

        assert not TenantChannelSensitiveInfo.objects.filter(channel_id=channel_id).exists()


class TestPerformance:
    def test_get_settings_within_budget(self, channel):
        """AC-P01：get_settings() 端到端 ≤5ms（含一次 sensitive_infos 查询）"""
        channel.set_settings({"smtp_host": "smtp.example.com", "smtp_pwd": "s3cret"})

        fresh = TenantChannel.objects.get(pk=channel.pk)
        start = time.perf_counter()
        fresh.get_settings()
        elapsed_ms = (time.perf_counter() - start) * 1000

        assert elapsed_ms <= 5, f"get_settings took {elapsed_ms:.2f}ms, budget is 5ms"

    def test_get_settings_issues_single_query(self, channel, django_assert_num_queries):
        channel.set_settings({"smtp_pwd": "s3cret"})

        fresh = TenantChannel.objects.get(pk=channel.pk)
        with django_assert_num_queries(1):
            fresh.get_settings()
