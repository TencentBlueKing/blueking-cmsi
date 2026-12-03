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


def test_request_exception_fails_with_error_message():
    session = MagicMock()
    session.request.side_effect = requests.exceptions.ConnectTimeout("timed out")

    ok, data = http_post("http://example.com/send", {"a": 1}, request_session=session)

    assert ok is False
    assert data == {"error": "timed out"}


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
