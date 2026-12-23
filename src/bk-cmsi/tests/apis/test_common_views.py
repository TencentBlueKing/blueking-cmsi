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

import json

import pytest

from bkcmsi.api.v1.mixins import SendApiMixin
from bkcmsi.api.v1.serializers import SendWeixinInputSLZ
from bkcmsi.api.v1.views.send_mail import SendMailApi
from bkcmsi.api.v1.views.send_sms import SendSMSApi
from bkcmsi.api.v1.views.send_voice import SendVoiceApi
from bkcmsi.api.v1.views.send_weixin import SendWeixinApi
from bkcmsi.biz.sending.models import AdapterOutcome, DeliveryResult, ForwardResult, SendCommand, SendContext
from bkcmsi.common.error_codes import error_codes
from bkcmsi.common.exception_handler import custom_exception_handler
from bkcmsi.utils.std_error import APIError
from tests.render import render_json


def _respond(mocker, outcome, data=None):
    """以 outcome 作为发送服务的返回值（或抛出的异常）调用视图，异常经统一异常处理器渲染"""
    api = _make_send_api()
    _bind_passthrough_serializer(api)
    service = mocker.MagicMock()
    if isinstance(outcome, APIError):
        service.send.side_effect = outcome
    else:
        service.send.return_value = outcome
    api.send_service_class = mocker.MagicMock(return_value=service)
    try:
        return api._post(_make_post_request(data or {"receiver__username": ["user_a"]}))
    except APIError as exc:
        return custom_exception_handler(exc, {})


class TestProcessPhoneReceivers:
    def test_with_country_code(self):
        result = SendApiMixin._process_phone_receivers(["+86 13800138000"])
        assert result == [{"phone": "13800138000", "phone_country_code": "86"}]

    def test_without_plus_prefix(self):
        result = SendApiMixin._process_phone_receivers(["13800138000"])
        assert result == [{"phone": "13800138000", "phone_country_code": "86"}]

    def test_us_number(self):
        result = SendApiMixin._process_phone_receivers(["+1 6505551234"])
        assert result == [{"phone": "6505551234", "phone_country_code": "1"}]

    def test_custom_default_country_code(self):
        result = SendApiMixin._process_phone_receivers(["13800138000"], default_country_code="1")
        assert result == [{"phone": "13800138000", "phone_country_code": "1"}]

    def test_multiple_receivers(self):
        result = SendApiMixin._process_phone_receivers(["+86 13800138000", "+1 6505551234", "13900139000"])
        assert result == [
            {"phone": "13800138000", "phone_country_code": "86"},
            {"phone": "6505551234", "phone_country_code": "1"},
            {"phone": "13900139000", "phone_country_code": "86"},
        ]


class TestSendWeixinInput:
    def _message_data(self, payload):
        slz = SendWeixinInputSLZ(data=payload)
        slz.is_valid(raise_exception=True)
        return SendWeixinApi()._process_input_data(dict(slz.validated_data))

    def test_wecom_app_and_mp_url_are_passed_to_message_data(self):
        message_data = self._message_data(
            {
                "receiver": ["openid_a"],
                "message_data": {"heading": "h", "message": "m"},
                "wx_qy_agentid": "1000002",
                "wx_qy_corpsecret": "app-secret",
                "url": "https://example.com/alarm/1",
            }
        )

        assert message_data["wx_qy_agentid"] == "1000002"
        assert message_data["wx_qy_corpsecret"] == "app-secret"
        assert message_data["url"] == "https://example.com/alarm/1"

    def test_optional_fields_are_absent_when_not_given(self):
        message_data = self._message_data({"receiver": ["openid_a"], "message_data": {"heading": "h", "message": "m"}})

        assert message_data == {"heading": "h", "message": "m", "is_message_base64": False, "receiver": ["openid_a"]}


class _StubSendApi(SendApiMixin):
    channel_type = "mail"

    def _process_input_data(self, data):
        return data


def _make_send_api(tenant_id="tenant_a"):
    api = _StubSendApi()
    api.request = type(
        "FakeRequest",
        (),
        {"tenant_id": tenant_id, "headers": {}},
    )()
    return api


