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
from dataclasses import replace

from django.conf import settings

from bkcmsi.apps.channel.models import SenderBinding
from bkcmsi.biz.channel import ResolvedChannel, resolve_channel
from bkcmsi.biz.quota import QuotaExceeded, QuotaGuard
from bkcmsi.biz.sending.custom_channel import forward_to_custom_channel
from bkcmsi.biz.sending.models import AdapterOutcome, DeliveryResult, ForwardResult, SendCommand, SendContext
from bkcmsi.biz.sending.observability import observe_send
from bkcmsi.biz.sending.recipients import DeliveryBatch, resolve_recipients
from bkcmsi.common.error_codes import error_codes
from bkcmsi.common.local import local
from bkcmsi.plugins.constants import RecipientFailureReason
from bkcmsi.plugins.exceptions import BaseAdapterError
from bkcmsi.plugins.models import AdapterContext, DeliveryItem, Sender
from bkcmsi.plugins.registry import get_adapter_cls, get_all_credential_headers
from bkcmsi.utils.std_error import APIError

logger = logging.getLogger(__name__)


class MessageSender:
    @observe_send
    def send(self, command: SendCommand, context: SendContext) -> DeliveryResult | ForwardResult:
        """发送消息：有收件人发送成功（或自定义渠道转发成功）时返回结果，否则抛出 APIError"""
        channel = resolve_channel(command.tenant_id, command.channel_type)

        command, dropped = self._drop_protected_users(command, context.app_code)
        if dropped and not (command.receivers or command.usernames):
            raise error_codes.ALL_RECEIVERS_FILTERED

        requested = command.recipient_count
        self._check_quota(command, context.app_code, requested)

        if channel.custom_channel_url:
            result = forward_to_custom_channel(command, channel)
            self._commit_quota(command, context.app_code, requested)
            return result

        return self._deliver(command, channel, context)

    def _deliver(self, command: SendCommand, channel: ResolvedChannel, context: SendContext) -> DeliveryResult:
        sender = self._get_bound_sender(command.tenant_id, context.app_code, command.channel_type)
        resolution = resolve_recipients(command)
        message_data = {**command.message_data, "cc": command.cc} if command.cc else command.message_data
        outcomes = self._deliver_batches(
            resolution.batches, command.channel_type, channel.settings, message_data, context, sender
        )
        result = DeliveryResult(channel_id=channel.id, outcomes=outcomes, invalid_receivers=resolution.not_found)

        delivered_cc = len(command.cc) if result.succeeded else 0
        self._commit_quota(command, context.app_code, len(result.succeeded) + delivered_cc)
        if result.succeeded:
            return result

        raise self._build_delivery_error(result)

    def _deliver_batches(
        self,
        batches: list[DeliveryBatch],
        channel_type: str,
        channel_settings: dict,
        message_data: dict,
        context: SendContext,
        sender: Sender | None = None,
    ) -> list[AdapterOutcome]:
        """把各批收件人交给对应的 adapter 投递"""
        adapter_context = self._build_adapter_context(context, sender)
        return [
            self._deliver_batch(batch, channel_type, channel_settings, message_data, adapter_context)
            for batch in batches
        ]

    @staticmethod
    def _build_adapter_context(context: SendContext, sender: Sender | None) -> AdapterContext:
        credentials = {
            credential_key: value
            for credential_key, header_name in get_all_credential_headers().items()
            if (value := context.request_headers.get(header_name, ""))
        }
        return AdapterContext(extra_credentials=credentials, sender=sender)

    def _deliver_batch(
        self,
        batch: DeliveryBatch,
        channel_type: str,
        channel_settings: dict,
        message_data: dict,
        context: AdapterContext,
    ) -> AdapterOutcome:
        """调用一个 adapter 投递一批收件人；本地判定的失败并入结果，adapter 抛出的异常只影响这一批"""
        failed: dict[str, str] = dict(batch.rejected)
        if not batch.items:
            return AdapterOutcome(batch.adapter_id, failed=failed, message=batch.message)

        try:
            adapter = get_adapter_cls(batch.adapter_id)()
            result = adapter.send(channel_type, channel_settings, batch.items, dict(message_data), context)
        except BaseAdapterError as error:
            logger.error(  # noqa: TRY400
                "[request_id=%s] adapter failed: adapter_id=%s, channel_type=%s, code=%s, error=%s",
                local.request_id,
                batch.adapter_id,
                channel_type,
                error.code,
                error,
            )
            failed.update(self._fail_all(batch.items, error.code))
            return AdapterOutcome(batch.adapter_id, failed=failed, message=str(error))
        except Exception:  # pylint: disable=broad-except
            logger.exception(
                "[request_id=%s] adapter crashed: adapter_id=%s, channel_type=%s",
                local.request_id,
                batch.adapter_id,
                channel_type,
            )
            failed.update(self._fail_all(batch.items, RecipientFailureReason.SEND_FAILED))
            return AdapterOutcome(
                batch.adapter_id,
                failed=failed,
                message=f"[{batch.adapter_id}] An unexpected error occurred while sending {channel_type} message",
            )

        failed.update(result.failed)
        return AdapterOutcome(batch.adapter_id, list(result.succeeded), failed, batch.message or result.message)

    @staticmethod
    def _fail_all(items: list[DeliveryItem], code: RecipientFailureReason) -> dict[str, str]:
        return dict.fromkeys((item.key for item in items), code)

    @staticmethod
    def _split_protected_users(tenant_id: str, usernames: list[str]) -> tuple[list[str], list[str]]:
        kept, dropped = [], []
        for name in usernames:
            if (tenant_id, name) in settings.PROTECTED_USERS:
                dropped.append(name)
            else:
                kept.append(name)
        return kept, dropped

    @classmethod
    def _drop_protected_users(cls, command: SendCommand, app_code: str) -> tuple[SendCommand, list[str]]:
        """去掉受保护用户（含邮件抄送）；调用方应用在白名单内时不过滤。"""
        if (
            not settings.PROTECTED_USERS
            or (not command.usernames and not command.cc_usernames)
            or app_code in settings.PROTECTED_USERS_ALLOWED_APP_CODES
        ):
            return command, []

        kept_usernames, dropped_usernames = cls._split_protected_users(command.tenant_id, command.usernames)
        kept_cc, dropped_cc = cls._split_protected_users(command.tenant_id, command.cc_usernames)
        dropped = dropped_usernames + dropped_cc
        if not dropped:
            return command, []

        for name in dropped:
            logger.info("skip protected user tenant=%s user=%s app=%s", command.tenant_id, name, app_code)
        return replace(command, usernames=kept_usernames, cc_usernames=kept_cc), dropped

    @staticmethod
    def _get_bound_sender(tenant_id: str, app_code: str, channel_type: str) -> Sender | None:
        """查询调用方应用在该渠道上启用的发送方绑定，未绑定时返回 None"""
        binding = (
            SenderBinding.objects.filter(
                tenant_id=tenant_id,
                app_code=app_code,
                channel_type=channel_type,
                enabled=True,
            )
            .only("sender", "sender_type")
            .first()
        )
        if binding is None:
            return None

        logger.info(
            "sender_resolved tenant_id=%s app_code=%s channel_type=%s sender_type=%s sender=%s",
            tenant_id,
            app_code,
            channel_type,
            binding.sender_type,
            binding.sender,
        )
        return Sender(value=binding.sender, type=binding.sender_type)

    @staticmethod
    def _check_quota(command: SendCommand, app_code: str, requested: int) -> None:
        try:
            QuotaGuard().check(command.tenant_id, app_code, command.channel_type, requested)
        except QuotaExceeded as exc:
            logger.warning("%s app_code=%s requested=%s", exc, app_code, requested)
            raise error_codes.QUOTA_EXCEEDED.f("please retry later or contact admin to adjust the quota.") from exc

    @staticmethod
    def _commit_quota(command: SendCommand, app_code: str, succeeded: int) -> None:
        try:
            QuotaGuard().commit(command.tenant_id, app_code, command.channel_type, succeeded)
        except Exception:  # pylint: disable=broad-except
            logger.exception("quota commit failed")

    @staticmethod
    def _build_delivery_error(result: DeliveryResult) -> APIError:
        """无人发送成功：按失败原因决定错误码（仅无效收件人为 400，否则 500），并补齐明细"""
        error = error_codes.INVALID_RECEIVER if result.has_only_invalid_receivers else error_codes.SEND_FAILED
        error.details = [
            {"adapter_id": item.adapter_id, "code": item.code, "message": item.message, "failed": item.failed}
            for item in result.adapter_failures
        ]
        return error.set_data({"failed": result.failed})
