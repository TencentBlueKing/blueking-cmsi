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

os.environ.setdefault("BKPAAS_APP_ID", "test")
os.environ.setdefault("BK_APP_SECRET", "test-secret")
os.environ.setdefault("BK_API_URL_TMPL", "http://localhost/{api_name}")
os.environ.setdefault("IS_LOCAL", "True")
os.environ.setdefault("DEBUG", "True")
os.environ.setdefault(
    "BKPAAS_DEFAULT_PREALLOCATED_URLS",
    '{"stag":"http://localhost:8000","prod":"http://localhost:8000"}',
)
os.environ.setdefault("BKPAAS_ENVIRONMENT", "stag")
# 测试套件固定走原有环境变量配置，避免外部环境意外打开 KMS。
os.environ["ENABLE_KMS"] = "false"
# Fernet 需要 32 字节 url-safe base64；这里用全 A 占位
os.environ.setdefault("BKKRILL_ENCRYPT_SECRET_KEY", "A" * 43 + "=")

import fakeredis

from bkcmsi.config.settings import *  # noqa: F401,F403  # pylint: disable=wildcard-import,unused-wildcard-import

# 测试不依赖真实 Redis：Redis 缓存走进程内的 fakeredis。
CACHES["redis"]["OPTIONS"]["CONNECTION_POOL_KWARGS"]["connection_class"] = fakeredis.FakeRedisConnection  # noqa: F405

# 测试隔离：关闭规则短缓存，避免用例创建规则后读到旧匹配结果。
QUOTA_RULE_CACHE_TTL = 0

# 测试默认不创建后台 Trace 导出线程。
ENABLE_OTEL_TRACE = False
