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

import blue_krill.models.fields
from django.db import migrations


def clear_cached_tokens(apps, schema_editor):
    """公众号 AccessToken 是短期缓存，清空后由下次调用重新获取"""
    WeixinMpAccessToken = apps.get_model("weixin", "WeixinMpAccessToken")
    WeixinMpAccessToken.objects.using(schema_editor.connection.alias).all().delete()


class Migration(migrations.Migration):
    dependencies = [
        ("weixin", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(clear_cached_tokens, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="weixinmpaccesstoken",
            name="access_token",
            field=blue_krill.models.fields.EncryptField(verbose_name="凭证"),
        ),
        migrations.RunPython(migrations.RunPython.noop, clear_cached_tokens),
    ]
