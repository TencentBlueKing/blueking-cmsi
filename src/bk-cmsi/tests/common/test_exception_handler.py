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

from rest_framework.exceptions import MethodNotAllowed, NotAuthenticated, Throttled, ValidationError

from bkcmsi.common.error_codes import error_codes
from bkcmsi.common.exception_handler import custom_exception_handler
from bkcmsi.utils.std_error import APIError
from tests.render import render_json


class TestErrorCodes:
    def test_formatted_error_keeps_declared_category(self):
        error = error_codes.CHANNEL_CUSTOMIZED.f("custom message")

        assert error.code == "CHANNEL_CUSTOMIZED"
        assert error.code_category == "FAILED_PRECONDITION"
        assert error.status_code == 400

    def test_formatted_error_keeps_details_in_a_new_list(self):
        error = error_codes.SEND_FAILED
        error.details = [{"adapter_id": "builtin"}]

        formatted = error.f("boom")
        formatted.details.append({"adapter_id": "tof"})

        assert formatted.code_category == "INTERNAL"
        assert formatted.message == "Failed to send to some or all receivers: boom"
        assert error.details == [{"adapter_id": "builtin"}]


class TestCustomExceptionHandler:
    def test_detailed_api_error_appends_existing_details_after_business_code(self):
        error = APIError(
            code="SEND_FAILED",
            message="partial failure",
            status_code=500,
            details=[{"adapter_id": "builtin", "code": "CONFIG_ERROR"}],
            data={"failed": ["u2"]},
            code_category="INTERNAL",
        )

        assert render_json(custom_exception_handler(error, {})) == {
            "error": {
                "code": "INTERNAL",
                "message": "partial failure",
                "system": "bk-cmsi",
                "details": [
                    {"code": "SEND_FAILED", "message": ""},
                    {"adapter_id": "builtin", "code": "CONFIG_ERROR"},
                ],
                "data": {"failed": ["u2"]},
            }
        }

    def test_detailed_api_error_envelope(self):
        exc = APIError(
            code="INVALID_RECEIVER",
            message="bad receiver",
            status_code=400,
            details=[{"username": "ghost"}],
            data={"failed": ["ghost"]},
            code_category="INVALID_REQUEST",
        )

        response = custom_exception_handler(exc, {})

        assert response.status_code == 400
        assert render_json(response) == {
            "error": {
                "code": "INVALID_REQUEST",
                "message": "bad receiver",
                "system": "bk-cmsi",
                "details": [{"code": "INVALID_RECEIVER", "message": ""}, {"username": "ghost"}],
                "data": {"failed": ["ghost"]},
            }
        }

    def test_validation_error_envelope(self):
        response = custom_exception_handler(ValidationError({"title": ["required"]}), {})

        assert response.status_code == 400
        assert render_json(response)["error"]["code"] == "INVALID_ARGUMENT"
        assert render_json(response)["error"]["details"] == [{"code": "INVALID_ARGUMENT", "message": ""}]
        assert isinstance(render_json(response)["error"]["data"], dict)

    def test_throttled_uses_ratelimit_category(self):
        response = custom_exception_handler(Throttled(wait=30), {})

        assert response.status_code == 429
        assert render_json(response)["error"]["code"] == "RATELIMIT_EXCEED"

    def test_method_not_allowed_uses_invalid_argument_category(self):
        response = custom_exception_handler(MethodNotAllowed("DELETE"), {})

        assert response.status_code == 405
        assert render_json(response)["error"]["code"] == "INVALID_ARGUMENT"
        assert render_json(response)["error"]["details"][0]["code"] == "METHOD_NOT_ALLOWED"

    def test_not_authenticated_uses_unauthenticated_category(self):
        response = custom_exception_handler(NotAuthenticated(), {})

        assert response.status_code == 401
        assert render_json(response)["error"]["code"] == "UNAUTHENTICATED"

    def test_unhandled_error_does_not_leak_exception_message(self):
        response = custom_exception_handler(RuntimeError("password=s3cret"), {})

        assert response.status_code == 500
        assert render_json(response)["error"]["code"] == "INTERNAL"
        assert render_json(response)["error"]["details"][0]["code"] == "SYSTEM_ERROR"
        assert "s3cret" not in str(render_json(response)["error"]["message"])
