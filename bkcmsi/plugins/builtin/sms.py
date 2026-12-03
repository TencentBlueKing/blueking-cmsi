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

import hashlib
import json
import logging
import random
import time
from collections import defaultdict

from django.utils.encoding import force_bytes

from bkcmsi.common.local import local
from bkcmsi.components.http import http_post
from bkcmsi.plugins.models import Address
from bkcmsi.utils.log import get_logger_func

from .base import BuiltinBaseChannelHandler
from .exceptions import BuiltinConfigError, BuiltinQCloudApiError

logger = logging.getLogger("component")


class BuiltinSMSChannelHandler(BuiltinBaseChannelHandler):
    # 腾讯云短信把该区号视为国内号码，国内与国际号码分组调用
    domestic_nation_code = "86"

    def _group_by_phone_country_code(self, addresses: list[Address]) -> list[list[Address]]:
        groups = defaultdict(list)
        for address in addresses:
            key = "default" if address.country_code == self.domestic_nation_code else "other"
            groups[key].append(address)

        return [groups[key] for key in sorted(groups.keys())]

    def _get_random(self):
        return random.randint(100000, 999999)

    def _get_cur_time(self):
        return int(time.time())

    def _calculate_signature(self, app_key, rnd, cur_time, mobiles):
        text = "appkey=%s&random=%s&time=%s&mobile=%s" % (app_key, rnd, cur_time, ",".join(mobiles))
        return hashlib.sha256(force_bytes(text)).hexdigest()

    def handle(self, settings: dict, receivers: list[Address], message_data: dict) -> dict:
        qcloud_app_id = settings.get("qcloud_app_id")
        qcloud_app_key = settings.get("qcloud_app_key")
        qcloud_sms_sign = settings.get("qcloud_sms_sign")

        if not (qcloud_app_id and qcloud_app_key):
            raise BuiltinConfigError(
                "QCloud SMS configuration is incomplete, qcloud_app_id and qcloud_app_key are required"
            )

        for tel_group in self._group_by_phone_country_code(receivers):
            content = message_data["content"]
            sms_sign = qcloud_sms_sign
            if sms_sign and not content.startswith("【"):
                sms_sign = sms_sign if sms_sign.startswith("【") else "【%s】" % sms_sign
                content = sms_sign + content

            rnd = self._get_random()
            cur_time = self._get_cur_time()
            params = {
                "tel": [{"nationcode": address.country_code, "mobile": address.value} for address in tel_group],
                "type": 0,
                "msg": content,
                "extend": message_data.get("extend", ""),
                "ext": message_data.get("ext", ""),
                "time": cur_time,
                "sig": self._calculate_signature(
                    qcloud_app_key, rnd, cur_time, [address.value for address in tel_group]
                ),
            }

            url = "https://yun.tim.qq.com/v5/tlssmssvr/sendmultisms2?sdkappid=%s&random=%s" % (qcloud_app_id, rnd)
            logger.debug(
                "[request_id=%s] call SMSHandler handle, url=%s, data=%s",
                local.request_id,
                url,
                json.dumps(params),
            )
            ok, resp_json = http_post(url, data=params, timeout=30)

            get_logger_func(ok, logger)(
                "[request_id=%s] call SMSHandler handle, url=%s, ok=%s, response=%s",
                local.request_id,
                url,
                ok,
                resp_json,
            )

            if not ok or resp_json.get("result") != 0:
                errmsg = resp_json.get("errmsg", "QCloud SMS API request failed")
                raise BuiltinQCloudApiError(errmsg)

        return {"message": "ok"}
