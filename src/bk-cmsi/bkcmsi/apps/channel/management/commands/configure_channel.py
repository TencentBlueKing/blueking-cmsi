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

from django.core.exceptions import ValidationError
from django.core.management import BaseCommand

from bkcmsi.apps.channel.models import ChannelType


class Command(BaseCommand):
    help = "Configure channel for the specified tenant."

    def add_arguments(self, parser):
        parser.add_argument("tenant_id", type=str, help="tenant ID")
        parser.add_argument("--config", type=str, required=True, help="channel config json")

    def handle(self, *args, **options):
        tenant_id = options["tenant_id"]

        try:
            config = json.loads(options["config"])
        except json.JSONDecodeError:
            raise ValidationError("Invalid JSON format for configuration")

        if "channel_type" not in config:
            raise ValidationError("Missing required field: channel_type")

        try:
            channel_type = ChannelType.objects.get(type=config["channel_type"])
        except ChannelType.DoesNotExist:
            raise ValidationError(f"Invalid channel type: {config['channel_type']}")

        tenant_channel, _ = channel_type.tenantchannel_set.get_or_create(
            tenant_id=tenant_id,
            channel_type=channel_type,
            defaults={
                "settings": {},
                "enabled": config.get("enabled", True),
                "custom_channel_url": config.get("custom_channel_url", ""),
            },
        )

        # Update channel configuration
        tenant_channel.custom_channel_url = config.get("custom_channel_url", "")
        tenant_channel.enabled = config.get("enabled", True)
        tenant_channel.save(update_fields=["custom_channel_url", "enabled"])

        tenant_channel.set_settings(config.get("settings", {}))

        masked_config = {**config, "settings": tenant_channel.settings}
        self.stdout.write(self.style.SUCCESS(f"Successfully configured channel: {masked_config}"))
