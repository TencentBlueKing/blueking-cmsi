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

import django.utils.timezone
from django.db import migrations, models


def move_contact_info_routes_to_tof_external(apps, schema_editor):
    """按联系方式投递由 tof_external 适配器负责，不再由路由上的开关决定"""
    AdapterRoute = apps.get_model("channel", "AdapterRoute")
    AdapterRoute.objects.filter(adapter_id="tof", use_contact_info=True).update(adapter_id="tof_external")


def move_tof_external_routes_back(apps, schema_editor):
    AdapterRoute = apps.get_model("channel", "AdapterRoute")
    AdapterRoute.objects.filter(adapter_id="tof_external").update(adapter_id="tof", use_contact_info=True)


class Migration(migrations.Migration):
    dependencies = [
        ("channel", "0013_quota"),
    ]

    operations = [
        migrations.RenameModel(old_name="DataSourceRoute", new_name="AdapterRoute"),
        migrations.RemoveConstraint(model_name="adapterroute", name="unique_tenant_datasource_route"),
        migrations.AlterModelOptions(
            name="adapterroute",
            options={"verbose_name": "发送路由", "verbose_name_plural": "发送路由"},
        ),
        migrations.AddField(
            model_name="adapterroute",
            name="channel_type",
            field=models.CharField(
                blank=True,
                choices=[("mail", "邮件"), ("sms", "短信"), ("voice", "语音"), ("weixin", "微信"), ("rtx", "企业微信")],
                default="",
                help_text="为空表示对所有渠道生效",
                max_length=32,
                verbose_name="渠道类型",
            ),
        ),
        migrations.AddField(
            model_name="adapterroute",
            name="recipient_type",
            field=models.CharField(
                choices=[
                    ("user", "蓝鲸用户（receiver__username）"),
                    ("contact", "直传联系方式（receiver）"),
                ],
                default="user",
                max_length=16,
                verbose_name="收件人类型",
            ),
        ),
        migrations.AlterField(
            model_name="adapterroute",
            name="data_source_id",
            field=models.IntegerField(default=0, help_text="仅收件人类型为蓝鲸用户时有效", verbose_name="数据源 ID"),
        ),
        migrations.RunPython(move_contact_info_routes_to_tof_external, move_tof_external_routes_back),
        migrations.RemoveField(model_name="adapterroute", name="use_contact_info"),
        migrations.AddField(
            model_name="adapterroute",
            name="created_at",
            field=models.DateTimeField(auto_now_add=True, default=django.utils.timezone.now),
            preserve_default=False,
        ),
        migrations.AddField(
            model_name="adapterroute",
            name="updated_at",
            field=models.DateTimeField(auto_now=True),
        ),
        migrations.AddConstraint(
            model_name="adapterroute",
            constraint=models.UniqueConstraint(
                fields=("tenant_id", "channel_type", "recipient_type", "data_source_id"),
                name="unique_adapter_route",
            ),
        ),
    ]
