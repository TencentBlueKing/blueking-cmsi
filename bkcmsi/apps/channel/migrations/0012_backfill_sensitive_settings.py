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

from django.db import migrations

from bkcmsi.apps.channel.constants import SENSITIVE_MASK

# 冻结迁移编写时各渠道的敏感字段声明。
# 不从 bkcmsi.apps.channel.data_models 导入，避免后续调整字段清单改变历史迁移的行为。
SENSITIVE_FIELDS_BY_CHANNEL_TYPE = {
    "mail": ["smtp_pwd"],
    "sms": ["qcloud_app_key"],
    "voice": ["qcloud_app_key"],
    "weixin": ["wx_secret", "wx_token", "corp_secret"],
    "rtx": [],
}


def backfill_sensitive_infos(apps, schema_editor):
    """把主表 settings 中的明文凭证摘出、加密存入敏感表，主表原位写掩码"""
    TenantChannel = apps.get_model("channel", "TenantChannel")
    TenantChannelSensitiveInfo = apps.get_model("channel", "TenantChannelSensitiveInfo")

    for channel in TenantChannel.objects.select_related("channel_type").iterator():
        settings = dict(channel.settings or {})
        changed = False

        for key in SENSITIVE_FIELDS_BY_CHANNEL_TYPE.get(channel.channel_type.type, []):
            value = settings.get(key)
            # 已是掩码说明该字段已迁移过，空值无需存储；两者都跳过以保证幂等
            if not value or value == SENSITIVE_MASK:
                continue

            TenantChannelSensitiveInfo.objects.update_or_create(channel=channel, key=key, defaults={"value": value})
            settings[key] = SENSITIVE_MASK
            changed = True

        if changed:
            channel.settings = settings
            channel.save(update_fields=["settings"])


def restore_plaintext_settings(apps, schema_editor):
    """回滚用：把密文解密写回主表 settings，使旧版本代码仍能直接读到凭证"""
    TenantChannel = apps.get_model("channel", "TenantChannel")
    TenantChannelSensitiveInfo = apps.get_model("channel", "TenantChannelSensitiveInfo")

    for channel in TenantChannel.objects.prefetch_related("sensitive_infos").iterator(chunk_size=100):
        settings = dict(channel.settings or {})
        changed = False

        # 判定条件与 TenantChannel.get_settings() 保持一致：主表有这个 key 就还原。
        # 不能只认掩码——「传空值表示不覆盖」的写入路径会让主表留下空串而敏感表仍有真实值。
        for info in channel.sensitive_infos.all():
            if info.key not in settings:
                continue
            settings[info.key] = info.value
            changed = True

        if changed:
            channel.settings = settings
            channel.save(update_fields=["settings"])

    TenantChannelSensitiveInfo.objects.all().delete()


class Migration(migrations.Migration):
    dependencies = [
        ("channel", "0011_tenantchannelsensitiveinfo"),
    ]

    operations = [
        migrations.RunPython(backfill_sensitive_infos, restore_plaintext_settings),
    ]
