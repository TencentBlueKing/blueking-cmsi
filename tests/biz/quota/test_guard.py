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

import fakeredis
import pytest

from bkcmsi.apps.channel.constants import QuotaWindowEnum
from bkcmsi.apps.channel.models import Quota
from bkcmsi.biz.quota.exceptions import QuotaExceeded
from bkcmsi.biz.quota.guard import QuotaGuard, QuotaMatcher, build_counter_key
from bkcmsi.biz.quota.store import RedisCounterStore

pytestmark = pytest.mark.django_db


def _create_quota(**kwargs):
    defaults = {
        "tenant_id": "acme",
        "channel_type": "sms",
        "window": QuotaWindowEnum.DAY,
        "limit_value": 10,
        "enabled": True,
    }
    defaults.update(kwargs)
    quota = Quota(**defaults)
    quota.full_clean()
    quota.save()
    return quota


def _guard(store=None) -> QuotaGuard:
    return QuotaGuard(
        matcher=QuotaMatcher(cache_ttl=0), store=store or RedisCounterStore(client=fakeredis.FakeRedis())
    )


class TestQuotaMatcher:
    def test_matches_tenant_and_app_rules_together(self):
        tenant_rule = _create_quota()
        app_rule = _create_quota(app_code="bk-monitor")
        _create_quota(app_code="other")
        _create_quota(enabled=False, window=QuotaWindowEnum.MONTH)

        rules = QuotaMatcher(cache_ttl=0).match("acme", "bk-monitor", "sms")

        assert {rule.id for rule in rules} == {tenant_rule.id, app_rule.id}

    def test_no_rules_returns_empty(self):
        assert QuotaMatcher(cache_ttl=0).match("acme", "bk-monitor", "mail") == []


class TestQuotaGuard:
    def test_check_allows_when_current_plus_count_equals_limit(self):
        rule = _create_quota(limit_value=10)
        store = RedisCounterStore(client=fakeredis.FakeRedis())
        store.incr(build_counter_key(rule), 8, ttl=3600)
        guard = _guard(store)

        guard.check("acme", "bk-monitor", "sms", 2)

    def test_check_rejects_when_any_rule_would_exceed(self):
        _create_quota(limit_value=10)
        _create_quota(app_code="bk-monitor", limit_value=100)
        guard = _guard()

        with pytest.raises(QuotaExceeded, match="Sending quota exceeded"):
            guard.check("acme", "bk-monitor", "sms", 11)

    def test_commit_counts_succeeded_recipients(self):
        rule = _create_quota(limit_value=10)
        store = RedisCounterStore(client=fakeredis.FakeRedis())
        guard = _guard(store)

        guard.check("acme", "bk-monitor", "sms", 3)
        guard.commit("acme", "bk-monitor", "sms", 2)

        assert store.get(build_counter_key(rule)) == 2

    def test_no_rules_is_noop(self):
        store = RedisCounterStore(client=fakeredis.FakeRedis())
        guard = _guard(store)

        guard.check("acme", "bk-monitor", "mail", 99)
        guard.commit("acme", "bk-monitor", "mail", 99)

        assert store.get("unused") == 0

    def test_redis_down_does_not_block_send(self):
        _create_quota()

        class _Boom:
            def get(self, key):
                raise ConnectionError("down")

            def eval(self, *args, **kwargs):
                raise ConnectionError("down")

        guard = QuotaGuard(
            matcher=QuotaMatcher(cache_ttl=0),
            store=RedisCounterStore(client=_Boom()),
        )

        guard.check("acme", "app", "sms", 1)
