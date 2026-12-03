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

import os
import subprocess
import sys
from pathlib import Path

import pytest
from apigw_manager.apigw.helper import Definition

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFINITION_FILE = PROJECT_ROOT / "support-files" / "bk-cmsi-apigateway" / "definition.yaml"
LOAD_SETTINGS = "from bkcmsi.config import settings; print(settings.BK_ADMIN_USERNAME)"


def _load_bk_admin_username(**overrides):
    env = {k: v for k, v in os.environ.items() if k not in ("BK_ADMIN_USERNAME", "ENABLE_MULTI_TENANT_MODE")}
    env.update(overrides)
    completed = subprocess.run(
        [sys.executable, "-c", LOAD_SETTINGS],
        cwd=PROJECT_ROOT,
        env=env,
        capture_output=True,
        text=True,
        check=True,
    )
    return completed.stdout.strip()


@pytest.mark.parametrize("multi_tenant", ["true", "false"])
def test_injected_value_takes_precedence(multi_tenant):
    assert (
        _load_bk_admin_username(BK_ADMIN_USERNAME="bk_admin_x1y2z3", ENABLE_MULTI_TENANT_MODE=multi_tenant)
        == "bk_admin_x1y2z3"
    )


def test_multi_tenant_defaults_to_bk_admin():
    assert _load_bk_admin_username(ENABLE_MULTI_TENANT_MODE="true") == "bk_admin"


def test_non_multi_tenant_defaults_to_admin():
    assert _load_bk_admin_username(ENABLE_MULTI_TENANT_MODE="false") == "admin"


def test_gateway_maintainers_use_bk_admin_username(settings):
    settings.BK_ADMIN_USERNAME = "bk_admin_x1y2z3"

    definition = Definition.load_from(DEFINITION_FILE, {"settings": settings, "environ": os.environ, "data": {}})

    assert definition.loaded["apigateway"]["maintainers"] == ["bk_admin_x1y2z3"]
