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

from blue_krill.web.drf_utils import stringify_validation_error
from django.core.exceptions import PermissionDenied as DjangoPermissionDenied
from django.http import Http404
from rest_framework.exceptions import (
    APIException,
    AuthenticationFailed,
    MethodNotAllowed,
    NotAcceptable,
    NotAuthenticated,
    NotFound,
    ParseError,
    PermissionDenied,
    Throttled,
    UnsupportedMediaType,
    ValidationError,
)
from rest_framework.response import Response
from rest_framework.utils.serializer_helpers import ReturnList
from rest_framework.views import set_rollback

from bkcmsi.utils.std_error import APIError

from .error_codes import error_codes

logger = logging.getLogger(__name__)


def one_line_error(error: ValidationError) -> str:
    """Extract one line error from ValidationError"""
    try:
        # 处理 many=True 场景，找出第几个数据出现的错误
        if isinstance(error.detail, (ReturnList, list, tuple)):
            for index, err in enumerate(error.detail):
                if isinstance(err, dict) and err:
                    return f"index={index}, {stringify_validation_error(ValidationError(err))[0]}"

        return stringify_validation_error(error)[0]
    except Exception:  # pylint: disable=broad-except
        logger.exception("Error getting one line error from %s", error)
        return "format error message failed"


def custom_exception_handler(exc, context):
    """
    Use a standard error response instead of REST Framework's default behaviour
    {
      "code": "ERROR_CODE_CATEGORY",
      "message": "error message",
      "system": "current system",
      "data": {...},  # Used to allow the caller to perform some corresponding actions based on this code
      "detail": [{code: "ERROR_CODE", "message": "", ...}]
    }
    """
    error = _to_api_error(exc)
    set_rollback()

    data = {
        "code": error.code_category,
        "message": error.message,
        "system": "bk-cmsi",
        "details": [{"code": error.code, "message": ""}, *error.details],
        "data": error.data or {},
    }
    return Response(data=data, status=error.status_code)


def _to_api_error(exc) -> APIError:
    """将异常统一转换为 APIError"""
    if isinstance(exc, APIError):
        return exc

    if isinstance(exc, ValidationError):
        return error_codes.INVALID_ARGUMENT.f(message=one_line_error(exc))

    # 与 DRF 默认处理器一致，先将 Django 原生异常转换为 DRF 异常
    if isinstance(exc, Http404):
        exc = NotFound(*exc.args)
    elif isinstance(exc, DjangoPermissionDenied):
        exc = PermissionDenied(*exc.args)

    if isinstance(exc, APIException):
        return _from_drf_exception(exc)

    logger.error("unhandled error occurred", exc_info=exc)
    # 未处理异常的信息可能含内部细节，只写日志，不返回给调用方
    return error_codes.SYSTEM_ERROR


def _from_drf_exception(exc: APIException) -> APIError:  # noqa: PLR0911
    message = str(exc.detail)
    if isinstance(exc, MethodNotAllowed):
        return error_codes.METHOD_NOT_ALLOWED.f(message=message, replace=True)

    if isinstance(exc, (NotAuthenticated, AuthenticationFailed)):
        return error_codes.UNAUTHENTICATED.f(message=message, replace=True)

    if isinstance(exc, PermissionDenied):
        return error_codes.NO_PERMISSION.f(message=message, replace=True)

    if isinstance(exc, NotFound):
        return error_codes.NOT_FOUND.f(message=message, replace=True)

    if isinstance(exc, Throttled):
        return error_codes.RATELIMIT_EXCEED.f(message=message, replace=True)

    if isinstance(exc, (ParseError, NotAcceptable, UnsupportedMediaType)):
        error = error_codes.INVALID_ARGUMENT.f(message=message, replace=True)
    else:
        error = error_codes.SYSTEM_ERROR.f(message=message, replace=True)
    # 状态码沿用 DRF 异常本身，如 406、415
    error.status_code = exc.status_code
    return error