def _make_post_request(data, tenant_id="tenant_a", headers=None, app_code=""):
    # 线上请求必经网关鉴权，request.app 一定存在，因此这里始终构造网关应用对象
    request_app = type("FakeGatewayApp", (), {"bk_app_code": app_code})()
    return type(
        "FakePostRequest",
        (),
        {
            "tenant_id": tenant_id,
            "data": data,
            "headers": headers or {},
            "app": request_app,
        },
    )()


def _bind_passthrough_serializer(api):
    class _PassthroughSerializer:
        def __init__(self, data):
            self.validated_data = data

        def is_valid(self, raise_exception=True):
            return True

    api.get_serializer_class = lambda: _PassthroughSerializer


class TestSendApiMixinAbstractGuards:
    def test_channel_type_not_implemented(self):
        class _ChannelTypeNotImplementedApi(SendApiMixin):
            @property
            def channel_type(self):
                return super().channel_type

            def _process_input_data(self, data):
                return data

        api = _ChannelTypeNotImplementedApi()

        with pytest.raises(NotImplementedError, match="Subclasses must define channel_type"):
            _ = api.channel_type

    def test_process_input_data_not_implemented(self):
        class _ProcessInputNotImplementedApi(SendApiMixin):
            @property
            def channel_type(self):
                return "mail"

            def _process_input_data(self, data):
                return super()._process_input_data(data)

        api = _ProcessInputNotImplementedApi()

        with pytest.raises(NotImplementedError, match="Subclasses must implement _process_input_data"):
            api._process_input_data({})


class TestPostDelegation:
    def test_builds_command_and_delegates_to_application_service(self, mocker):
        api = _make_send_api()
        _bind_passthrough_serializer(api)
        request = _make_post_request(
            {
                "receiver__username": ["user_a"],
                "title": "hello",
                "app_code": "request-body-app",
            },
            tenant_id="tenant_x",
            headers={"X-Adapter-Token": "secret"},
            app_code="bk-monitor",
        )
        service = mocker.MagicMock()
        service.send.return_value = DeliveryResult(channel_id=1, outcomes=[AdapterOutcome("builtin", ["user_a"])])
        api.send_service_class = mocker.MagicMock(return_value=service)

        response = api._post(request)

        assert response.status_code == 200
        service.send.assert_called_once_with(
            SendCommand(
                tenant_id="tenant_x",
                channel_type="mail",
                message_data={"title": "hello", "app_code": "request-body-app"},
                usernames=["user_a"],
            ),
            SendContext(
                request_headers={"X-Adapter-Token": "secret"},
                app_code="bk-monitor",
            ),
        )

    @pytest.mark.parametrize(
        ("api_class", "data"),
        [
            (_StubSendApi, {"receiver": ["a@example.com"], "receiver__username": ["user_a"]}),
            (
                SendWeixinApi,
                {"message_data": {"message": "hi"}, "receiver": ["openid_a"], "receiver__username": ["user_a"]},
            ),
        ],
    )
    def test_receiver_takes_precedence_over_receiver_username(self, mocker, api_class, data):
        api = api_class()
        _bind_passthrough_serializer(api)
        service = mocker.MagicMock()
        service.send.return_value = DeliveryResult(channel_id=1, outcomes=[AdapterOutcome("builtin", ["a"])])
        api.send_service_class = mocker.MagicMock(return_value=service)

        api._post(_make_post_request(data))

        command = service.send.call_args.args[0]
        assert command.receivers
        assert command.usernames == []
        assert "receiver" not in command.message_data
        assert "receiver__username" not in command.message_data

    def test_empty_gateway_app_code_is_passed_through(self, mocker):
        api = _make_send_api()
        _bind_passthrough_serializer(api)
        request = _make_post_request({"receiver__username": ["user_a"]}, app_code="")
        service = mocker.MagicMock()
        service.send.return_value = DeliveryResult(channel_id=1, outcomes=[AdapterOutcome("builtin", ["user_a"])])
        api.send_service_class = mocker.MagicMock(return_value=service)

        api._post(request)

        send_context = service.send.call_args.args[1]
        assert send_context.app_code == ""

    @pytest.mark.parametrize(
        ("api_class", "channel_type"),
        [
            (SendMailApi, "mail"),
            (SendSMSApi, "sms"),
            (SendVoiceApi, "voice"),
            (SendWeixinApi, "weixin"),
        ],
    )
    def test_channel_success_response_contract_is_unchanged(self, mocker, api_class, channel_type):
        api = api_class()
        _bind_passthrough_serializer(api)
        api._process_input_data = lambda data: data
        request = _make_post_request({"receiver__username": ["user_a"]})
        service = mocker.MagicMock()
        service.send.return_value = DeliveryResult(channel_id=1, outcomes=[AdapterOutcome("builtin", ["user_a"])])
        api.send_service_class = mocker.MagicMock(return_value=service)

        response = api._post(request)

        assert response.status_code == 200
        assert render_json(response) == {
            "data": {
                "summary": {"total": 1, "succeeded": 1, "failed": 0},
                "message": "",
                "failed": [],
                "details": [],
            }
        }


