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

"""健康检查探针。

直接复用 blue-krill 提供的 Probe 抽象与具体实现，仅做配置注入。
"""

from blue_krill.monitoring.probe.base import DiagnosisReport
from blue_krill.monitoring.probe.mysql import MySQLConfig, MySQLProbe, transfer_django_db_settings
from django.conf import settings
from django.utils.module_loading import import_string


def get_default_probes():
    return [import_string(p) for p in settings.HEALTHZ_PROBES]


_db_default = settings.DATABASES["default"]
_is_mysql = _db_default.get("ENGINE", "").endswith("mysql")


class MysqlProbe(MySQLProbe):
    """MySQL 连通性探针。

    仅在使用 MySQL 引擎时执行真实检查；本地 sqlite 场景直接报告存活，
    避免因缺少连接配置而报错。
    """

    name = "bk-cmsi-mysql"
    config = (
        transfer_django_db_settings(_db_default)
        if _is_mysql
        else MySQLConfig(host="", port=0, user="", password="", database="")
    )

    if not _is_mysql:

        def report(self) -> DiagnosisReport:  # type: ignore[override]
            return DiagnosisReport(system_name=self.name)
