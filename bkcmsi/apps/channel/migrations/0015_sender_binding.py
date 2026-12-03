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

from django.db import migrations, models


def drop_non_rtx_bindings(apps, schema_editor):
    """回滚前只能保留企业微信的绑定，否则恢复 (tenant_id, app_code) 唯一约束会冲突"""
    SenderBinding = apps.get_model("channel", "SenderBinding")
    SenderBinding.objects.exclude(channel_type="rtx").delete()


class Migration(migrations.Migration):
    dependencies = [
        ("channel", "0014_adapter_route"),
    ]

    operations = [
        migrations.RemoveConstraint(model_name="rtxsenderbinding", name="unique_rtx_sender_binding"),
        migrations.RemoveIndex(model_name="rtxsenderbinding", name="rtx_sender_lookup_idx"),
        migrations.RenameModel(old_name="RtxSenderBinding", new_name="SenderBinding"),
        migrations.AlterModelOptions(
            name="senderbinding",
            options={"verbose_name": "发送方绑定", "verbose_name_plural": "发送方绑定"},
        ),
        # 已有绑定均为企业微信
        migrations.AddField(
            model_name="senderbinding",
            name="channel_type",
            field=models.CharField(
                choices=[("mail", "邮件"), ("sms", "短信"), ("voice", "语音"), ("weixin", "微信"), ("rtx", "企业微信")],
                default="rtx",
                max_length=32,
                verbose_name="渠道类型",
            ),
            preserve_default=False,
        ),
        migrations.RunPython(migrations.RunPython.noop, drop_non_rtx_bindings),
        migrations.AlterField(
            model_name="senderbinding",
            name="sender_type",
            field=models.CharField(
                blank=True,
                default="",
                help_text="取值由渠道的 adapter 约定，如企业微信的 app / robot",
                max_length=16,
                verbose_name="发送方类型",
            ),
        ),
        migrations.AddIndex(
            model_name="senderbinding",
            index=models.Index(fields=["tenant_id", "app_code", "channel_type", "enabled"], name="sender_lookup_idx"),
        ),
        migrations.AddConstraint(
            model_name="senderbinding",
            constraint=models.UniqueConstraint(
                fields=("tenant_id", "app_code", "channel_type"), name="unique_sender_binding"
            ),
        ),
    ]
