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

"""
WSGI config for project.

It exposes the WSGI callable as a module-level variable named ``application``.

For more information on this file, see
https://docs.djangoproject.com/en/1.11/howto/deployment/wsgi/
"""

import os

import django
from django.core.handlers.wsgi import WSGIHandler

from bkcmsi.monitoring.tracing.otel import setup_by_settings

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "bkcmsi.config.settings")

django.setup(set_prefix=False)
# 必须在 WSGIHandler() 加载 middleware 之前完成 OTel 初始化，确保 DjangoInstrumentor 注入的中间件生效
setup_by_settings()

application = WSGIHandler()