class TestSendResponse:
    def test_partial_success_with_adapter_failure_returns_200_with_details(self, mocker):
        result = DeliveryResult(
            channel_id=1,
            outcomes=[
                AdapterOutcome("partner", [], {"user_b": "REQUEST_ERROR"}, "request failed"),
                AdapterOutcome("builtin", ["user_a"]),
            ],
        )

        response = _respond(mocker, result)

        assert response.status_code == 200
        assert render_json(response) == {
            "data": {
                "summary": {"total": 2, "succeeded": 1, "failed": 1},
                "message": "Failed to send to some or all receivers",
                "failed": ["user_b"],
                "details": [
                    {
                        "adapter_id": "partner",
                        "code": "REQUEST_ERROR",
                        "message": "request failed",
                        "failed": ["user_b"],
                    }
                ],
            }
        }

    def test_partial_success_with_invalid_receivers_returns_200_without_details(self, mocker):
        result = DeliveryResult(
            channel_id=1,
            outcomes=[AdapterOutcome("builtin", ["user_a"])],
            invalid_receivers=["ghost"],
        )

        response = _respond(mocker, result)

        assert response.status_code == 200
        assert render_json(response)["data"] == {
            "summary": {"total": 2, "succeeded": 1, "failed": 1},
            "message": "Invalid receiver",
            "failed": ["ghost"],
            "details": [],
        }

    def test_partial_success_hides_filtered_receivers(self, mocker):
        result = DeliveryResult(channel_id=1, outcomes=[AdapterOutcome("builtin", ["user-a"])])

        response = _respond(mocker, result, {"receiver__username": ["user-a", "admin"]})
        dumped = json.dumps(render_json(response))

        assert render_json(response)["data"]["summary"] == {"total": 1, "succeeded": 1, "failed": 0}
        assert "admin" not in dumped
        assert "filtered" not in dumped

    def test_custom_channel_success_preserves_response_contract(self, mocker):
        result = ForwardResult(channel_id=1, response={"result": "ok"}, message="custom sent")

        response = _respond(mocker, result)

        assert response.status_code == 200
        assert render_json(response)["data"] == {"message": "custom sent", "custom_channel_response": {"result": "ok"}}

    def test_send_failure_is_rendered_by_exception_handler(self, mocker):
        error = error_codes.INVALID_RECEIVER.set_data({"failed": ["ghost"]})

        response = _respond(mocker, error)

        assert response.status_code == 400
        assert render_json(response) == {
            "error": {
                "code": "INVALID_REQUEST",
                "message": "Invalid receiver",
                "system": "bk-cmsi",
                "details": [{"code": "INVALID_RECEIVER", "message": ""}],
                "data": {"failed": ["ghost"]},
            }
        }

    def test_channel_resolution_failure_preserves_response_contract(self, mocker):
        response = _respond(mocker, error_codes.CHANNEL_NOT_CONFIGURED)

        assert response.status_code == 400
        body = render_json(response)
        assert body["error"]["code"] == "FAILED_PRECONDITION"
        assert body["error"]["details"] == [{"code": "CHANNEL_NOT_CONFIGURED", "message": ""}]
        assert body["error"]["data"] == {}
