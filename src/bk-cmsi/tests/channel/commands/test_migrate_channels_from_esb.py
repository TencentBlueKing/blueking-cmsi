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

import io
import json
from unittest.mock import MagicMock

import pymysql
import pytest
from django.core.management import CommandError, call_command

from bkcmsi.apps.channel.constants import SENSITIVE_MASK
from bkcmsi.apps.channel.management.commands import migrate_channels_from_esb as cmd_mod
from bkcmsi.apps.channel.models import TenantChannel, TenantChannelSensitiveInfo

pytestmark = pytest.mark.django_db

BASE_ESB_ARGS = {
    "esb_db_host": "127.0.0.1",
    "esb_db_port": 3306,
    "esb_db_user": "root",
    "esb_db_password": "pwd",
    "esb_db_name": "bk_esb",
}


def _make_fake_conn(rows: list[dict]) -> tuple[MagicMock, MagicMock]:
    cur = MagicMock()
    cur.__enter__.return_value = cur
    cur.fetchall.return_value = [{"board": "default", **row} for row in rows]
    conn = MagicMock()
    conn.__enter__.return_value = conn
    conn.cursor.return_value = cur
    return conn, cur


class TestMigrateChannelsFromEsbCommand:
    def test_migrates_esb_channels_and_skips_empty_shells(self, mocker):
        # 预先给 default 租户配置 sms，确保 ESB 空壳记录不会覆盖它
        sms_ch = TenantChannel.objects.get(tenant_id="default", channel_type__type="sms")
        sms_ch.set_settings({"qcloud_app_id": "keep-id", "qcloud_app_key": "keep-key", "qcloud_sms_sign": "蓝鲸"})

        rows = [
            {
                "path": "/cmsi/send_mail/",
                "is_active": 1,
                "config": json.dumps(
                    {
                        "dest_url": "",
                        "smtp_host": "smtp.exmail.qq.com",
                        "smtp_port": 465,
                        "smtp_user": "bk@example.com",
                        "smtp_pwd": "mail-secret",
                        "smtp_usessl": "true",
                        "smtp_usetls": "False",
                        "mail_sender": "bk@example.com",
                    }
                ),
            },
            {
                "path": "/cmsi/send_weixin/",
                "is_active": 1,
                "config": json.dumps(
                    {
                        "wx_type": "qywx",
                        "wx_qy_corpid": "wx-corp-1",
                        "wx_qy_corpsecret": "wx-secret",
                        "wx_qy_agentid": "4",
                    }
                ),
            },
            {
                "path": "/cmsi/send_sms/",
                "is_active": 1,
                "config": json.dumps({"dest_url": "", "qcloud_app_id": "", "suggest_method": "POST"}),
            },
            {
                "path": "/cmsi/send_voice_msg/",
                "is_active": 1,
                "config": json.dumps({"dest_url": "", "qcloud_app_id": "", "qcloud_app_key": ""}),
            },
            {"path": "/cmsi/get_msg_type/", "is_active": 1, "config": json.dumps({"mail": True})},
            {"path": "/v2/cmsi/send_mail/", "is_active": 1, "config": json.dumps({"dest_url": ""})},
        ]
        conn, cur = _make_fake_conn(rows)
        mocker.patch.object(cmd_mod.pymysql, "connect", return_value=conn)

        stdout = io.StringIO()
        call_command("migrate_channels_from_esb", tenant="default", **BASE_ESB_ARGS, board="default", stdout=stdout)

        sql_executed, sql_params = cur.execute.call_args.args
        assert "board" in sql_executed.split("FROM")[0]
        assert "board = %s" in sql_executed
        assert sql_params == ["%cmsi/%", "default"]

        mail_ch = TenantChannel.objects.get(tenant_id="default", channel_type__type="mail")
        assert mail_ch.settings["smtp_host"] == "smtp.exmail.qq.com"
        assert mail_ch.settings["smtp_usessl"] is True
        assert mail_ch.settings["smtp_usetls"] is False
        assert mail_ch.settings["smtp_pwd"] == SENSITIVE_MASK
        assert TenantChannelSensitiveInfo.objects.get(channel=mail_ch, key="smtp_pwd").value == "mail-secret"

        wx_ch = TenantChannel.objects.get(tenant_id="default", channel_type__type="weixin")
        assert wx_ch.settings["wx_type"] == "qywx"
        assert wx_ch.settings["corp_id"] == "wx-corp-1"
        assert wx_ch.settings["corp_secret"] == SENSITIVE_MASK
        assert wx_ch.get_settings()["corp_secret"] == "wx-secret"

        sms_ch.refresh_from_db()
        assert sms_ch.get_settings()["qcloud_app_id"] == "keep-id"
        assert "[SKIPPED] channel=sms" in stdout.getvalue()

    def test_migrates_custom_url_and_inactive_channel_for_new_tenant(self, mocker):
        rows = [
            {
                "path": "/cmsi/send_voice_msg/",
                "is_active": 0,
                "config": json.dumps(
                    {
                        "dest_url": "https://custom.example.com/voice",
                        "qcloud_app_id": "1400001",
                        "qcloud_app_key": "voice-secret",
                    }
                ),
            }
        ]
        conn, _ = _make_fake_conn(rows)
        mocker.patch.object(cmd_mod.pymysql, "connect", return_value=conn)

        call_command("migrate_channels_from_esb", **BASE_ESB_ARGS, tenant="acme")

        voice_ch = TenantChannel.objects.get(tenant_id="acme", channel_type__type="voice")
        assert voice_ch.enabled is False
        assert voice_ch.custom_channel_url == "https://custom.example.com/voice"
        assert voice_ch.settings["qcloud_app_key"] == SENSITIVE_MASK
        assert voice_ch.get_settings()["qcloud_app_key"] == "voice-secret"

    def test_reads_password_from_env_var(self, mocker, monkeypatch):
        monkeypatch.setenv("ESB_DB_PASSWORD", "env-secret")
        rows = [{"path": "/cmsi/send_mail/", "is_active": 1, "config": json.dumps({"smtp_host": "smtp.local"})}]
        conn, _ = _make_fake_conn(rows)
        mock_connect = mocker.patch.object(cmd_mod.pymysql, "connect", return_value=conn)

        args_without_password = {k: v for k, v in BASE_ESB_ARGS.items() if k != "esb_db_password"}
        call_command(
            "migrate_channels_from_esb", tenant="default", **args_without_password, dry_run=True, stdout=io.StringIO()
        )

        assert mock_connect.call_args.kwargs["password"] == "env-secret"

    def test_existing_configured_channel_raises_without_overwrite(self, mocker):
        mail_ch = TenantChannel.objects.get(tenant_id="default", channel_type__type="mail")
        mail_ch.set_settings({"smtp_host": "old.smtp.local", "smtp_pwd": "old-secret"})

        rows = [
            {
                "path": "/cmsi/send_mail/",
                "is_active": 1,
                "config": json.dumps({"smtp_host": "new.smtp.local", "smtp_pwd": "new-secret"}),
            },
            {
                "path": "/cmsi/send_sms/",
                "is_active": 1,
                "config": json.dumps({"qcloud_app_id": "new-sms-id", "qcloud_app_key": "new-sms-key"}),
            },
        ]
        conn, _ = _make_fake_conn(rows)
        mocker.patch.object(cmd_mod.pymysql, "connect", return_value=conn)

        with pytest.raises(CommandError, match="mail"):
            call_command("migrate_channels_from_esb", tenant="default", **BASE_ESB_ARGS)

        # 整批未写入：mail 保持原值，同批无冲突的 sms 也没被写入
        mail_ch.refresh_from_db()
        assert mail_ch.get_settings()["smtp_host"] == "old.smtp.local"
        assert TenantChannel.objects.get(tenant_id="default", channel_type__type="sms").settings["qcloud_app_id"] == ""

    def test_non_default_target_changes_also_require_overwrite(self, mocker):
        # 1) 目标 weixin 仅配置了 TOF 插件使用的 default_sender（不在内置 corp_id/wx_app_id 字段内）
        wx_ch = TenantChannel.objects.get(tenant_id="default", channel_type__type="weixin")
        wx_ch.set_settings({**wx_ch.settings, "default_sender": "robot-key", "default_sender_type": "robot"})

        # 2) 目标 mail 仅将 enabled 改为 False（主动禁用）
        mail_ch = TenantChannel.objects.get(tenant_id="default", channel_type__type="mail")
        mail_ch.enabled = False
        mail_ch.save(update_fields=["enabled"])

        rows = [
            {
                "path": "/cmsi/send_weixin/",
                "is_active": 1,
                "config": json.dumps({"wx_type": "qywx", "wx_qy_corpid": "corp-1", "wx_qy_corpsecret": "sec"}),
            },
            {
                "path": "/cmsi/send_mail/",
                "is_active": 1,
                "config": json.dumps({"smtp_host": "smtp.example.com", "smtp_pwd": "pwd"}),
            },
        ]
        conn, _ = _make_fake_conn(rows)
        mocker.patch.object(cmd_mod.pymysql, "connect", return_value=conn)

        with pytest.raises(CommandError, match="mail, weixin"):
            call_command("migrate_channels_from_esb", tenant="default", **BASE_ESB_ARGS)

        # 未被覆盖
        wx_ch.refresh_from_db()
        assert wx_ch.get_settings()["default_sender"] == "robot-key"
        mail_ch.refresh_from_db()
        assert mail_ch.enabled is False

    def test_overwrite_updates_existing_channel(self, mocker):
        mail_ch = TenantChannel.objects.get(tenant_id="default", channel_type__type="mail")
        mail_ch.set_settings({"smtp_host": "old.smtp.local", "smtp_pwd": "old-secret"})

        rows = [
            {
                "path": "/cmsi/send_mail/",
                "is_active": 1,
                "config": json.dumps({"smtp_host": "new.smtp.local", "smtp_pwd": "new-secret"}),
            }
        ]
        conn, _ = _make_fake_conn(rows)
        mocker.patch.object(cmd_mod.pymysql, "connect", return_value=conn)

        call_command("migrate_channels_from_esb", tenant="default", **BASE_ESB_ARGS, overwrite=True)

        mail_ch.refresh_from_db()
        assert mail_ch.settings["smtp_pwd"] == SENSITIVE_MASK
        assert mail_ch.get_settings()["smtp_host"] == "new.smtp.local"
        assert mail_ch.get_settings()["smtp_pwd"] == "new-secret"

    def test_dry_run_masks_secrets_and_does_not_write(self, mocker):
        rows = [
            {
                "path": "/cmsi/send_mail/",
                "is_active": 1,
                "config": json.dumps({"smtp_host": "smtp.example.com", "smtp_pwd": "top-secret"}),
            }
        ]
        conn, _ = _make_fake_conn(rows)
        mocker.patch.object(cmd_mod.pymysql, "connect", return_value=conn)

        stdout = io.StringIO()
        call_command("migrate_channels_from_esb", tenant="default", **BASE_ESB_ARGS, dry_run=True, stdout=stdout)

        payload = json.loads(stdout.getvalue())
        assert payload["action"] == "update"
        assert payload["source_board"] == "default"
        assert payload["settings"]["smtp_pwd"] == SENSITIVE_MASK
        assert "top-secret" not in stdout.getvalue()
        assert TenantChannel.objects.get(tenant_id="default", channel_type__type="mail").settings["smtp_host"] == ""

    def test_error_cases(self, mocker, monkeypatch):
        monkeypatch.delenv("ESB_DB_PASSWORD", raising=False)
        args_without_password = {k: v for k, v in BASE_ESB_ARGS.items() if k != "esb_db_password"}
        with pytest.raises(CommandError, match="ESB_DB_PASSWORD"):
            call_command("migrate_channels_from_esb", tenant="default", **args_without_password)

        with pytest.raises(CommandError, match="--tenant"):
            call_command("migrate_channels_from_esb", **BASE_ESB_ARGS)

        with pytest.raises(CommandError, match="tenant"):
            call_command("migrate_channels_from_esb", **BASE_ESB_ARGS, tenant="")

        # 同渠道在不同 board 下多条非空配置：提示 --board，并展示来源 board
        dup_rows = [
            {"path": "/cmsi/send_mail/", "board": "b1", "is_active": 1, "config": json.dumps({"smtp_host": "a"})},
            {"path": "/v2/cmsi/send_mail/", "board": "b2", "is_active": 1, "config": json.dumps({"smtp_host": "b"})},
        ]
        conn, _ = _make_fake_conn(dup_rows)
        mocker.patch.object(cmd_mod.pymysql, "connect", return_value=conn)
        with pytest.raises(CommandError, match=r"board 'b1'.*board 'b2'.*filter with --board"):
            call_command("migrate_channels_from_esb", tenant="default", **BASE_ESB_ARGS)

        # 非法 JSON 报错包含 path
        conn, _ = _make_fake_conn([{"path": "/cmsi/send_mail/", "is_active": 1, "config": "{bad-json"}])
        mocker.patch.object(cmd_mod.pymysql, "connect", return_value=conn)
        with pytest.raises(CommandError, match="/cmsi/send_mail/"):
            call_command("migrate_channels_from_esb", tenant="default", **BASE_ESB_ARGS)

        # MySQL 连接失败
        mocker.patch.object(cmd_mod.pymysql, "connect", side_effect=pymysql.OperationalError(2003, "refused"))
        with pytest.raises(CommandError, match="ESB database error"):
            call_command("migrate_channels_from_esb", tenant="default", **BASE_ESB_ARGS)


