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

from bkcmsi.apps.channel.constants import ChannelTypeEnum, QuotaWindowEnum
from bkcmsi.apps.channel.models import Quota


class Command(BaseCommand):
    help = "Create, update, disable, or delete a message-sending quota rule."

    def add_arguments(self, parser):
        parser.add_argument("--tenant", required=True, help="Tenant ID")
        parser.add_argument("--app-code", dest="app_code", default="", help="Calling application code")
        parser.add_argument("--channel", required=True, help="Channel type: mail/sms/voice/weixin/rtx")
        parser.add_argument(
            "--window", required=True, choices=QuotaWindowEnum.get_values(), help="Natural day or month window"
        )
        parser.add_argument("--limit", type=int, help="Max succeeded recipients in the window")
        parser.add_argument("--remark", default="", help="Rule remark")
        parser.add_argument("--disable", action="store_true", help="Disable the existing rule")
        parser.add_argument("--delete", action="store_true", help="Delete the existing rule")

    def handle(self, *args, **options):
        tenant = self._validate_token("tenant", options["tenant"])
        app_code = options.get("app_code") or ""
        if app_code:
            app_code = self._validate_token("app-code", app_code)
        channel = self._validate_channel(options["channel"])
        window = options["window"]
        disable = options["disable"]
        delete = options["delete"]

        if disable and delete:
            raise CommandError("--disable and --delete are mutually exclusive")

        lookup = {
            "tenant_id": tenant,
            "channel_type": channel,
            "app_code": app_code,
            "window": window,
        }
        quota = Quota.objects.filter(**lookup).first()

        if disable or delete:
            if quota is None:
                raise CommandError("quota rule does not exist")
            if delete:
                quota.delete()
                self.stdout.write(self.style.SUCCESS("Deleted quota rule"))
                return
            quota.enabled = False
            quota.save(update_fields=["enabled"])
            self.stdout.write(self.style.SUCCESS("Disabled quota rule"))
            return

        limit_value = options.get("limit")
        if limit_value is None:
            raise CommandError("--limit is required when creating or updating a quota")
        if limit_value <= 0:
            raise CommandError("--limit must be a positive integer")

        if quota is None:
            quota = Quota(
                **lookup,
                limit_value=limit_value,
                enabled=True,
                remark=options["remark"],
            )
            quota.save()
            action = "Created"
        else:
            quota.limit_value = limit_value
            quota.enabled = True
            quota.remark = options["remark"]
            quota.save()
            action = "Updated"

        self.stdout.write(self.style.SUCCESS(f"{action} quota rule"))

    @staticmethod
    def _validate_token(option_name: str, value: str) -> str:
        if not value or "*" in value:
            raise CommandError(f"--{option_name} cannot be empty or contain wildcard *")
        return value

    @staticmethod
    def _validate_channel(value: str) -> str:
        allowed = {choice[0] for choice in ChannelTypeEnum.get_choices()}
        if value not in allowed:
            raise CommandError(f"--channel must be one of {sorted(allowed)}")
        return value
