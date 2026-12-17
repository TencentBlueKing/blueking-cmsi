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
from dataclasses import dataclass

from cachetools import TTLCache, cached
from django.conf import settings

from bkcmsi.common.error_codes import error_codes
from bkcmsi.common.local import local
from bkcmsi.components.http import http_get
from bkcmsi.utils.log_scrubber import sanitize_data, sanitize_headers, sanitize_url

logger = logging.getLogger("component")


@dataclass(frozen=True)
class BkUserProfile:
    """bk-user 中一个用户的数据源与联系方式"""

    username: str
    data_source_id: int
    login_name: str = ""
    email: str = ""
    phone: str = ""
    phone_country_code: str = ""
    wx_userid: str = ""

    @classmethod
    def from_api(cls, data: dict) -> "BkUserProfile":
        return cls(
            username=data["bk_username"],
            data_source_id=data["data_source_id"],
            login_name=data.get("login_name") or "",
            email=data.get("email") or "",
            phone=data.get("phone") or "",
            phone_country_code=data.get("phone_country_code") or "",
            wx_userid=data.get("wx_userid") or "",
        )


def call_bk_user_api(path, func, data, tenant_id: str):
    headers = {
        "Content-Type": "application/json",
        "X-Bkapi-Authorization": json.dumps(
            {"bk_app_code": settings.BK_APP_CODE, "bk_app_secret": settings.BK_APP_SECRET}
        ),
        "X-Bk-Tenant-Id": tenant_id,
    }
    url = f"{settings.BK_USER_API_URL}/prod/{path}"
    if logger.isEnabledFor(logging.DEBUG):
        logger.debug(
            "[request_id=%s] call_bk_user_api: url=%s, headers=%s, data=%s, timeout=%s",
            local.request_id,
            sanitize_url(url),
            sanitize_headers(headers),
            sanitize_data(data),
            10,
        )

    ok, resp_json = func(url, headers=headers, data=data, timeout=10)
    if not ok:
        raise error_codes.REMOTE_REQUEST_ERROR.f(f"failed to call bk_user api, error: {resp_json['error']}")
    return resp_json["data"]


@cached(cache=TTLCache(maxsize=1000, ttl=60 * 10))
def get_user_detail_infos(tenant_id: str, usernames: str) -> dict[str, BkUserProfile]:
    """
    获取用户详情（含 data_source_id、login_name、联系方式），按 bk_username 索引

    GET /api/v3/open/tenant/users/-/contact-profiles/
    Params: bk_usernames=user_a,user_b
    Response.data: [
        {
            "bk_username": "xxx",
            "login_name": "zhangsan",
            "data_source_id": 1,
            "phone": "13800138000",
            "phone_country_code": "86",
            "email": "zhangsan@example.com",
            "wx_userid": "zs_wx"
        }
    ]
    """
    path = "api/v3/open/tenant/users/-/contact-profiles/"
    # Note: bk_usernames 上限为 100
    data = call_bk_user_api(path, http_get, {"bk_usernames": usernames}, tenant_id)
    return {user["bk_username"]: BkUserProfile.from_api(user) for user in data}
