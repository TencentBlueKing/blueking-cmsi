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
from dataclasses import FrozenInstanceError

import pytest

from bkcmsi.components.bk_user import BkUserProfile, call_bk_user_api, get_user_detail_infos


class TestBkUserProfile:
    def test_from_api_maps_bk_user_fields(self):
        profile = BkUserProfile.from_api(
            {
                "bk_username": "user_a",
                "data_source_id": 1,
                "login_name": "zhangsan",
                "email": "zhangsan@example.com",
                "phone": "13800138000",
                "phone_country_code": "86",
                "wx_userid": "zs_wx",
            }
        )

        assert profile == BkUserProfile(
            username="user_a",
            data_source_id=1,
            login_name="zhangsan",
            email="zhangsan@example.com",
            phone="13800138000",
            phone_country_code="86",
            wx_userid="zs_wx",
        )

    def test_from_api_treats_missing_and_null_contacts_as_empty(self):
        profile = BkUserProfile.from_api({"bk_username": "user_b", "data_source_id": 2, "email": None})

        assert profile.email == ""
        assert profile.phone == ""
        assert profile.wx_userid == ""

    def test_profile_is_immutable(self):
        with pytest.raises(FrozenInstanceError):
            BkUserProfile(username="user_a", data_source_id=1).email = "changed"


def test_get_user_detail_infos_indexes_profiles_by_username(mocker):
    get_user_detail_infos.cache.clear()
    call_api = mocker.patch(
        "bkcmsi.components.bk_user.call_bk_user_api",
        return_value=[
            {"bk_username": "user_a", "data_source_id": 1, "email": "a@example.com"},
            {"bk_username": "user_b", "data_source_id": 2, "login_name": "lisi"},
        ],
    )

    profiles = get_user_detail_infos("tenant_a", "user_a,user_b")
    get_user_detail_infos.cache.clear()

    assert profiles == {
        "user_a": BkUserProfile(username="user_a", data_source_id=1, email="a@example.com"),
        "user_b": BkUserProfile(username="user_b", data_source_id=2, login_name="lisi"),
    }
    assert call_api.call_args.args[2] == {"bk_usernames": "user_a,user_b"}
    assert call_api.call_args.args[3] == "tenant_a"


def test_call_bk_user_api_masks_app_secret_in_debug_logs(settings, mocker, caplog):
    settings.BK_APP_CODE = "bk_cmsi"
    settings.BK_APP_SECRET = "bk-user-secret"
    http_func = mocker.Mock(return_value=(True, {"data": []}))

    with caplog.at_level(logging.DEBUG, logger="component"):
        call_bk_user_api("api/v3/open/tenant/users/", http_func, {"bk_usernames": "alice"}, "default")

    sent_auth = json.loads(http_func.call_args.kwargs["headers"]["X-Bkapi-Authorization"])
    assert sent_auth["bk_app_secret"] == "bk-user-secret"
    assert "bk-user-secret" not in caplog.text
    assert "bk_cmsi" in caplog.text
