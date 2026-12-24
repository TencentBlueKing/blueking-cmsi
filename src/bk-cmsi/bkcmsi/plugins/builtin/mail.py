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

import logging

from bkcmsi.common.local import local
from bkcmsi.plugins.models import Address

from .base import BuiltinBaseChannelHandler
from .exceptions import BuiltinConfigError
from .toolkit.smtp import SMTPClient

logger = logging.getLogger("component")


class BuiltinMailChannelHandler(BuiltinBaseChannelHandler):
    default_mail_sender = "blueking@bking.com"

    def handle(self, settings: dict, receivers: list[Address], message_data: dict) -> dict:
        smtp_host = settings.get("smtp_host")
        smtp_port = settings.get("smtp_port")
        smtp_user = settings.get("smtp_user")
        smtp_pwd = settings.get("smtp_pwd")
        smtp_usessl = settings.get("smtp_usessl", False)
        smtp_usetls = settings.get("smtp_usetls", False)
        smtp_timeout = 10

        mail_sender = settings.get("mail_sender") or self.default_mail_sender
        if not message_data.get("sender"):
            message_data["sender"] = mail_sender

        # 使用 receivers 参数作为收件人，写入 message_data 供 SMTPClient 使用
        message_data["receiver"] = [address.value for address in receivers]

        if not (smtp_host and smtp_port and smtp_user and smtp_pwd):
            raise BuiltinConfigError("SMTP configuration is incomplete")

        smtp_client = SMTPClient(
            smtp_host=smtp_host,
            smtp_port=int(smtp_port or 25),
            smtp_user=smtp_user,
            smtp_pwd=smtp_pwd,
            smtp_usessl=smtp_usessl,
            smtp_usetls=smtp_usetls,
            smtp_timeout=smtp_timeout,
        )
        logger.debug(
            "[request_id=%s] call MailHandler handle, data=%s",
            local.request_id,
            message_data,
        )
        smtp_client.send_mail(message_data)
        return {"message": "ok"}
