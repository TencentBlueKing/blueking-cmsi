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

from unittest.mock import MagicMock

import fakeredis
import pytest

from bkcmsi.apps.channel.constants import QuotaWindowEnum
from bkcmsi.apps.channel.models import Quota
from bkcmsi.biz.channel.channel_resolver import ResolvedChannel
from bkcmsi.biz.quota.guard import QuotaGuard, QuotaMatcher, build_counter_key
from bkcmsi.biz.quota.store import RedisCounterStore
from bkcmsi.biz.sending.custom_channel import forward_to_custom_channel
from bkcmsi.biz.sending.models import ForwardResult, SendCommand, SendContext
from bkcmsi.biz.sending.recipients import DeliveryBatch, Resolution
from bkcmsi.biz.sending.sender import MessageSender
from bkcmsi.plugins.constants import AddressType, RecipientFailureReason
from bkcmsi.plugins.models import AdapterSendResult, Address, DeliveryItem
from bkcmsi.utils.std_error import APIError

pytestmark = pytest.mark.django_db


def _channel(custom_channel_url=""):
    return ResolvedChannel(
        id=1,
        tenant_id="acme",
        channel_type="sms",
        settings={},
        custom_channel_url=custom_channel_url,
    )


def _command(message_data, tenant_id="acme", channel_type="sms"):
    """按 v1 接口层的方式，把收件人字段从消息内容中拆出来"""
    data = dict(message_data)
    receivers = data.pop("receiver", None) or []
    usernames = data.pop("receiver__username", None) or []
    cc = data.pop("cc", None) or []
    cc_usernames = data.pop("cc__username", None) or []
    return SendCommand(
        tenant_id, channel_type, data, receivers=receivers, usernames=usernames, cc=cc, cc_usernames=cc_usernames
    )


def _create_quota(**kwargs):
    defaults = {
        "tenant_id": "acme",
        "channel_type": "sms",
        "window": QuotaWindowEnum.DAY,
        "limit_value": 2,
        "enabled": True,
    }
    defaults.update(kwargs)
    quota = Quota(**defaults)
    quota.full_clean()
    quota.save()
    return quota


SENDER_MODULE = "bkcmsi.biz.sending.sender"


@pytest.fixture
def make_service(mocker, sender_deps):
    """投递、转发与配额都走真实实现，配额计数存在 fakeredis 中"""

    def make(store, resolver=None, adapter_cls_resolver=None, custom_sender=None, channel=None):
        mocker.patch(f"{SENDER_MODULE}.get_adapter_cls", new=adapter_cls_resolver or MagicMock())
        mocker.patch("bkcmsi.biz.sending.custom_channel.call_custom_channel_url", new=custom_sender or MagicMock())
        mocker.patch("bkcmsi.biz.sending.custom_channel.get_user_detail_infos")
        mocker.patch(f"{SENDER_MODULE}.resolve_recipients", new=(resolver or MagicMock()).resolve)
        mocker.patch(f"{SENDER_MODULE}.forward_to_custom_channel", new=forward_to_custom_channel)
        mocker.patch(
            f"{SENDER_MODULE}.QuotaGuard", return_value=QuotaGuard(matcher=QuotaMatcher(cache_ttl=0), store=store)
        )
        sender_deps.resolve_channel.return_value = channel or _channel()
        sender_deps.get_bound_sender.return_value = None
        return MessageSender()

    return make


def _resolver(*batches, not_found=()):
    resolver = MagicMock()
    resolver.resolve.return_value = Resolution(batches=list(batches), not_found=list(not_found))
    return resolver


def _batch(adapter_id, *keys):
    return DeliveryBatch(adapter_id, items=[DeliveryItem(k, Address(AddressType.PHONE, k, "86")) for k in keys])


def _adapter_resolver(adapter):
    return lambda adapter_id: MagicMock(return_value=adapter)


