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

import datetime
import hashlib
import json
import logging
from abc import ABC, abstractmethod
from typing import Tuple

from django.core.cache import caches
from django.utils import timezone
from django.utils.encoding import force_str

from bkcmsi.apps.weixin.models import WeixinMpAccessToken
from bkcmsi.common.local import local
from bkcmsi.components.http import http_get, http_post
from bkcmsi.plugins.models import Address
from bkcmsi.utils.log import get_logger_func

from .base import BuiltinBaseChannelHandler
from .exceptions import BuiltinConfigError, BuiltinWeixinApiError

logger = logging.getLogger("component")


class BuiltinWeixinChannelHandler(BuiltinBaseChannelHandler):
    def handle(self, settings: dict, receivers: list[Address], message_data: dict) -> dict:
        client = get_weixin_client(settings)
        message = client.send_message([receiver.value for receiver in receivers], message_data)
        return {"message": message}


class WeixinClient(ABC):
    def __init__(self, settings: dict):
        self.settings = settings

    @abstractmethod
    def get_token(self, need_refresh: bool = False) -> dict:
        """返回 {"access_token": ..., "expires_in": ...}；失败时 raise BuiltinAdapterError"""

    @abstractmethod
    def send_message(self, receivers: list[str], data: dict) -> str:
        pass


class WeixinQYClient(WeixinClient):
    # TODO: Redis 缓存的使用场景多起来后，需要考虑引入 Cache 封装与集中
    #  登记 key 前缀的 CacheKeyPrefixEnum，避免各场景的 key 冲突
    token_cache_key_prefix = "weixin_qy_token"

    def __init__(self, settings: dict):
        super().__init__(settings)
        self.cache = caches["redis"]

    def get_token(self, need_refresh: bool = False, custom_corp_secret: str = "") -> dict:
        corp_id = self.settings.get("corp_id")
        corp_secret = custom_corp_secret or self.settings.get("corp_secret")
        if not (corp_id and corp_secret):
            raise BuiltinConfigError("corp_id and corp_secret are required")

        cache_key = self._token_cache_key(corp_id, corp_secret)
        if not need_refresh and (access_token := self.cache.get(cache_key)):
            return {"access_token": access_token, "expires_in": self.cache.ttl(cache_key)}

        token_info = self._fetch_token(corp_id, corp_secret)
        self.cache.set(cache_key, token_info["access_token"], timeout=token_info["expires_in"])
        return token_info

    def _token_cache_key(self, corp_id: str, corp_secret: str) -> str:
        # 同一 corp 下不同应用的 secret 对应不同 token；secret 只以摘要形式出现在 key 中
        secret_digest = hashlib.sha256(corp_secret.encode()).hexdigest()
        return f"{self.token_cache_key_prefix}:{corp_id}:{secret_digest}"

    def _fetch_token(self, corp_id: str, corp_secret: str) -> dict:
        kwargs = {
            "corpid": corp_id,
            "corpsecret": corp_secret,
        }
        logger.debug(
            "[request_id=%s] call WeixinQYClient https://qyapi.weixin.qq.com/cgi-bin/gettoken, corpid=%s",
            local.request_id,
            corp_id,
        )
        ok, resp_json = http_get("https://qyapi.weixin.qq.com/cgi-bin/gettoken", data=kwargs, timeout=30)

        get_logger_func(ok, logger)(
            "[request_id=%s] call WeixinQYClient https://qyapi.weixin.qq.com/cgi-bin/gettoken, ok=%s, response=%s",
            local.request_id,
            ok,
            resp_json,
        )
        if not ok:
            raise BuiltinWeixinApiError(resp_json.get("error", "call WeixinQYClient /cgi-bin/gettoken fail"))

        if resp_json.get("errcode") == 0:
            return {"access_token": resp_json.get("access_token"), "expires_in": resp_json.get("expires_in")}

        raise BuiltinWeixinApiError(resp_json.get("errmsg", "WeixinQYClient /cgi-bin/gettoken response error"))

    def send_message(self, receivers: list[str], data: dict) -> str:
        access_token = self.get_token(custom_corp_secret=data.get("wx_qy_corpsecret", ""))["access_token"]

        new_data = [
            data["heading"],
            force_str(data["message"]),
        ]
        if data.get("date"):
            new_data.append("Date: %s" % data["date"])
        if data.get("remark"):
            new_data.append(data["remark"])
        content = "\n".join(new_data)

        params = {
            "touser": "|".join(receivers),
            "msgtype": "text",
            "agentid": data.get("wx_qy_agentid") or self.settings.get("agent_id"),
            "text": {
                "content": content,
            },
        }
        logger.debug(
            "[request_id=%s] call WeixinQYClient https://qyapi.weixin.qq.com/cgi-bin/message/send, data=%s",
            local.request_id,
            params,
        )

        ok, resp_json = http_post(
            url=f"https://qyapi.weixin.qq.com/cgi-bin/message/send?access_token={access_token}",
            data=params,
            timeout=30,
        )

        get_logger_func(ok, logger)(
            "[request_id=%s] call WeixinQYClient https://qyapi.weixin.qq.com/cgi-bin/message/send, ok=%s, response=%s",
            local.request_id,
            ok,
            resp_json,
        )
        if not ok:
            raise BuiltinWeixinApiError(resp_json.get("error", "call WeixinQYClient /cgi-bin/message/send fail"))

        if resp_json.get("errcode") == 0:
            return "ok"

        raise BuiltinWeixinApiError(resp_json.get("errmsg", "WeixinQYClient /cgi-bin/message/send response error"))


