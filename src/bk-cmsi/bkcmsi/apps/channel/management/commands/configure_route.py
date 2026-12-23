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

from django.core.management import BaseCommand, CommandError

from bkcmsi.apps.channel.constants import ChannelTypeEnum, RecipientType
from bkcmsi.apps.channel.models import AdapterRoute
from bkcmsi.plugins.constants import CONTACT_ADDRESS_TYPES
from bkcmsi.plugins.registry import get_adapter_cls, get_all_adapters, is_adapter_exists


class Command(BaseCommand):
    help = (
        "Configure which adapter delivers messages for a tenant: "
        "by the data source of bk users (receiver__username) or for direct contacts (receiver), "
        "optionally limited to one channel type"
    )

    def add_arguments(self, parser):
        parser.add_argument("tenant_id", type=str)
        target = parser.add_mutually_exclusive_group(required=True)
        target.add_argument(
            "--data-source-id",
            type=int,
            help="Route bk users (receiver__username) belonging to this data source",
        )
        target.add_argument(
            "--contact",
            action="store_true",
            help="Route direct contacts (receiver), such as email addresses or phone numbers",
        )
        parser.add_argument(
            "--channel-type",
            choices=[value for value, _ in ChannelTypeEnum.get_choices()],
            default="",
            help="Only apply to this channel type; applies to all channel types if omitted",
        )
        parser.add_argument("--adapter-id", type=str, required=True)

    def handle(self, *args, **options):
        tenant_id = options["tenant_id"]
        channel_type = options["channel_type"]
        adapter_id = options["adapter_id"]

        if options["contact"]:
            recipient_type, data_source_id = RecipientType.CONTACT, 0
        else:
            recipient_type, data_source_id = RecipientType.USER, options["data_source_id"]

        if not is_adapter_exists(adapter_id):
            raise CommandError(f"Adapter '{adapter_id}' not registered. Registered: {list(get_all_adapters().keys())}")
        accepted_address_types = get_adapter_cls(adapter_id).accepted_address_types
        if channel_type and channel_type not in accepted_address_types:
            raise CommandError(
                f"Adapter '{adapter_id}' does not support channel '{channel_type}'. "
                f"Supported: {list(accepted_address_types)}"
            )
        if channel_type and recipient_type == RecipientType.CONTACT:
            contact_type = CONTACT_ADDRESS_TYPES[channel_type]
            if contact_type != accepted_address_types[channel_type]:
                raise CommandError(
                    f"Adapter '{adapter_id}' does not accept {contact_type} on '{channel_type}'. "
                    f"Accepted: {accepted_address_types[channel_type]}"
                )

        route, created = AdapterRoute.objects.update_or_create(
            tenant_id=tenant_id,
            channel_type=channel_type,
            recipient_type=recipient_type,
            data_source_id=data_source_id,
            defaults={"adapter_id": adapter_id},
        )

        action = "Created" if created else "Updated"
        self.stdout.write(f"{action} route: {route}")
