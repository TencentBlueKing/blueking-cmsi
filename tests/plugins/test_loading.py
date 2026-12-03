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

import importlib

import bkcmsi.plugins
from bkcmsi.plugins.registry import is_adapter_exists


def test_importing_plugins_does_not_scan_directories(mocker):
    listdir = mocker.patch("os.listdir")

    importlib.reload(bkcmsi.plugins)

    listdir.assert_not_called()


def test_plugins_config_ready_loads_directory_plugins(mocker):
    apps_module = importlib.import_module("bkcmsi.plugins.apps")
    load_plugins = mocker.patch.object(apps_module, "load_plugins")
    app_config = apps_module.PluginsConfig("bkcmsi.plugins", bkcmsi.plugins)

    app_config.ready()

    load_plugins.assert_called_once_with()


def test_builtin_adapter_is_registered_by_default():
    assert is_adapter_exists("builtin")
