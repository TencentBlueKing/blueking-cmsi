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

from prometheus_client import multiprocess

PROMETHEUS_MULTIPROC_DIR = "PROMETHEUS_MULTIPROC_DIR"


def child_exit(server, worker) -> None:
    # 未配置多进程目录时 mark_process_dead 会因 path=None 抛 TypeError，
    # 而 Gunicorn hook 异常会导致 master 退出，因此这里必须静默返回。
    if not os.environ.get(PROMETHEUS_MULTIPROC_DIR):
        return
    multiprocess.mark_process_dead(worker.pid)
