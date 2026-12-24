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
import os
from typing import Any

import pymysql
from django.conf import settings
from django.core.management import BaseCommand, CommandError
from django.db import transaction

from bkcmsi.apps.channel.constants import SENSITIVE_MASK
from bkcmsi.apps.channel.data_models import get_channel_settings_cls
from bkcmsi.apps.channel.models import ChannelType, TenantChannel, TenantChannelSensitiveInfo
from bkcmsi.common.constants import DEFAULT_CHANNEL_TENANT_ID

PATH_TO_CHANNEL: dict[str, str] = {
    "cmsi/send_mail": "mail",
    "v2/cmsi/send_mail": "mail",
    "cmsi/send_sms": "sms",
    "v2/cmsi/send_sms": "sms",
    "cmsi/send_voice_msg": "voice",
    "v2/cmsi/send_voice_msg": "voice",
    "cmsi/send_weixin": "weixin",
    "v2/cmsi/send_weixin": "weixin",
}

# 用于判断 ESB 源记录是否包含值得迁移的有效业务配置
SOURCE_EFFECTIVE_FIELDS: dict[str, tuple[str, ...]] = {
    "mail": ("smtp_host", "smtp_pwd"),
    "sms": ("qcloud_app_id", "qcloud_app_key"),
    "voice": ("qcloud_app_id", "qcloud_app_key"),
    "weixin": ("wx_app_id", "wx_secret", "corp_id", "corp_secret"),
}


def _to_bool(val: Any) -> bool:
    if isinstance(val, bool):
        return val
    return str(val).strip().lower() in {"true", "1", "yes"}


def _parse_conf(raw: Any, path: str) -> dict[str, Any]:
    if not raw or (isinstance(raw, str) and not raw.strip()):
        return {}
    try:
        data = json.loads(raw) if isinstance(raw, str) else raw
    except json.JSONDecodeError as exc:
        raise CommandError(f"Invalid JSON in esb_channel.config for '{path}': {exc}") from exc
    if not isinstance(data, dict):
        raise CommandError(f"Unsupported esb_channel.config format for '{path}': {type(data).__name__}")
    return data


def _parse_smtp_port(raw: Any, path: str) -> int:
    if raw is None or (isinstance(raw, str) and not raw.strip()):
        return 25
    try:
        port = int(raw)
    except (TypeError, ValueError) as exc:
        raise CommandError(f"Invalid smtp_port in esb_channel.config for '{path}': {raw!r}") from exc
    if not 1 <= port <= 65535:
        raise CommandError(f"smtp_port out of range (1-65535) in esb_channel.config for '{path}': {port}")
    return port


def _convert(channel_type: str, conf: dict[str, Any], path: str) -> tuple[str, dict[str, Any]]:
    custom_url = str(conf.get("dest_url") or "").strip()

    if channel_type == "mail":
        channel_settings: dict[str, Any] = {
            "smtp_host": str(conf.get("smtp_host") or "").strip(),
            "smtp_port": _parse_smtp_port(conf.get("smtp_port"), path),
            "smtp_user": str(conf.get("smtp_user") or "").strip(),
            "smtp_pwd": str(conf.get("smtp_pwd") or ""),
            "smtp_usessl": _to_bool(conf.get("smtp_usessl", False)),
            "smtp_usetls": _to_bool(conf.get("smtp_usetls", False)),
            "mail_sender": str(conf.get("mail_sender") or "").strip(),
        }
    elif channel_type == "sms":
        channel_settings = {
            "qcloud_app_id": str(conf.get("qcloud_app_id") or "").strip(),
            "qcloud_app_key": str(conf.get("qcloud_app_key") or ""),
            "qcloud_sms_sign": str(conf.get("qcloud_sms_sign") or "").strip(),
        }
    elif channel_type == "voice":
        channel_settings = {
            "qcloud_app_id": str(conf.get("qcloud_app_id") or "").strip(),
            "qcloud_app_key": str(conf.get("qcloud_app_key") or ""),
        }
    else:
        channel_settings = {
            "wx_type": str(conf.get("wx_type") or "").strip(),
            "wx_app_id": str(conf.get("wx_app_id") or "").strip(),
            "wx_secret": str(conf.get("wx_secret") or ""),
            "wx_token": str(conf.get("wx_token") or ""),
            "wx_template_id": str(conf.get("wx_template_id") or "").strip(),
            "corp_id": str(conf.get("wx_qy_corpid") or conf.get("corp_id") or "").strip(),
            "corp_secret": str(conf.get("wx_qy_corpsecret") or conf.get("corp_secret") or ""),
            "agent_id": str(conf.get("wx_qy_agentid") or conf.get("agent_id") or "").strip(),
            "to_user": str(conf.get("to_user") or "").strip(),
        }

    return custom_url, channel_settings


