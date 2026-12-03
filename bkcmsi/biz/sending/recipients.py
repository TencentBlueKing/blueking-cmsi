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

from collections.abc import Callable
from dataclasses import dataclass, field

from django.conf import settings

from bkcmsi.apps.channel.constants import RecipientType
from bkcmsi.apps.channel.models import AdapterRoute
from bkcmsi.biz.sending.models import SendCommand
from bkcmsi.common.constants import DEFAULT_CHANNEL_TENANT_ID, DEFAULT_PHONE_COUNTRY_CODE
from bkcmsi.components.bk_user import BkUserProfile, get_user_detail_infos
from bkcmsi.plugins.constants import CONTACT_ADDRESS_TYPES, AddressType, RecipientFailureReason
from bkcmsi.plugins.models import Address, DeliveryItem
from bkcmsi.plugins.registry import get_adapter_cls


class AdapterRouter:
    """按 租户 × 渠道 × 收件人来源 决定 adapter

    指定渠道的路由优先于不限渠道的；都没有时使用 settings.DEFAULT_ADAPTER_ID。
    直传联系方式会回退到 default 租户的路由，蓝鲸用户不会（数据源属于具体租户）。
    """

    def __init__(self, tenant_id: str, channel_type: str):
        self.tenant_id = tenant_id
        self.channel_type = channel_type
        routes = AdapterRoute.objects.filter(
            tenant_id__in=[tenant_id, DEFAULT_CHANNEL_TENANT_ID],
            channel_type__in=[channel_type, ""],
        )
        self._routes = {(r.tenant_id, r.channel_type, r.recipient_type, r.data_source_id): r for r in routes}

    def contact_adapter_id(self) -> str:
        """直传联系方式（receiver）使用的 adapter"""
        route = self._match(RecipientType.CONTACT, 0, [self.tenant_id, DEFAULT_CHANNEL_TENANT_ID])
        return route.adapter_id if route else settings.DEFAULT_ADAPTER_ID

    def user_adapter_id(self, data_source_id: int) -> str:
        """某数据源的蓝鲸用户（receiver__username）使用的 adapter"""
        route = self._match(RecipientType.USER, data_source_id, [self.tenant_id])
        return route.adapter_id if route else settings.DEFAULT_ADAPTER_ID

    def _match(self, recipient_type: str, data_source_id: int, tenant_ids: list[str]) -> AdapterRoute | None:
        for tenant_id in tenant_ids:
            for channel_type in (self.channel_type, ""):
                route = self._routes.get((tenant_id, channel_type, recipient_type, data_source_id))
                if route is not None:
                    return route
        return None


# 各类地址从用户信息的哪一项获取
PROFILE_ADDRESSES: dict[AddressType, Callable[[BkUserProfile], str]] = {
    AddressType.EMAIL: lambda profile: profile.email,
    AddressType.PHONE: lambda profile: profile.phone,
    AddressType.LOGIN_NAME: lambda profile: profile.login_name,
    AddressType.WEIXIN_ID: lambda profile: profile.wx_userid,
}


@dataclass(frozen=True)
class DeliveryBatch:
    """交给同一个 adapter 的一批收件人"""

    adapter_id: str
    items: list[DeliveryItem] = field(default_factory=list)
    # 本批中在本地即判定失败的收件人
    rejected: dict[str, RecipientFailureReason] = field(default_factory=dict)
    # 本地判定失败的说明
    message: str = ""


@dataclass(frozen=True)
class Resolution:
    batches: list[DeliveryBatch]
    # bk-user 中查不到的用户名
    not_found: list[str] = field(default_factory=list)


def resolve_recipients(command: SendCommand) -> Resolution:
    """把直传联系方式或蓝鲸用户解析为按 adapter 分批的投递项"""
    router = AdapterRouter(command.tenant_id, command.channel_type)
    if command.receivers:
        return Resolution(batches=[_contact_batch(router.contact_adapter_id(), command)])
    return _resolve_users(router, command)


def _accepted_address_type(adapter_id: str, channel_type: str) -> AddressType | None:
    try:
        adapter_cls = get_adapter_cls(adapter_id)
    except NotImplementedError:
        return None
    return adapter_cls.accepted_address_types.get(channel_type)


def _contact_batch(adapter_id: str, command: SendCommand) -> DeliveryBatch:
    address_type = CONTACT_ADDRESS_TYPES[command.channel_type]
    contacts = command.receivers
    if address_type != _accepted_address_type(adapter_id, command.channel_type):
        return DeliveryBatch(
            adapter_id,
            rejected=dict.fromkeys((_contact_key(c) for c in contacts), RecipientFailureReason.CHANNEL_ERROR),
            message=f"[{adapter_id}] does not accept {address_type} on {command.channel_type}",
        )
    items = [DeliveryItem(_contact_key(c), _contact_address(address_type, c)) for c in contacts]
    return DeliveryBatch(adapter_id, items=items)


def _resolve_users(router: AdapterRouter, command: SendCommand) -> Resolution:
    usernames = command.usernames
    profiles = get_user_detail_infos(command.tenant_id, ",".join(sorted(usernames)))

    groups: dict[str, list[BkUserProfile]] = {}
    for username in usernames:
        if username in profiles:
            adapter_id = router.user_adapter_id(profiles[username].data_source_id)
            groups.setdefault(adapter_id, []).append(profiles[username])

    batches = [_user_batch(adapter_id, users, command.channel_type) for adapter_id, users in groups.items()]
    return Resolution(batches=batches, not_found=[u for u in usernames if u not in profiles])


def _user_batch(adapter_id: str, users: list[BkUserProfile], channel_type: str) -> DeliveryBatch:
    address_type = _accepted_address_type(adapter_id, channel_type)
    if address_type is None:
        return DeliveryBatch(
            adapter_id,
            rejected=dict.fromkeys((u.username for u in users), RecipientFailureReason.CHANNEL_ERROR),
            message=f"[{adapter_id}] does not support channel {channel_type}",
        )

    items: list[DeliveryItem] = []
    rejected: dict[str, RecipientFailureReason] = {}
    for user in users:
        address = _profile_address(user, address_type)
        if address is None:
            rejected[user.username] = RecipientFailureReason.INVALID_RECEIVER
        else:
            items.append(DeliveryItem(user.username, address))
    message = f"Some users are missing {address_type}" if rejected else ""
    return DeliveryBatch(adapter_id, items=items, rejected=rejected, message=message)


def _contact_key(contact) -> str:
    return contact["phone"] if isinstance(contact, dict) else str(contact)


def _contact_address(address_type: AddressType, contact) -> Address:
    if address_type == AddressType.PHONE:
        return Address(address_type, contact["phone"], contact.get("phone_country_code", DEFAULT_PHONE_COUNTRY_CODE))
    return Address(address_type, str(contact))


def _profile_address(profile: BkUserProfile, address_type: AddressType) -> Address | None:
    value = PROFILE_ADDRESSES[address_type](profile)
    if not value:
        return None
    if address_type == AddressType.PHONE:
        return Address(address_type, value, profile.phone_country_code or DEFAULT_PHONE_COUNTRY_CODE)
    return Address(address_type, value)
