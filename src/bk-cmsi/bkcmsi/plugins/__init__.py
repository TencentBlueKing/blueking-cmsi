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

from importlib import import_module
from pathlib import Path


def load_plugins():
    plugins_dir = Path(__file__).resolve().parent
    for plugin_dir in plugins_dir.iterdir():
        if not (plugin_dir / "__init__.py").is_file():
            continue

        # NOTE: 需要先在各个插件的 __init__.py 文件中调用 register_adapter 注册插件
        import_module(f"bkcmsi.plugins.{plugin_dir.name}")