class TestOverwriteMergeSemantics:
    """--overwrite：ESB 管理的字段以 ESB 为准（含空值），bk-cmsi 独有字段保留"""

    def test_empty_esb_sensitive_field_clears_existing_secret(self, mocker):
        wx_ch = TenantChannel.objects.get(tenant_id="default", channel_type__type="weixin")
        wx_ch.set_settings({**wx_ch.settings, "corp_id": "old-corp", "corp_secret": "old-secret", "wx_token": "tk"})

        rows = [{"path": "/cmsi/send_weixin/", "is_active": 1, "config": json.dumps({"wx_qy_corpid": "new-corp"})}]
        conn, _ = _make_fake_conn(rows)
        mocker.patch.object(cmd_mod.pymysql, "connect", return_value=conn)

        call_command(
            "migrate_channels_from_esb", tenant="default", **BASE_ESB_ARGS, overwrite=True, stdout=io.StringIO()
        )

        wx_ch.refresh_from_db()
        got = wx_ch.get_settings()
        assert got["corp_id"] == "new-corp"
        assert got["corp_secret"] == ""
        assert got["wx_token"] == ""
        assert not wx_ch.sensitive_infos.filter(key__in=["corp_secret", "wx_token"]).exists()

    def test_cmsi_only_fields_are_preserved(self, mocker):
        wx_ch = TenantChannel.objects.get(tenant_id="default", channel_type__type="weixin")
        wx_ch.set_settings({**wx_ch.settings, "default_sender": "robot-key", "default_sender_type": "robot"})

        rows = [
            {
                "path": "/cmsi/send_weixin/",
                "is_active": 1,
                "config": json.dumps({"wx_qy_corpid": "corp-1", "wx_qy_corpsecret": "sec"}),
            }
        ]
        conn, _ = _make_fake_conn(rows)
        mocker.patch.object(cmd_mod.pymysql, "connect", return_value=conn)

        call_command(
            "migrate_channels_from_esb", tenant="default", **BASE_ESB_ARGS, overwrite=True, stdout=io.StringIO()
        )

        wx_ch.refresh_from_db()
        assert wx_ch.settings["default_sender"] == SENSITIVE_MASK
        assert wx_ch.settings["default_sender_type"] == "robot"
        got = wx_ch.get_settings()
        assert got["default_sender"] == "robot-key"
        assert got["corp_id"] == "corp-1"
        assert got["corp_secret"] == "sec"

    def test_rerun_requires_overwrite(self, mocker):
        rows = [{"path": "/cmsi/send_mail/", "is_active": 1, "config": json.dumps({"smtp_host": "smtp.local"})}]
        conn, _ = _make_fake_conn(rows)
        mocker.patch.object(cmd_mod.pymysql, "connect", return_value=conn)

        call_command("migrate_channels_from_esb", tenant="default", **BASE_ESB_ARGS, stdout=io.StringIO())

        # 迁移成功后目标已非默认配置，按保守策略再次执行需要 --overwrite
        with pytest.raises(CommandError, match="--overwrite"):
            call_command("migrate_channels_from_esb", tenant="default", **BASE_ESB_ARGS, stdout=io.StringIO())

        call_command(
            "migrate_channels_from_esb", tenant="default", **BASE_ESB_ARGS, overwrite=True, stdout=io.StringIO()
        )
        mail_ch = TenantChannel.objects.get(tenant_id="default", channel_type__type="mail")
        assert mail_ch.get_settings()["smtp_host"] == "smtp.local"


