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

from bkcmsi.utils import log_scrubber
from bkcmsi.utils.log_scrubber import (
    MASK,
    register_sensitive_headers,
    sanitize_cookies,
    sanitize_data,
    sanitize_headers,
    sanitize_url,
)


def test_sanitize_headers_masks_sensitive_keys_without_mutating_original():
    headers = {
        "Content-Type": "application/json",
        "X-Request-Id": "req-1",
        "Authorization": "Bearer secret-jwt",
        "X-Partner-Signature": "sig-123",
        "X-Empty-Token": "",
        "X-Falsy-Token": 0,
    }

    assert sanitize_headers(None) is None
    assert sanitize_headers(headers) == {
        "Content-Type": "application/json",
        "X-Request-Id": "req-1",
        "Authorization": MASK,
        "X-Partner-Signature": MASK,
        "X-Empty-Token": "",
        "X-Falsy-Token": MASK,
    }
    assert headers["Authorization"] == "Bearer secret-jwt"


def test_sanitize_bkapi_authorization_preserves_app_code_and_fails_closed():
    valid = json.dumps({"bk_app_code": "bk_cmsi", "bk_app_secret": "real-secret"})
    sanitized = sanitize_headers({"X-Bkapi-Authorization": valid})

    assert sanitized is not None
    assert json.loads(sanitized["X-Bkapi-Authorization"]) == {
        "bk_app_code": "bk_cmsi",
        "bk_app_secret": MASK,
    }
    assert sanitize_headers({"X-Bkapi-Authorization": "not-json"}) == {"X-Bkapi-Authorization": MASK}


def test_sanitize_headers_supports_settings_and_dynamic_registration(settings, monkeypatch):
    monkeypatch.setattr(log_scrubber, "_registered_sensitive_headers", set())
    settings.LOG_SENSITIVE_KEYS = ["X-Env-Custom"]
    register_sensitive_headers(["X-Plugin-Cred"])

    assert sanitize_headers({"X-Env-Custom": "v1", "x-plugin-cred": "v2", "X-Other": "ok"}) == {
        "X-Env-Custom": MASK,
        "x-plugin-cred": MASK,
        "X-Other": "ok",
    }


def test_sanitize_cookies_masks_all_non_empty_values():
    assert sanitize_cookies(None) is None
    assert sanitize_cookies({"bk_token": "tok-1", "empty": ""}) == {"bk_token": MASK, "empty": ""}


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (
            "https://user:pass@example.com/send?access_token=tok&lang=zh",
            "https://user:***@example.com/send?access_token=%2A%2A%2A&lang=zh",
        ),
        (
            "https://example.com/users?bk_usernames=alice,bob",
            "https://example.com/users?bk_usernames=alice,bob",
        ),
    ],
)
def test_sanitize_url(raw, expected):
    assert sanitize_url(raw) == expected


def test_sanitize_data_masks_nested_fields_and_respects_max_depth():
    payload = {"corpid": "ww1", "nested": [{"corpsecret": "sec-1", "touser": "alice"}]}

    assert sanitize_data(payload) == {"corpid": "ww1", "nested": [{"corpsecret": MASK, "touser": "alice"}]}
    assert payload["nested"][0]["corpsecret"] == "sec-1"
    assert sanitize_data({"a": {"b": {"c": "v"}}}, max_depth=1) == {"a": {"b": MASK}}
