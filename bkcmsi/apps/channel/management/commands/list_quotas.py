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

import json

from django.core.management import BaseCommand

from bkcmsi.apps.channel.models import Quota


class Command(BaseCommand):
    help = "List quota rules, optionally filtered by tenant or channel type."

    def add_arguments(self, parser):
        parser.add_argument("--tenant", help="Exact tenant ID")
        parser.add_argument("--channel", help="Exact channel type")

    def handle(self, *args, **options):
        quotas = Quota.objects.all()
        tenant = options.get("tenant")
        channel = options.get("channel")
        if tenant:
            quotas = quotas.filter(tenant_id=tenant)
        if channel:
            quotas = quotas.filter(channel_type=channel)

        result = [
            {
                "scope": quota.scope,
                "tenant_id": quota.tenant_id,
                "app_code": quota.app_code,
                "channel_type": quota.channel_type,
                "window": quota.window,
                "limit_value": quota.limit_value,
                "enabled": quota.enabled,
                "remark": quota.remark,
            }
            for quota in quotas.order_by("tenant_id", "channel_type", "window")
        ]
        self.stdout.write(json.dumps(result, indent=2, ensure_ascii=False))
