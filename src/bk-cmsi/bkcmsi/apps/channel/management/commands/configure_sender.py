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

from bkcmsi.apps.channel.constants import ChannelTypeEnum
from bkcmsi.apps.channel.models import SenderBinding


class Command(BaseCommand):
    help = "Create, update, disable, or delete the sender bound to an application on a channel."

    def add_arguments(self, parser):
        parser.add_argument("--tenant", required=True, help="Tenant ID")
        parser.add_argument("--app-code", required=True, help="Calling application code")
        parser.add_argument("--channel-type", required=True, choices=ChannelTypeEnum.get_values(), help="Channel type")
        parser.add_argument("--sender", help="Sender identifier")
        parser.add_argument(
            "--type", default="", help="Sender type interpreted by the channel adapter, e.g. app / robot for rtx"
        )
        parser.add_argument("--remark", default="", help="Binding remark")
        parser.add_argument("--disable", action="store_true", help="Disable the existing binding")
        parser.add_argument("--delete", action="store_true", help="Delete the existing binding")

    def handle(self, *args, **options):
        tenant = self._validate_target("tenant", options["tenant"])
        app_code = self._validate_target("app-code", options["app_code"])
        channel_type = options["channel_type"]
        sender = options.get("sender")
        disable = options["disable"]
        delete = options["delete"]

        if disable and delete:
            raise CommandError("--disable and --delete are mutually exclusive")
        if (disable or delete) and sender is not None:
            raise CommandError("--sender cannot be used with --disable or --delete")

        target = {"tenant_id": tenant, "app_code": app_code, "channel_type": channel_type}
        binding = SenderBinding.objects.filter(**target).first()
        if disable or delete:
            if binding is None:
                raise CommandError(
                    f"Sender binding for tenant={tenant}, app_code={app_code}, "
                    f"channel_type={channel_type} does not exist"
                )
            if delete:
                binding.delete()
                self.stdout.write("Deleted sender binding")
                return

            binding.enabled = False
            binding.save(update_fields=["enabled", "updated_at"])
            self.stdout.write("Disabled sender binding")
            return

        sender = self._validate_sender(sender)
        _, created = SenderBinding.objects.update_or_create(
            **target,
            defaults={
                "sender": sender,
                "sender_type": options["type"],
                "enabled": True,
                "remark": options["remark"],
            },
        )

        action = "Created" if created else "Updated"
        self.stdout.write(f"{action} sender binding")

    @staticmethod
    def _validate_target(option_name: str, value: str) -> str:
        if not value or "*" in value:
            raise CommandError(f"--{option_name} cannot be empty or contain wildcard *")
        return value

    @staticmethod
    def _validate_sender(value: str) -> str:
        if not value:
            raise CommandError("--sender is required when creating or updating a binding")
        return value
