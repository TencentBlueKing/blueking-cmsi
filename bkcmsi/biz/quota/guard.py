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
from functools import cache

from cachetools import TTLCache
from django.conf import settings

from bkcmsi.apps.channel.models import Quota
from bkcmsi.biz.quota.exceptions import QuotaExceeded
from bkcmsi.biz.quota.store import RedisCounterStore
from bkcmsi.biz.quota.windows import window_bucket, window_ttl


def build_counter_key(rule: Quota, now: datetime | None = None) -> str:
    bucket = window_bucket(rule.window, now=now)
    return f"cmsi:q:{rule.tenant_id}:{rule.channel_type}:{rule.app_code}:{rule.window}:{bucket}"


class QuotaMatcher:
    def __init__(self, cache_ttl: int | None = None):
        ttl = settings.QUOTA_RULE_CACHE_TTL if cache_ttl is None else cache_ttl
        # 可以传入 cache_ttl=0 来禁用缓存
        self._cache: TTLCache | None = TTLCache(maxsize=1024, ttl=ttl) if ttl > 0 else None

    def match(self, tenant_id: str, app_code: str, channel_type: str) -> list[Quota]:
        cache_key = (tenant_id, app_code, channel_type)
        if self._cache is not None and cache_key in self._cache:
            return self._cache[cache_key]

        # 空 app_code 即租户总闸，命中的规则为总闸 + 当前应用的子闸
        app_codes = ["", app_code] if app_code else [""]
        rules = list(
            Quota.objects.filter(
                enabled=True,
                tenant_id=tenant_id,
                channel_type=channel_type,
                app_code__in=app_codes,
            )
        )

        if self._cache is not None:
            self._cache[cache_key] = rules
        return rules


@cache
def get_default_matcher() -> QuotaMatcher:
    return QuotaMatcher()


class QuotaGuard:
    def __init__(self, matcher: QuotaMatcher | None = None, store: RedisCounterStore | None = None):
        self.matcher = matcher or get_default_matcher()
        self.store = store or RedisCounterStore()

    def check(self, tenant_id: str, app_code: str, channel_type: str, count: int) -> None:
        for rule in self.matcher.match(tenant_id, app_code, channel_type):
            current = self.store.get(build_counter_key(rule))
            if current + count > rule.limit_value:
                raise QuotaExceeded(
                    "Sending quota exceeded: "
                    f"scope={rule.scope} tenant={rule.tenant_id} channel={rule.channel_type} "
                    f"window={rule.window} current={current} limit={rule.limit_value}"
                )

    def commit(self, tenant_id: str, app_code: str, channel_type: str, succeeded: int) -> None:
        if succeeded <= 0:
            return
        for rule in self.matcher.match(tenant_id, app_code, channel_type):
            self.store.incr(build_counter_key(rule), succeeded, window_ttl(rule.window))
