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

import logging

from django.conf import settings
from rest_framework import permissions

from bkcmsi.common.local import local

from .constants import DEFAULT_TENANT_ID

logger = logging.getLogger(__name__)


class OpenApiV1Permission(permissions.BasePermission):
    """仅验证来自于网关的请求"""

    message = "This API must be accessed via the API gateway with the X-Bk-Tenant-Id header"

    def has_permission(self, request, view):
        # openapi 的请求来源必须是网关，此时经过网关的中间件（所有都开启了应用认证）, 请求中会注入 app 对象
        if not hasattr(request, "app"):
            logger.debug(
                "[request_id=%s] call OpenApiV1Permission has_permission, no request.app, rejected",
                local.request_id,
            )
            return False

        if settings.ENABLE_MULTI_TENANT_MODE:
            tenant_id = request.headers.get("X-Bk-Tenant-Id", None)
            if tenant_id is None:
                logger.debug(
                    "[request_id=%s] call OpenApiV1Permission has_permission, no tenant_id, rejected",
                    local.request_id,
                )
                return False
            request.tenant_id = tenant_id
        else:
            request.tenant_id = DEFAULT_TENANT_ID

        logger.debug(
            "[request_id=%s] call OpenApiV1Permission has_permission, tenant_id=%s",
            local.request_id,
            request.tenant_id,
        )

        return True
