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
import subprocess
import sys
from pathlib import Path

import pytest
from django.conf import settings

PROJECT_ROOT = Path(__file__).resolve().parents[2]
LOAD_SETTINGS = (
    "import json; "
    "from bkcmsi.config import settings; "
    "print(json.dumps({"
    "'protected': sorted([list(item) for item in settings.PROTECTED_USERS]), "
    "'allowed': sorted(settings.PROTECTED_USERS_ALLOWED_APP_CODES)"
    "}))"
)


def _load_settings(protected_users="", allowed_app_codes=""):
    env = {
        **os.environ,
        "PROTECTED_USERS": protected_users,
        "PROTECTED_USERS_ALLOWED_APP_CODES": allowed_app_codes,
    }
    return subprocess.run(
        [sys.executable, "-c", LOAD_SETTINGS],
        cwd=PROJECT_ROOT,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )


def test_lists_are_deduplicated():
    completed = _load_settings(
        "tenant-a:admin,tenant-a:admin,tenant-b:operator",
        "bk_monitor,bk_monitor,bk_job",
    )

    assert completed.returncode == 0
    assert json.loads(completed.stdout) == {
        "protected": [["tenant-a", "admin"], ["tenant-b", "operator"]],
        "allowed": ["bk_job", "bk_monitor"],
    }


def test_identifiers_use_exact_strings_without_trimming():
    completed = _load_settings(" tenant-a: admin ", " bk_monitor ")

    assert completed.returncode == 0
    assert json.loads(completed.stdout) == {
        "protected": [[" tenant-a", " admin "]],
        "allowed": [" bk_monitor "],
    }


@pytest.mark.parametrize(
    "raw",
    [
        "tenant-a",
        "tenant-a:admin:extra",
        ":admin",
        "tenant-a:",
    ],
)
def test_invalid_protected_user_stops_startup(raw):
    completed = _load_settings(protected_users=raw)
    assert completed.returncode != 0


def test_empty_entries_are_ignored():
    completed = _load_settings(
        "tenant-a:admin,,tenant-b:operator,",
        ",bk_monitor,,bk_job,",
    )

    assert completed.returncode == 0
    assert json.loads(completed.stdout) == {
        "protected": [["tenant-a", "admin"], ["tenant-b", "operator"]],
        "allowed": ["bk_job", "bk_monitor"],
    }


def test_invalid_configuration_does_not_echo_complete_value():
    raw = "secret-tenant:secret-user:unexpected"
    completed = _load_settings(protected_users=raw)
    output = completed.stdout + completed.stderr
    assert completed.returncode != 0
    assert raw not in output


def test_empty_strings_disable_filter_configuration():
    completed = _load_settings()

    assert completed.returncode == 0
    assert json.loads(completed.stdout) == {"protected": [], "allowed": []}


def test_defaults_are_empty():
    assert not settings.PROTECTED_USERS
    assert not settings.PROTECTED_USERS_ALLOWED_APP_CODES
