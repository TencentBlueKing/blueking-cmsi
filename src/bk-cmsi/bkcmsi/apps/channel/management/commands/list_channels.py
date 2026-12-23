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
from django.db.models import Q

from bkcmsi.apps.channel.models import TenantChannel


class Command(BaseCommand):
    help = "Query channel configurations, filter by tenant ID and channel type"

    def add_arguments(self, parser):
        parser.add_argument("--tenant", type=str, required=True, help="Tenant ID")
        parser.add_argument("--channel_type", type=str, help="Channel type: weixin/sms/voice/mail")

    def handle(self, *args, **options):
        filters = Q(tenant_id=options.get("tenant"))
        if options.get("channel_type"):
            filters &= Q(channel_type__type=options.get("channel_type"))

        channels = TenantChannel.objects.filter(filters).select_related("channel_type")

        if not channels.exists():
            raise ValueError("No matching channel configuration found")

        result = []
        for channel in channels:
            channel_data = {
                "tenant_id": channel.tenant_id,
                "channel_type": channel.channel_type.type,
                "enabled": channel.enabled,
                "custom_channel_url": channel.custom_channel_url,
                "settings": channel.get_settings(),
            }
            result.append(channel_data)

        self.stdout.write(json.dumps(result, indent=2, ensure_ascii=False))
