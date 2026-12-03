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

from django.conf import settings
from django.db import migrations

from bkcmsi.common.constants import DEFAULT_CHANNEL_TENANT_ID


def forwards_func(apps, schema_editor):
    ChannelType = apps.get_model("channel", "ChannelType")
    TenantChannel = apps.get_model("channel", "TenantChannel")

    rtx_channel_type, _ = ChannelType.objects.get_or_create(
        type="rtx", defaults={"name": "企业微信"}
    )
    default_channel_settings = settings.DEFAULT_CHANNEL_SETTINGS

    # rtx
    rtx_settings = default_channel_settings["rtx"]
    rtx_custom_channel_url = rtx_settings.get("custom_channel_url")
    TenantChannel.objects.get_or_create(
        tenant_id=DEFAULT_CHANNEL_TENANT_ID,
        channel_type=rtx_channel_type,
        custom_channel_url=rtx_custom_channel_url,
        settings=default_channel_settings["rtx"],
        enabled=True,
    )


class Migration(migrations.Migration):
    dependencies = [
        ("channel", "0006_add_use_contact_info_to_datasourceroute"),
    ]

    operations = [
        migrations.RunPython(forwards_func),
    ]
