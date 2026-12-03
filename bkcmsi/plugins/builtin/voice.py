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
import logging
import random
import time

from django.utils.encoding import force_bytes

from bkcmsi.common.local import local
from bkcmsi.components.http import http_post
from bkcmsi.plugins.models import Address
from bkcmsi.utils.log import get_logger_func

from .base import BuiltinBaseChannelHandler
from .exceptions import BuiltinConfigError, BuiltinQCloudApiError

logger = logging.getLogger("component")


class BuiltinVoiceChannelHandler(BuiltinBaseChannelHandler):
    voice_playtimes = 3
    voice_prompttype = 2

    def _get_random(self):
        return random.randint(10000, 99999)

    def _get_cur_time(self):
        return int(time.time())

    def _generate_sig(self, qcloud_app_key, mobile, random_int, now):
        text = "appkey={}&random={}&time={}&mobile={}".format(qcloud_app_key, random_int, now, mobile)
        return hashlib.sha256(force_bytes(text)).hexdigest()

    def handle(self, settings: dict, receivers: list[Address], message_data: dict) -> dict:
        qcloud_app_id = settings.get("qcloud_app_id")
        qcloud_app_key = settings.get("qcloud_app_key")

        if not (qcloud_app_id and qcloud_app_key):
            raise BuiltinConfigError(
                "QCloud Voice configuration is incomplete, qcloud_app_id and qcloud_app_key are required"
            )

        for address in receivers:
            rnd = self._get_random()
            cur_time = self._get_cur_time()
            record = {
                "promptfile": message_data["auto_read_message"],
                "playtimes": self.voice_playtimes,
                "prompttype": self.voice_prompttype,
                "tel": {
                    "mobile": address.value,
                    "nationcode": address.country_code,
                },
                "ext": message_data.get("ext", ""),
                "time": cur_time,
                "sig": self._generate_sig(qcloud_app_key, address.value, rnd, cur_time),
            }

            url = "https://cloud.tim.qq.com/v5/tlsvoicesvr/sendvoiceprompt?sdkappid=%s&random=%s" % (
                qcloud_app_id,
                rnd,
            )
            logger.debug(
                "[request_id=%s] call VoiceHandler handle, url=%s, data=%s",
                local.request_id,
                url,
                record,
            )
            ok, resp_json = http_post(url, data=record, timeout=30)

            get_logger_func(ok, logger)(
                "[request_id=%s] call VoiceHandler handle, url=%s, ok=%s, response=%s",
                local.request_id,
                url,
                ok,
                resp_json,
            )

            if not ok or resp_json.get("result") != 0:
                errmsg = resp_json.get("errmsg", "QCloud Voice API request failed")
                raise BuiltinQCloudApiError(errmsg)

        return {"message": "ok"}
