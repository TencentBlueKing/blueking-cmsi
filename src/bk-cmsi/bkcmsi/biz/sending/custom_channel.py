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
from collections.abc import Callable

from bkcmsi.apps.channel.constants import ChannelTypeEnum
from bkcmsi.biz.channel import ResolvedChannel
from bkcmsi.biz.sending.models import ForwardResult, SendCommand
from bkcmsi.common.error_codes import error_codes
from bkcmsi.common.local import local
from bkcmsi.components.bk_user import BkUserProfile, get_user_detail_infos
from bkcmsi.components.http import http_post
from bkcmsi.utils.log import get_logger_func
from bkcmsi.utils.log_scrubber import sanitize_data, sanitize_url

logger = logging.getLogger(__name__)


def _extract_phone(profile: BkUserProfile) -> dict | None:
    if not profile.phone:
        return None
    return {"phone": profile.phone, "phone_country_code": profile.phone_country_code}


# 渠道 -> 自定义渠道转发时的联系方式提取函数
_CONTACT_EXTRACTORS: dict[str, Callable[[BkUserProfile], str | dict | None]] = {
    ChannelTypeEnum.MAIL: lambda p: p.email or None,
    ChannelTypeEnum.SMS: _extract_phone,
    ChannelTypeEnum.VOICE: _extract_phone,
    ChannelTypeEnum.WEIXIN: lambda p: p.wx_userid or None,
}


def build_custom_channel_payload(command: SendCommand) -> tuple[dict, list[str]]:
    """返回 (请求体, 无效用户名)。bk-user 中不存在或缺少该渠道联系方式的用户名计为无效。"""
    payload = dict(command.message_data)
    if command.receivers:
        payload["receiver"] = command.receivers
    if command.usernames:
        payload["receiver__username"] = command.usernames
    if command.cc:
        payload["cc"] = command.cc
    if command.cc_usernames:
        payload["cc__username"] = command.cc_usernames

    extract_contact = _CONTACT_EXTRACTORS.get(command.channel_type)
    if not extract_contact:
        return payload, []

    candidate_fields = ("receiver", "cc") if command.channel_type == ChannelTypeEnum.MAIL else ("receiver",)
    fields = [f for f in candidate_fields if payload.get(f"{f}__username")]
    if not fields:
        return payload, []

    usernames = sorted({name for f in fields for name in payload[f"{f}__username"]})
    user_details = get_user_detail_infos(command.tenant_id, ",".join(usernames))

    invalid_usernames: list[str] = []
    for f in fields:
        contacts = []
        for username in payload.pop(f"{f}__username"):
            contact = extract_contact(user_details[username]) if username in user_details else None
            if contact:
                contacts.append(contact)
            else:
                invalid_usernames.append(username)
        payload[f] = contacts

    payload["invalid_usernames"] = invalid_usernames
    return payload, invalid_usernames


def call_custom_channel_url(url: str, data: dict, timeout: int = 30) -> tuple[bool, dict]:
    logger.debug(
        "[request_id=%s] call_custom_channel_url, url=%s, data=%s, timeout=%d",
        local.request_id,
        sanitize_url(url),
        sanitize_data(data),
        timeout,
    )
    ok, response = http_post(url, data, timeout=timeout)
    get_logger_func(ok, logger)(
        "[request_id=%s] call_custom_channel_url, ok=%s, resp_json=%s",
        local.request_id,
        ok,
        sanitize_data(response),
    )
    return ok, response


def forward_to_custom_channel(command: SendCommand, channel: ResolvedChannel) -> ForwardResult:
    """把消息原样转发给租户配置的自定义渠道 URL，不经过 adapter；全部用户名无效或调用失败时抛出 APIError"""
    payload, invalid_usernames = build_custom_channel_payload(command)
    if invalid_usernames and not payload.get("receiver"):
        raise error_codes.INVALID_RECEIVER.f(
            f"none of the receivers can be resolved on bk-user: {invalid_usernames}"
        ).set_data({"failed": invalid_usernames})

    ok, response = call_custom_channel_url(channel.custom_channel_url, payload)
    if not ok:
        raise error_codes.CALL_CUSTOM_CHANNEL_FAILED
    return ForwardResult(
        channel_id=channel.id,
        response=response,
        invalid_receivers=invalid_usernames,
        message="Called the custom channel service successfully",
    )
