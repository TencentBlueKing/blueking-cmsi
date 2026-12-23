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

from http import HTTPStatus

from blue_krill.data_types.enum import EnumField, StrStructuredEnum
from django.utils.translation import gettext_lazy as _

from bkcmsi.utils.std_error import ErrorCode


class ErrorCodeCategoryEnum(StrStructuredEnum):
    """蓝鲸统一错误大类，作为响应中的 error.code"""

    # 400
    INVALID_ARGUMENT = EnumField("INVALID_ARGUMENT", label=_("参数不符合格式"))
    INVALID_REQUEST = EnumField("INVALID_REQUEST", label=_("参数符合格式但不符合业务规则"))
    FAILED_PRECONDITION = EnumField("FAILED_PRECONDITION", label=_("当前系统状态无法执行请求"))
    # 401
    UNAUTHENTICATED = EnumField("UNAUTHENTICATED", label=_("未提供身份认证凭证"))
    # 403
    NO_PERMISSION = EnumField("NO_PERMISSION", label=_("没有相关权限"))
    # 404
    NOT_FOUND = EnumField("NOT_FOUND", label=_("资源不存在"))
    # 429
    RATELIMIT_EXCEED = EnumField("RATELIMIT_EXCEED", label=_("超过频率限制"))
    RESOURCE_EXHAUSTED = EnumField("RESOURCE_EXHAUSTED", label=_("资源配额不足"))
    # 500
    INTERNAL = EnumField("INTERNAL", label=_("服务器内部错误"))
    UNKNOWN = EnumField("UNKNOWN", label=_("服务器未知错误"))
    # 501
    NOT_IMPLEMENTED = EnumField("NOT_IMPLEMENTED", label=_("功能未实现"))


class ErrorCodes:
    # 通用
    INVALID_ARGUMENT = ErrorCode(
        "Invalid argument",
        code_category=ErrorCodeCategoryEnum.INVALID_ARGUMENT,
        status_code=HTTPStatus.BAD_REQUEST,
    )
    UNAUTHENTICATED = ErrorCode(
        "Authentication credentials were not provided",
        code_category=ErrorCodeCategoryEnum.UNAUTHENTICATED,
        status_code=HTTPStatus.UNAUTHORIZED,
    )
    NO_PERMISSION = ErrorCode(
        "Permission denied",
        code_category=ErrorCodeCategoryEnum.NO_PERMISSION,
        status_code=HTTPStatus.FORBIDDEN,
    )
    NOT_FOUND = ErrorCode(
        "Resource not found",
        code_category=ErrorCodeCategoryEnum.NOT_FOUND,
        status_code=HTTPStatus.NOT_FOUND,
    )
    METHOD_NOT_ALLOWED = ErrorCode(
        "Method not allowed",
        code_category=ErrorCodeCategoryEnum.INVALID_ARGUMENT,
        status_code=HTTPStatus.METHOD_NOT_ALLOWED,
    )
    RATELIMIT_EXCEED = ErrorCode(
        "Rate limit exceeded",
        code_category=ErrorCodeCategoryEnum.RATELIMIT_EXCEED,
        status_code=HTTPStatus.TOO_MANY_REQUESTS,
    )
    SYSTEM_ERROR = ErrorCode(
        "System error",
        code_category=ErrorCodeCategoryEnum.INTERNAL,
        status_code=HTTPStatus.INTERNAL_SERVER_ERROR,
    )

    # 调用外部系统 API
    REMOTE_REQUEST_ERROR = ErrorCode(
        "Failed to call third-party API",
        code_category=ErrorCodeCategoryEnum.INTERNAL,
        status_code=HTTPStatus.INTERNAL_SERVER_ERROR,
    )

    # 发送
    ALL_RECEIVERS_FILTERED = ErrorCode(
        "All receivers are protected users that the current app is not allowed to send to",
        code_category=ErrorCodeCategoryEnum.INVALID_REQUEST,
        status_code=HTTPStatus.BAD_REQUEST,
    )
    QUOTA_EXCEEDED = ErrorCode(
        "Sending quota exceeded",
        code_category=ErrorCodeCategoryEnum.RESOURCE_EXHAUSTED,
        status_code=HTTPStatus.TOO_MANY_REQUESTS,
    )
    CALL_CUSTOM_CHANNEL_FAILED = ErrorCode(
        "Failed to call the custom channel",
        code_category=ErrorCodeCategoryEnum.INTERNAL,
        status_code=HTTPStatus.INTERNAL_SERVER_ERROR,
    )

    # 收件人的具体失败原因（plugins.constants.RecipientFailureReason）只出现在 details 的适配器明细中
    INVALID_RECEIVER = ErrorCode(
        "Invalid receiver",
        code_category=ErrorCodeCategoryEnum.INVALID_REQUEST,
        status_code=HTTPStatus.BAD_REQUEST,
    )
    SEND_FAILED = ErrorCode(
        "Failed to send to some or all receivers",
        code_category=ErrorCodeCategoryEnum.INTERNAL,
        status_code=HTTPStatus.INTERNAL_SERVER_ERROR,
    )

    # 渠道：租户的渠道配置不满足请求的前置条件；服务本身正常，不计入服务端错误
    CHANNEL_NOT_CONFIGURED = ErrorCode(
        "Notification channel not configured",
        code_category=ErrorCodeCategoryEnum.FAILED_PRECONDITION,
        status_code=HTTPStatus.BAD_REQUEST,
    )
    CHANNEL_DISABLED = ErrorCode(
        "Notification channel disabled",
        code_category=ErrorCodeCategoryEnum.FAILED_PRECONDITION,
        status_code=HTTPStatus.BAD_REQUEST,
    )
    CHANNEL_CUSTOMIZED = ErrorCode(
        "The operation is not supported by a custom channel",
        code_category=ErrorCodeCategoryEnum.FAILED_PRECONDITION,
        status_code=HTTPStatus.BAD_REQUEST,
    )

    # 微信
    GET_TOKEN_FAILED = ErrorCode(
        "Failed to get token",
        code_category=ErrorCodeCategoryEnum.INTERNAL,
        status_code=HTTPStatus.INTERNAL_SERVER_ERROR,
    )


# 实例化一个全局对象
error_codes = ErrorCodes()
