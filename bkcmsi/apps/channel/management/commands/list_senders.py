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

from bkcmsi.apps.channel.constants import ChannelTypeEnum
from bkcmsi.apps.channel.models import SenderBinding


class Command(BaseCommand):
    help = "List sender bindings, optionally filtered by exact tenant, application code or channel type."

    def add_arguments(self, parser):
        parser.add_argument("--tenant", help="Exact tenant ID")
        parser.add_argument("--app-code", help="Exact calling application code")
        parser.add_argument("--channel-type", choices=ChannelTypeEnum.get_values(), help="Channel type")

    def handle(self, *args, **options):
        bindings = SenderBinding.objects.all()

        if tenant := options.get("tenant"):
            bindings = bindings.filter(tenant_id=tenant)
        if app_code := options.get("app_code"):
            bindings = bindings.filter(app_code=app_code)
        if channel_type := options.get("channel_type"):
            bindings = bindings.filter(channel_type=channel_type)

        result = [
            {
                "tenant_id": binding.tenant_id,
                "app_code": binding.app_code,
                "channel_type": binding.channel_type,
                "sender": binding.sender,
                "sender_type": binding.sender_type,
                "enabled": binding.enabled,
                "remark": binding.remark,
            }
            for binding in bindings.order_by("tenant_id", "app_code", "channel_type")
        ]
        self.stdout.write(json.dumps(result, indent=2, ensure_ascii=False))
