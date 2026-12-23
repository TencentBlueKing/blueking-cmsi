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

from datetime import datetime
from zoneinfo import ZoneInfo

import fakeredis
import pytest

from bkcmsi.biz.quota.store import RedisCounterStore
from bkcmsi.biz.quota.windows import window_bucket, window_ttl


class _BoomRedis:
    def get(self, key):
        raise ConnectionError("redis down")

    def eval(self, *args, **kwargs):
        raise ConnectionError("redis down")


class TestWindowHelpers:
    def test_day_bucket_follows_django_timezone(self):
        now = datetime(2026, 8, 27, 16, 30, tzinfo=ZoneInfo("UTC"))

        assert window_bucket("day", now=now) == "20260828"

    def test_month_bucket_and_ttl_align_to_next_boundary(self):
        now = datetime(2026, 8, 27, 0, 0, tzinfo=ZoneInfo("Asia/Shanghai"))

        assert window_bucket("month", now=now) == "202608"
        assert window_ttl("month", now=now) == 5 * 24 * 3600

    def test_december_month_ttl_rolls_into_next_year(self):
        now = datetime(2026, 12, 25, 0, 0, tzinfo=ZoneInfo("Asia/Shanghai"))

        assert window_bucket("month", now=now) == "202612"
        assert window_ttl("month", now=now) == 7 * 24 * 3600

    def test_day_ttl_rolls_across_month_boundary(self):
        now = datetime(2026, 8, 31, 23, 0, tzinfo=ZoneInfo("Asia/Shanghai"))

        assert window_bucket("day", now=now) == "20260831"
        assert window_ttl("day", now=now) == 3600

    def test_day_ttl_rolls_across_year_boundary(self):
        now = datetime(2026, 12, 31, 22, 0, tzinfo=ZoneInfo("Asia/Shanghai"))

        assert window_bucket("day", now=now) == "20261231"
        assert window_ttl("day", now=now) == 2 * 3600

    @pytest.mark.parametrize("helper", [window_bucket, window_ttl])
    def test_unsupported_window_is_rejected(self, helper):
        with pytest.raises(ValueError, match="unsupported quota window: week"):
            helper("week")


class TestRedisCounterStore:
    def test_get_missing_key_returns_zero(self):
        store = RedisCounterStore(client=fakeredis.FakeRedis())

        assert store.get("cmsi:q:acme:sms::day:20260827") == 0

    def test_incr_sets_value_and_ttl_on_first_write(self):
        client = fakeredis.FakeRedis()
        store = RedisCounterStore(client=client)
        key = "cmsi:q:acme:sms::day:20260827"

        assert store.incr(key, 3, ttl=60) == 3
        assert store.get(key) == 3
        assert 0 < client.ttl(key) <= 60

    def test_incr_does_not_reset_existing_ttl(self):
        client = fakeredis.FakeRedis()
        store = RedisCounterStore(client=client)
        key = "cmsi:q:acme:sms::day:20260827"

        store.incr(key, 1, ttl=60)
        client.expire(key, 10)
        store.incr(key, 2, ttl=60)

        assert store.get(key) == 3
        assert client.ttl(key) <= 10

    def test_redis_error_is_fail_open(self):
        store = RedisCounterStore(client=_BoomRedis())

        assert store.get("k") == 0
        assert store.incr("k", 1, ttl=10) == 0

    def test_default_client_uses_django_redis_alias(self, mocker):
        client = fakeredis.FakeRedis()
        mocker.patch("bkcmsi.biz.quota.store.get_redis_client", return_value=client)
        store = RedisCounterStore()

        assert store.incr("cmsi:q:acme:sms::day:20260827", 1, ttl=30) == 1
        assert store.get("cmsi:q:acme:sms::day:20260827") == 1