def _has_esb_config(channel_type: str, custom_url: str, channel_settings: dict[str, Any]) -> bool:
    return bool(custom_url) or any(channel_settings.get(k) for k in SOURCE_EFFECTIVE_FIELDS[channel_type])


def _is_default_channel_config(channel: TenantChannel) -> bool:
    """判断目标渠道是否仍为 0003 migration 初始化的默认配置。

    这是有意的保守策略：只要目标渠道被改动过（包括上一次迁移的结果、bk-cmsi 独有字段如
    default_sender、或仅修改了 enabled），都视为冲突，需显式传入 --overwrite。
    因此迁移成功后再次执行同一命令，也需要 --overwrite。
    """
    if channel.tenant_id != DEFAULT_CHANNEL_TENANT_ID:
        return False
    raw_default = settings.DEFAULT_CHANNEL_SETTINGS.get(channel.channel_type.type, {})
    default_settings = {k: v for k, v in raw_default.items() if k != "custom_channel_url"}
    return (
        channel.enabled is True
        and channel.custom_channel_url == ""
        and channel.settings == default_settings
        and not TenantChannelSensitiveInfo.objects.filter(channel=channel).exists()
    )


class Command(BaseCommand):
    help = "Migrate CMSI channel configurations from bk-apigateway ESB (esb_channel) to bk-cmsi."

    def add_arguments(self, parser):
        parser.add_argument("--esb-host", required=True, help="ESB MySQL host")
        parser.add_argument("--esb-port", type=int, required=True, help="ESB MySQL port")
        parser.add_argument("--esb-user", required=True, help="ESB MySQL user")
        parser.add_argument("--esb-password", default=None, help="ESB MySQL password (or set ESB_MYSQL_PASSWORD)")
        parser.add_argument("--esb-db", required=True, help="ESB MySQL database name, e.g. bk_esb")
        parser.add_argument("--board", default="", help="Filter esb_channel.board")
        parser.add_argument("--tenant", default="default", help="Target tenant ID (default: default)")
        parser.add_argument("--overwrite", action="store_true", help="Overwrite existing non-empty channel configs")
        parser.add_argument("--dry-run", action="store_true", help="Print masked migration plan without writing to DB")

    def handle(self, *args, **options):
        tenant_id = options["tenant"]
        if not tenant_id:
            raise CommandError("--tenant cannot be empty")

        esb_password = (
            options["esb_password"] if options["esb_password"] is not None else os.environ.get("ESB_MYSQL_PASSWORD")
        )
        if esb_password is None:
            raise CommandError("--esb-password or ESB_MYSQL_PASSWORD is required")

        connect_kwargs = {
            "host": options["esb_host"],
            "port": options["esb_port"],
            "user": options["esb_user"],
            "password": esb_password,
            "database": options["esb_db"],
            "charset": "utf8mb4",
            "cursorclass": pymysql.cursors.DictCursor,
        }
        matched = self._load_esb_channels(connect_kwargs, options["board"])

        existing = {
            ch.channel_type.type: ch
            for ch in TenantChannel.objects.filter(
                tenant_id=tenant_id, channel_type__type__in=matched.keys()
            ).select_related("channel_type")
        }
        conflicts = sorted(t for t, ch in existing.items() if not _is_default_channel_config(ch))

        if options["dry_run"]:
            self._print_plan(tenant_id, matched, existing, conflicts, options["overwrite"])
            return

        if conflicts and not options["overwrite"]:
            raise CommandError(
                f"Target tenant '{tenant_id}' already has non-default channel configs: {', '.join(conflicts)}. "
                f"Pass --overwrite to replace them."
            )

        self._apply_migration(tenant_id, matched, existing)

    def _apply_migration(
        self, tenant_id: str, matched: dict[str, dict[str, Any]], existing: dict[str, TenantChannel]
    ) -> None:
        results: list[str] = []
        with transaction.atomic():
            for channel_type, item in matched.items():
                ch = existing.get(channel_type)
                if ch is None:
                    ch = TenantChannel.objects.create(
                        tenant_id=tenant_id,
                        channel_type=ChannelType.objects.get(type=channel_type),
                        settings={},
                        enabled=item["enabled"],
                        custom_channel_url=item["custom_url"],
                    )
                    new_settings = item["settings"]
                    action = "CREATED"
                else:
                    ch.enabled = item["enabled"]
                    ch.custom_channel_url = item["custom_url"]
                    ch.save(update_fields=["enabled", "custom_channel_url"])
                    # ESB 管理的字段以 ESB 为准（含空值）：先清掉这些字段已有的加密凭证，
                    # 否则 set_settings 会把空值视为「不覆盖」，旧凭证继续生效；
                    # bk-cmsi 独有字段（如 weixin 的 default_sender）保留原有掩码及加密记录。
                    TenantChannelSensitiveInfo.objects.filter(channel=ch, key__in=item["settings"]).delete()
                    new_settings = {**ch.settings, **item["settings"]}
                    action = "UPDATED"
                ch.set_settings(new_settings)
                results.append(f"[{action}] tenant={tenant_id} channel={channel_type} enabled={item['enabled']}")

        # 事务提交成功后再输出，避免回滚时误报成功
        for line in results:
            self.stdout.write(self.style.SUCCESS(line))

    def _print_plan(
        self,
        tenant_id: str,
        matched: dict[str, dict[str, Any]],
        existing: dict[str, TenantChannel],
        conflicts: list[str],
        overwrite: bool,
    ) -> None:
        for channel_type, item in matched.items():
            if channel_type not in existing:
                action = "create"
            elif channel_type not in conflicts:
                action = "update"
            else:
                action = "overwrite" if overwrite else "conflict"

            sensitive = set(get_channel_settings_cls(channel_type).sensitive_fields)
            masked = {k: (SENSITIVE_MASK if k in sensitive and v else v) for k, v in item["settings"].items()}
            self.stdout.write(
                json.dumps(
                    {
                        "action": action,
                        "source_path": item["path"],
                        "source_board": item["board"],
                        "tenant_id": tenant_id,
                        "channel_type": channel_type,
                        "enabled": item["enabled"],
                        "custom_channel_url": item["custom_url"],
                        "settings": masked,
                    },
                    indent=2,
                    ensure_ascii=False,
                )
            )

        if conflicts and not overwrite:
            self.stderr.write(
                f"Dry-run: target tenant '{tenant_id}' has non-default channel configs: {', '.join(conflicts)}. "
                f"A real run will be rejected unless --overwrite is passed."
            )

    def _load_esb_channels(self, connect_kwargs: dict[str, Any], board: str) -> dict[str, dict[str, Any]]:
        sql = "SELECT path, board, is_active, config FROM esb_channel WHERE path LIKE %s"
        params: list[Any] = ["%cmsi/%"]
        if board:
            sql += " AND board = %s"
            params.append(board)

        try:
            with pymysql.connect(**connect_kwargs) as conn, conn.cursor() as cur:
                cur.execute(sql, params)
                rows = cur.fetchall()
        except pymysql.MySQLError as exc:
            raise CommandError(f"ESB database error: {exc}") from exc

        matched: dict[str, dict[str, Any]] = {}
        for row in rows:
            path = row["path"]
            channel_type = PATH_TO_CHANNEL.get(str(path).strip("/"))
            if not channel_type:
                continue
            custom_url, channel_settings = _convert(channel_type, _parse_conf(row["config"], path), path)
            if not _has_esb_config(channel_type, custom_url, channel_settings):
                self.stdout.write(f"[SKIPPED] channel={channel_type} path={path} (empty config)")
                continue

            for key in get_channel_settings_cls(channel_type).sensitive_fields:
                if channel_settings.get(key) == SENSITIVE_MASK:
                    raise CommandError(
                        f"Sensitive field '{key}' in esb_channel.config for '{path}' equals the mask placeholder "
                        f"'{SENSITIVE_MASK}' and cannot be migrated; please fix it in ESB first"
                    )

            if channel_type in matched:
                prev = matched[channel_type]
                if prev["board"] == row["board"]:
                    raise CommandError(
                        f"Multiple configs matched for '{channel_type}' in the same board '{row['board']}' "
                        f"({prev['path']} and {path}); please clean up the duplicates in ESB first"
                    )
                raise CommandError(
                    f"Multiple configs matched for '{channel_type}' "
                    f"({prev['path']} in board '{prev['board']}' and {path} in board '{row['board']}'); "
                    f"filter with --board"
                )
            matched[channel_type] = {
                "path": path,
                "board": row["board"],
                "enabled": bool(row["is_active"]),
                "custom_url": custom_url,
                "settings": channel_settings,
            }

        if not matched:
            raise CommandError("No configured CMSI channels found in esb_channel.config")
        return matched
