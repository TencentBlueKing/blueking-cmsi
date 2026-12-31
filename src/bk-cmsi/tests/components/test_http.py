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
import logging
from unittest.mock import MagicMock

import pytest
import requests

from bkcmsi.components.http import http_delete, http_get, http_patch, http_post, http_put


def _session(status_code=200, content=b'{"result": "ok"}'):
    response = MagicMock(status_code=status_code, content=content, text=content.decode())
    response.json.side_effect = lambda: json.loads(content)
    session = MagicMock()
    session.request.return_value = response
    return session


@pytest.mark.parametrize("status_code", [200, 201, 202])
def test_2xx_with_json_body_succeeds(status_code):
    ok, data = http_post("http://example.com/send", {"a": 1}, request_session=_session(status_code))

    assert ok is True
    assert data == {"result": "ok"}


def test_2xx_with_empty_body_succeeds_with_empty_dict():
    ok, data = http_post("http://example.com/send", {"a": 1}, request_session=_session(204, b""))

    assert ok is True
    assert data == {}


def test_non_2xx_fails_with_status_in_error():
    ok, data = http_post("http://example.com/send", {"a": 1}, request_session=_session(500, b"boom"))

    assert ok is False
    assert "status_code is 500, not 2xx" in data["error"]


def test_non_json_body_fails_instead_of_raising():
    ok, data = http_post("http://example.com/send", {"a": 1}, request_session=_session(200, b"<html>"))

    assert ok is False
    assert "not json" in data["error"]


def test_request_exception_fails_with_error_message(caplog):
    session = MagicMock()
    session.request.side_effect = requests.exceptions.ConnectTimeout("timed out")

    with caplog.at_level(logging.ERROR, logger="component"):
        ok, data = http_post(
            "https://example.com/send?access_token=url-secret",
            {"secret": "body-secret"},
            request_session=session,
        )

    assert ok is False
    assert data == {"error": "timed out"}
    assert "POST https://example.com/send" in caplog.text
    assert "url-secret" not in caplog.text
    assert "body-secret" not in caplog.text


def test_get_sends_data_as_query_params():
    session = _session()

    http_get("http://example.com/users", {"bk_usernames": "a,b"}, request_session=session)

    method, url = session.request.call_args.args
    assert (method, url) == ("GET", "http://example.com/users")
    assert session.request.call_args.kwargs["params"] == {"bk_usernames": "a,b"}


def test_post_sends_data_as_json_body_with_request_id():
    session = _session()

    http_post("http://example.com/send", {"a": 1}, request_session=session)

    kwargs = session.request.call_args.kwargs
    assert kwargs["json"] == {"a": 1}
    assert "X-Request-Id" in kwargs["headers"]


def test_post_with_files_sends_multipart_without_json_content_type():
    session = _session()

    http_post(
        "http://example.com/upload",
        headers={"Content-Type": "application/json", "x-rio-paasid": "p"},
        files={"title": (None, "hello")},
        request_session=session,
    )

    kwargs = session.request.call_args.kwargs
    assert kwargs["files"] == {"title": (None, "hello")}
    assert "json" not in kwargs
    assert "Content-Type" not in kwargs["headers"]
    assert kwargs["headers"]["x-rio-paasid"] == "p"


@pytest.mark.parametrize(("func", "method"), [(http_put, "PUT"), (http_patch, "PATCH"), (http_delete, "DELETE")])
def test_write_methods_send_data_as_json_body(func, method):
    session = _session()

    ok, _ = func("http://example.com/item/1", {"a": 1}, request_session=session)

    assert ok is True
    assert session.request.call_args.args[0] == method
    assert session.request.call_args.kwargs["json"] == {"a": 1}


def test_debug_log_masks_sensitive_fields_without_altering_request(caplog):
    session = _session(content=b'{"access_token": "resp-secret", "errcode": 0}')
    headers = {
        "Authorization": "Bearer secret-jwt",
        "X-Bkapi-Authorization": json.dumps({"bk_app_code": "bk_cmsi", "bk_app_secret": "app-secret"}),
    }

    with caplog.at_level(logging.DEBUG, logger="component"):
        ok, resp_data = http_post(
            "https://example.com/send",
            data={"corpid": "ww1", "corpsecret": "body-secret"},
            headers=headers,
            cookies={"bk_token": "cookie-secret"},
            request_session=session,
        )

    assert ok is True
    assert resp_data["access_token"] == "resp-secret"
    sent = session.request.call_args
    assert sent.kwargs["headers"]["Authorization"] == "Bearer secret-jwt"
    assert sent.kwargs["cookies"] == {"bk_token": "cookie-secret"}
    assert sent.kwargs["json"]["corpsecret"] == "body-secret"

    for secret in ("secret-jwt", "app-secret", "body-secret", "cookie-secret", "resp-secret"):
        assert secret not in caplog.text
    assert "Bea***jwt" in caplog.text
    assert "ww1" in caplog.text


def test_error_log_masks_sensitive_data(caplog):
    with caplog.at_level(logging.ERROR, logger="component"):
        ok, _ = http_get(
            "https://example.com/token",
            {"appid": "wx1", "secret": "body-secret"},
            request_session=_session(status_code=502, content=b"boom"),
        )

    assert ok is False
    assert "GET https://example.com/token" in caplog.text
    assert "body-secret" not in caplog.text
    assert "wx1" in caplog.text
    assert "boom" in caplog.text


@pytest.mark.parametrize(("status_code", "content"), [(200, b'{"result": "ok"}'), (502, b"boom"), (200, b"<html>")])
def test_logs_omit_url_query_without_altering_request(caplog, mocker, status_code, content):
    mocker.patch("bkcmsi.components.http.SLOW_REQUEST_LATENCY_MS", -1)
    session = _session(status_code=status_code, content=content)
    url = "https://user:pass@example.com/send?access_token=url-secret&x=1#frag"

    with caplog.at_level(logging.DEBUG, logger="component"):
        http_post(url, {"a": 1}, request_session=session)

    assert session.request.call_args.args == ("POST", url)
    assert "http slow request! POST https://example.com/send" in caplog.text
    for part in ("user:pass", "access_token", "url-secret", "x=1", "#frag"):
        assert part not in caplog.text


def test_invalid_url_returns_failure_instead_of_raising():
    ok, data = http_get("https://[invalid/path?token=private-value", {})

    assert ok is False
    assert "error" in data