class WeixinMPClient(WeixinClient):
    def _get_wx_access_token(self, wx_app_id, wx_secret) -> dict:
        params = {
            "grant_type": "client_credential",
            "appid": wx_app_id,
            "secret": wx_secret,
            "simple_get_token": 1,
        }
        logger.debug(
            "[request_id=%s] call WeixinMPClient https://api.weixin.qq.com/cgi-bin/token, appid=%s",
            local.request_id,
            wx_app_id,
        )
        ok, resp_json = http_get("https://api.weixin.qq.com/cgi-bin/token", data=params, timeout=30)

        get_logger_func(ok, logger)(
            "[request_id=%s] call WeixinMPClient https://api.weixin.qq.com/cgi-bin/token, ok=%s, response=%s",
            local.request_id,
            ok,
            resp_json,
        )
        if not ok:
            raise BuiltinWeixinApiError(resp_json.get("error", "call WeixinMPClient /cgi-bin/token fail"))

        if resp_json.get("errcode") != 0:
            raise BuiltinWeixinApiError(json.dumps(resp_json))

        return resp_json

    def get_token(self, need_refresh: bool = False) -> dict:
        wx_app_id = self.settings.get("wx_app_id")
        wx_secret = self.settings.get("wx_secret")
        if not (wx_app_id and wx_secret):
            raise BuiltinConfigError("wx_app_id and wx_secret are required")

        try:
            wx_mp_access_token = WeixinMpAccessToken.objects.get(wx_app_id=wx_app_id)
        except Exception:  # pylint: disable=broad-except
            wx_mp_access_token = None

        logger.debug(
            "[request_id=%s] call WeixinMPClient get_token from database first, result: wx_mp_access_token=%s",
            local.request_id,
            wx_mp_access_token,
        )

        if not wx_mp_access_token or wx_mp_access_token.has_expired() or need_refresh:
            logger.debug(
                "[request_id=%s] call WeixinMPClient get_token, "
                "wx_mp_access_token is None=%s or expired=%s or need_refresh is %s",
                local.request_id,
                wx_mp_access_token is None,
                wx_mp_access_token.has_expired() if wx_mp_access_token else False,
                need_refresh,
            )

            logger.debug("[request_id=%s] call WeixinMPClient get_token from bkcmsi.apps.weixin", local.request_id)
            wx_token = self._get_wx_access_token(wx_app_id, wx_secret)
            expires_in = wx_token["expires_in"]
            new_access_token = wx_token["access_token"]

            expires = timezone.now() + datetime.timedelta(seconds=expires_in)
            wx_mp_access_token, created = WeixinMpAccessToken.objects.get_or_create(
                wx_app_id=wx_app_id,
                defaults={
                    "access_token": new_access_token,
                    "expires": expires,
                },
            )
            if not created:
                wx_mp_access_token.access_token = new_access_token
                wx_mp_access_token.expires = expires
                wx_mp_access_token.touch()
                wx_mp_access_token.save()

        logger.debug(
            "[request_id=%s] call WeixinMPClient get_token, "
            "from database or weixin(and save to db) wx_mp_access_token=%s",
            local.request_id,
            wx_mp_access_token.get_info(),
        )
        return wx_mp_access_token.get_info()

    def _send_msg(self, access_token: str, common_params: dict) -> Tuple[bool, str, int]:
        logger.debug(
            "[request_id=%s] call WeixinMPClient _send_msg, access_token=%s, common_params=%s",
            local.request_id,
            access_token,
            common_params,
        )
        ok, resp_json = http_post(
            url=f"https://api.weixin.qq.com/cgi-bin/message/template/send?access_token={access_token}",
            data=common_params,
            timeout=30,
        )
        get_logger_func(ok, logger)(
            "[request_id=%s] call WeixinMPClient _send_msg, ok=%s, response=%s",
            local.request_id,
            ok,
            resp_json,
        )
        if not ok:
            return False, resp_json.get("error", "call WeixinMPClient /cgi-bin/message/template/send fail"), -1

        if resp_json.get("errcode") == 0:
            return True, "ok", 0

        return False, json.dumps(resp_json), resp_json.get("errcode", -1)

    def send_message(self, receivers: list[str], data: dict) -> str:
        mp_msg_data = {
            "first": {"value": data["heading"]},
            "keyword1": {"value": data["message"]},
            "keyword2": {
                "value": data.get("date") or timezone.now().strftime("%Y-%m-%dT%H:%M:%SZ"),
            },
            "remark": {"value": data.get("remark", "")},
        }

        access_token = self.get_token()["access_token"]

        failed_receivers = []
        for wx_openid in receivers:
            params = {
                "touser": wx_openid,
                "template_id": self.settings.get("wx_template_id"),
                "url": data.get("url", ""),
                "data": mp_msg_data,
                "simple_get_token": 1,
            }
            ok, message, errcode = self._send_msg(access_token, params)
            # token 失效：数据库中的 token 可能未到过期时间，必须强制重新获取
            if not ok and errcode in (40001, 40014, 42001):
                access_token = self.get_token(need_refresh=True)["access_token"]
                ok, message, errcode = self._send_msg(access_token, params)

            if not ok:
                logger.error(
                    "[request_id=%s] call WeixinMPClient send_message, wx_openid=%s, ok=%s, message=%s, errcode=%s",
                    local.request_id,
                    wx_openid,
                    ok,
                    message,
                    errcode,
                )
                failed_receivers.append(wx_openid)

        if failed_receivers:
            raise BuiltinWeixinApiError(f"WeChat message sending failed for: {', '.join(failed_receivers)}")
        return "ok"


def get_weixin_client(settings: dict) -> WeixinClient:
    wx_type = settings.get("wx_type")
    if wx_type == "mp":
        return WeixinMPClient(settings)
    elif wx_type in ["qy", "qywx"]:
        return WeixinQYClient(settings)
    else:
        raise BuiltinConfigError(f"Invalid wx_type: {wx_type}")