class TestServiceQuota:
    def test_exceeded_request_does_not_call_adapter(self, make_service):
        _create_quota(limit_value=1)
        store = RedisCounterStore(client=fakeredis.FakeRedis())
        adapter = MagicMock()
        service = make_service(
            store,
            adapter_cls_resolver=MagicMock(return_value=MagicMock(return_value=adapter)),
        )

        with pytest.raises(APIError) as exc_info:
            service.send(
                _command({"receiver": ["a@example.com", "b@example.com"]}),
                SendContext({}),
            )

        assert exc_info.value.code == "QUOTA_EXCEEDED"
        assert exc_info.value.status_code == 429
        adapter.send.assert_not_called()

    def test_direct_success_commits_actual_succeeded_count(self, make_service):
        rule = _create_quota(limit_value=10)
        store = RedisCounterStore(client=fakeredis.FakeRedis())
        adapter = MagicMock()
        adapter.send.return_value = AdapterSendResult(
            succeeded=["a@example.com"], failed={"b@example.com": RecipientFailureReason.REQUEST_ERROR}
        )
        service = make_service(
            store,
            resolver=_resolver(_batch("builtin", "a@example.com", "b@example.com")),
            adapter_cls_resolver=lambda adapter_id: MagicMock(return_value=adapter),
        )

        result = service.send(
            _command({"receiver": ["a@example.com", "b@example.com"]}),
            SendContext({}),
        )

        assert result.succeeded == ["a@example.com"]
        assert store.get(build_counter_key(rule)) == 1

    def test_custom_success_commits_requested_recipient_count(self, make_service):
        rule = _create_quota(limit_value=10)
        store = RedisCounterStore(client=fakeredis.FakeRedis())
        custom_sender = MagicMock(return_value=(True, {"result": "ok"}))
        service = make_service(store, custom_sender=custom_sender, channel=_channel("https://example.com/send"))

        result = service.send(_command({"receiver": ["a@example.com", "b@example.com"]}), SendContext({}))

        assert isinstance(result, ForwardResult)
        assert store.get(build_counter_key(rule)) == 2

    def test_tenant_and_app_rules_both_apply_as_tightest_limit(self, make_service):
        _create_quota(limit_value=3)
        _create_quota(app_code="bk-monitor", limit_value=1)
        store = RedisCounterStore(client=fakeredis.FakeRedis())
        adapter = MagicMock()
        service = make_service(
            store,
            adapter_cls_resolver=MagicMock(return_value=MagicMock(return_value=adapter)),
        )

        with pytest.raises(APIError) as exc_info:
            service.send(
                _command({"receiver": ["a@example.com", "b@example.com"]}),
                SendContext({}, app_code="bk-monitor"),
            )

        assert exc_info.value.code == "QUOTA_EXCEEDED"
        adapter.send.assert_not_called()

    def test_mail_cc_is_counted_in_quota_check_and_commit(self, make_service):
        rule = _create_quota(channel_type="mail", limit_value=3)
        store = RedisCounterStore(client=fakeredis.FakeRedis())
        adapter = MagicMock()
        adapter.send.return_value = AdapterSendResult(succeeded=["a@example.com"])
        mail_channel = ResolvedChannel(id=1, tenant_id="acme", channel_type="mail", settings={}, custom_channel_url="")
        service = make_service(
            store,
            resolver=_resolver(_batch("builtin", "a@example.com")),
            adapter_cls_resolver=_adapter_resolver(adapter),
            channel=mail_channel,
        )

        # 1 个主收件人 + 3 个 cc = 4 > 3，应直接拒发
        with pytest.raises(APIError) as exc_info:
            service.send(
                _command(
                    {"receiver": ["a@example.com"], "cc": ["c1@example.com", "c2@example.com", "c3@example.com"]},
                    channel_type="mail",
                ),
                SendContext({}),
            )
        assert exc_info.value.code == "QUOTA_EXCEEDED"
        assert store.get(build_counter_key(rule)) == 0

        # 1 个主收件人 + 2 个 cc = 3，发成功后完整记 3 条
        service.send(
            _command(
                {"receiver": ["a@example.com"], "cc": ["c1@example.com", "c2@example.com"]},
                channel_type="mail",
            ),
            SendContext({}),
        )
        assert store.get(build_counter_key(rule)) == 3