class TestValidationAndOutput:
    @pytest.mark.parametrize("port", ["abc", 0, 70000, 25.5, True])
    def test_invalid_smtp_port(self, mocker, port):
        rows = [
            {
                "path": "/cmsi/send_mail/",
                "is_active": 1,
                "config": json.dumps({"smtp_host": "smtp.local", "smtp_port": port}),
            }
        ]
        conn, _ = _make_fake_conn(rows)
        mocker.patch.object(cmd_mod.pymysql, "connect", return_value=conn)

        with pytest.raises(CommandError, match=r"smtp_port.*/cmsi/send_mail/"):
            call_command(
                "migrate_channels_from_esb", tenant="default", **BASE_ESB_ARGS, dry_run=True, stdout=io.StringIO()
            )

    def test_sensitive_value_equal_to_mask_is_rejected(self, mocker):
        rows = [
            {
                "path": "/cmsi/send_mail/",
                "is_active": 1,
                "config": json.dumps({"smtp_host": "smtp.local", "smtp_pwd": SENSITIVE_MASK}),
            }
        ]
        conn, _ = _make_fake_conn(rows)
        mocker.patch.object(cmd_mod.pymysql, "connect", return_value=conn)

        with pytest.raises(CommandError, match=r"smtp_pwd.*mask placeholder"):
            call_command(
                "migrate_channels_from_esb", tenant="default", **BASE_ESB_ARGS, dry_run=True, stdout=io.StringIO()
            )

    def test_masked_sensitive_value_rejects_batch_even_if_record_looks_empty(self, mocker):
        # wx_token 不参与有效配置判断：掩码检查需先于空配置跳过，整批拒绝
        rows = [
            {"path": "/cmsi/send_weixin/", "is_active": 1, "config": json.dumps({"wx_token": SENSITIVE_MASK})},
            {"path": "/cmsi/send_mail/", "is_active": 1, "config": json.dumps({"smtp_host": "smtp.local"})},
        ]
        conn, _ = _make_fake_conn(rows)
        mocker.patch.object(cmd_mod.pymysql, "connect", return_value=conn)

        with pytest.raises(CommandError, match=r"wx_token.*mask placeholder"):
            call_command("migrate_channels_from_esb", tenant="default", **BASE_ESB_ARGS, stdout=io.StringIO())
        assert TenantChannel.objects.get(tenant_id="default", channel_type__type="mail").settings["smtp_host"] == ""

    def test_empty_wx_type_uses_esb_runtime_default(self, mocker):
        rows = [{"path": "/cmsi/send_weixin/", "is_active": 1, "config": json.dumps({"wx_qy_corpid": "corp-1"})}]
        conn, _ = _make_fake_conn(rows)
        mocker.patch.object(cmd_mod.pymysql, "connect", return_value=conn)

        call_command("migrate_channels_from_esb", **BASE_ESB_ARGS, tenant="acme", stdout=io.StringIO())

        assert TenantChannel.objects.get(tenant_id="acme", channel_type__type="weixin").settings["wx_type"] == "qy"

    def test_duplicate_in_same_board_does_not_suggest_board_filter(self, mocker):
        rows = [
            {"path": "/cmsi/send_mail/", "board": "default", "is_active": 1, "config": json.dumps({"smtp_host": "a"})},
            {
                "path": "/v2/cmsi/send_mail/",
                "board": "default",
                "is_active": 1,
                "config": json.dumps({"smtp_host": "b"}),
            },
        ]
        conn, _ = _make_fake_conn(rows)
        mocker.patch.object(cmd_mod.pymysql, "connect", return_value=conn)

        with pytest.raises(CommandError) as exc_info:
            call_command("migrate_channels_from_esb", tenant="default", **BASE_ESB_ARGS, stdout=io.StringIO())
        assert "same board 'default'" in str(exc_info.value)
        assert "--board" not in str(exc_info.value)

    @pytest.mark.parametrize(("overwrite", "expected_action"), [(False, "conflict"), (True, "overwrite")])
    def test_dry_run_reports_conflict_without_failing(self, mocker, overwrite, expected_action):
        mail_ch = TenantChannel.objects.get(tenant_id="default", channel_type__type="mail")
        mail_ch.set_settings({**mail_ch.settings, "smtp_host": "old.smtp.local"})

        rows = [
            {"path": "/cmsi/send_mail/", "is_active": 1, "config": json.dumps({"smtp_host": "new.smtp.local"})},
            {"path": "/cmsi/send_sms/", "is_active": 1, "config": json.dumps({"qcloud_app_id": "sms-id"})},
        ]
        conn, _ = _make_fake_conn(rows)
        mocker.patch.object(cmd_mod.pymysql, "connect", return_value=conn)

        stdout, stderr = io.StringIO(), io.StringIO()
        call_command(
            "migrate_channels_from_esb",
            tenant="default",
            **BASE_ESB_ARGS,
            dry_run=True,
            overwrite=overwrite,
            stdout=stdout,
            stderr=stderr,
        )

        actions = {p["channel_type"]: p["action"] for p in _parse_json_stream(stdout.getvalue())}
        assert actions == {"mail": expected_action, "sms": "update"}
        assert ("--overwrite" in stderr.getvalue()) is (not overwrite)

        mail_ch.refresh_from_db()
        assert mail_ch.get_settings()["smtp_host"] == "old.smtp.local"

    def test_dry_run_reports_create_for_new_tenant(self, mocker):
        rows = [{"path": "/cmsi/send_mail/", "is_active": 1, "config": json.dumps({"smtp_host": "smtp.local"})}]
        conn, _ = _make_fake_conn(rows)
        mocker.patch.object(cmd_mod.pymysql, "connect", return_value=conn)

        stdout = io.StringIO()
        call_command("migrate_channels_from_esb", **BASE_ESB_ARGS, tenant="acme", dry_run=True, stdout=stdout)

        assert json.loads(stdout.getvalue())["action"] == "create"
        assert not TenantChannel.objects.filter(tenant_id="acme").exists()

    def test_no_success_log_when_transaction_rolls_back(self, mocker):
        rows = [
            {"path": "/cmsi/send_mail/", "is_active": 1, "config": json.dumps({"smtp_host": "smtp.local"})},
            {"path": "/cmsi/send_sms/", "is_active": 1, "config": json.dumps({"qcloud_app_key": "sms-key"})},
        ]
        conn, _ = _make_fake_conn(rows)
        mocker.patch.object(cmd_mod.pymysql, "connect", return_value=conn)

        original = TenantChannel.set_settings

        def fail_on_sms(self, settings):
            if self.channel_type.type == "sms":
                raise RuntimeError("boom")
            return original(self, settings)

        mocker.patch.object(TenantChannel, "set_settings", fail_on_sms)

        stdout = io.StringIO()
        with pytest.raises(RuntimeError, match="boom"):
            call_command("migrate_channels_from_esb", tenant="default", **BASE_ESB_ARGS, stdout=stdout)

        assert "[CREATED]" not in stdout.getvalue()
        assert "[UPDATED]" not in stdout.getvalue()
        mail_ch = TenantChannel.objects.get(tenant_id="default", channel_type__type="mail")
        assert mail_ch.settings["smtp_host"] == ""


def _parse_json_stream(text: str) -> list[dict]:
    decoder = json.JSONDecoder()
    items, idx = [], 0
    text = text.strip()
    while idx < len(text):
        obj, end = decoder.raw_decode(text, idx)
        items.append(obj)
        idx = end
        while idx < len(text) and text[idx].isspace():
            idx += 1
    return items
