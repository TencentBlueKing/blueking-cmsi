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

import pytest

from bkcmsi.utils.log_scrubber import (
    MASK,
    mask_value,
    sanitize_data,
    sanitize_headers,
    sanitize_url,
)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("", ""),
        (None, None),
        ("short", MASK),
        ("12345678", MASK),
        ("123456789", "123***789"),
        ("Bearer secret-jwt", "Bea***jwt"),
        (0, MASK),
    ],
)
def test_mask_value(raw, expected):
    assert mask_value(raw) == expected


def test_sanitize_headers_masks_sensitive_keys_without_mutating_original():
    headers = {
        "Content-Type": "application/json",
        "X-Request-Id": "req-1",
        "Authorization": "Bearer secret-jwt",
        "X-Bkapi-Authorization": '{"bk_app_code": "bk_cmsi", "bk_app_secret": "real-secret"}',
        "X-Partner-Signature": "sig-123",
        "X-Empty-Token": "",
        "X-Falsy-Token": 0,
    }

    assert sanitize_headers(None) is None
    assert sanitize_headers(headers) == {
        "Content-Type": "application/json",
        "X-Request-Id": "req-1",
        "Authorization": "Bea***jwt",
        "X-Bkapi-Authorization": '{"b***t"}',
        "X-Partner-Signature": MASK,
        "X-Empty-Token": "",
        "X-Falsy-Token": MASK,
    }
    assert headers["Authorization"] == "Bearer secret-jwt"


def test_sanitize_headers_supports_settings_log_sensitive_keys(settings):
    settings.LOG_SENSITIVE_KEYS = ["X-Env-Custom"]

    assert sanitize_headers({"X-Env-Custom": "v1", "X-Other": "ok"}) == {
        "X-Env-Custom": MASK,
        "X-Other": "ok",
    }


def test_sanitize_data_masks_nested_fields_and_respects_max_depth():
    payload = {"corpid": "ww1", "sig": "qcloud-sig", "nested": [{"corpsecret": "sec-1", "touser": "alice"}]}

    assert sanitize_data(payload) == {
        "corpid": "ww1",
        "sig": "qcl***sig",
        "nested": [{"corpsecret": MASK, "touser": "alice"}],
    }
    assert payload["nested"][0]["corpsecret"] == "sec-1"
    assert sanitize_data({"a": {"b": {"c": "v"}}}, max_depth=1) == {"a": {"b": MASK}}


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("https://example.com/send", "https://example.com/send"),
        ("https://example.com/send?access_token=tok&x=1#frag", "https://example.com/send"),
        ("https://user:p@ss@example.com:8443/path", "https://example.com:8443/path"),
        ("https://[::1]:8443/a%20b?x=1", "https://[::1]:8443/a%20b"),
        ("/cgi-bin/gettoken?corpid=ww1&corpsecret=sec-1", "/cgi-bin/gettoken"),
        ("https://[invalid/path?key=secret", MASK),
    ],
)
def test_sanitize_url(raw, expected):
    assert sanitize_url(raw) == expected