class TestServiceQuotaRoutedPath:
    """routed（receiver__username）路径与 direct 路径共享同一计数器，两者行为必须对称。"""

    def test_routed_success_commits_actual_succeeded_count(self, make_service):
        rule = _create_quota(limit_value=10)
        store = RedisCounterStore(client=fakeredis.FakeRedis())
        adapter = MagicMock()
        adapter.send.return_value = AdapterSendResult(
            succeeded=["user_a"], failed={"user_b": RecipientFailureReason.REQUEST_ERROR}
        )
        service = make_service(
            store,
            resolver=_resolver(_batch("builtin", "user_a", "user_b")),
            adapter_cls_resolver=_adapter_resolver(adapter),
        )

        result = service.send(
            _command({"receiver__username": ["user_a", "user_b"]}),
            SendContext({}),
        )

        assert result.succeeded == ["user_a"]
        assert store.get(build_counter_key(rule)) == 1

    def test_routed_commits_sum_across_adapters(self, make_service):
        rule = _create_quota(limit_value=10)
        store = RedisCounterStore(client=fakeredis.FakeRedis())

        def resolve_adapter(adapter_id):
            adapter = MagicMock()
            adapter.send.return_value = AdapterSendResult(succeeded=[f"user_{adapter_id}"])
            return MagicMock(return_value=adapter)

        service = make_service(
            store,
            resolver=_resolver(_batch("builtin", "user_builtin"), _batch("partner", "user_partner")),
            adapter_cls_resolver=resolve_adapter,
        )

        service.send(
            _command({"receiver__username": ["user_builtin", "user_partner"]}),
            SendContext({}),
        )

        assert store.get(build_counter_key(rule)) == 2

    def test_routed_invalid_usernames_are_not_counted(self, make_service):
        rule = _create_quota(limit_value=10)
        store = RedisCounterStore(client=fakeredis.FakeRedis())
        adapter = MagicMock()
        adapter.send.return_value = AdapterSendResult(succeeded=["user_a"])
        service = make_service(
            store,
            resolver=_resolver(_batch("builtin", "user_a"), not_found=["ghost"]),
            adapter_cls_resolver=_adapter_resolver(adapter),
        )

        result = service.send(
            _command({"receiver__username": ["user_a", "ghost"]}),
            SendContext({}),
        )

        assert result.failed == ["ghost"]
        assert store.get(build_counter_key(rule)) == 1

    def test_routed_exceeded_request_skips_routing_entirely(self, make_service):
        _create_quota(limit_value=1)
        store = RedisCounterStore(client=fakeredis.FakeRedis())
        resolver = MagicMock()
        adapter_cls_resolver = MagicMock()
        service = make_service(
            store,
            resolver=resolver,
            adapter_cls_resolver=adapter_cls_resolver,
        )

        with pytest.raises(APIError) as exc_info:
            service.send(
                _command({"receiver__username": ["user_a", "user_b"]}),
                SendContext({}),
            )

        assert exc_info.value.code == "QUOTA_EXCEEDED"
        assert exc_info.value.status_code == 429
        resolver.resolve.assert_not_called()
        adapter_cls_resolver.assert_not_called()

    def test_direct_and_routed_share_the_same_counter(self, make_service):
        rule = _create_quota(limit_value=10)
        store = RedisCounterStore(client=fakeredis.FakeRedis())
        adapter = MagicMock()
        adapter.send.return_value = AdapterSendResult(succeeded=["user_a"])
        service = make_service(
            store,
            resolver=_resolver(_batch("builtin", "user_a")),
            adapter_cls_resolver=_adapter_resolver(adapter),
        )

        service.send(_command({"receiver": ["a@example.com"]}), SendContext({}))
        service.send(_command({"receiver__username": ["user_a"]}), SendContext({}))

        assert store.get(build_counter_key(rule)) == 2
