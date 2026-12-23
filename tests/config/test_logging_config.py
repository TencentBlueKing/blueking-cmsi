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

import pytest

from bkcmsi.config.settings import build_logging_config


def test_console_defaults_to_text():
    config = build_logging_config("INFO", True, None, "json")
    assert config["handlers"]["console"]["formatter"] == "verbose"


def test_console_json_mode_keeps_request_filter():
    config = build_logging_config("INFO", True, None, "json", "json")
    assert config["handlers"]["console"]["formatter"] == "verbose_json"
    assert config["handlers"]["console"]["filters"] == ["request_id_filter"]


def test_invalid_console_format_fails_fast():
    with pytest.raises(ValueError, match="Invalid console_format"):
        build_logging_config("INFO", True, None, "json", "yaml")


def test_send_event_logger_uses_dedicated_file(tmp_path):
    config = build_logging_config("ERROR", False, tmp_path, "json", "json")

    assert config["handlers"]["send-event"]["filename"] == str(tmp_path / "send-event-json.log")
    assert config["loggers"]["bkcmsi.biz.sending.observability"]["handlers"] == ["send-event"]
    assert config["loggers"]["bkcmsi.biz.sending.observability"]["level"] == "INFO"
    assert "send-event" not in config["root"]["handlers"]


@pytest.mark.parametrize(("log_level", "expected"), [("DEBUG", "WARNING"), ("INFO", "WARNING"), ("ERROR", "ERROR")])
def test_urllib3_logger_level_respects_stricter_root_level(log_level, expected):
    config = build_logging_config(log_level, True, None, "json")

    assert config["loggers"]["urllib3"]["level"] == expected
