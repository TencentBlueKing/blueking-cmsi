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

from django_redis import get_redis_connection

logger = logging.getLogger(__name__)

_INCR_LUA = """
local current = redis.call('INCRBY', KEYS[1], ARGV[1])
if redis.call('TTL', KEYS[1]) < 0 then
  redis.call('EXPIRE', KEYS[1], ARGV[2])
end
return current
"""


def get_redis_client():
    return get_redis_connection("redis")


class RedisCounterStore:
    def __init__(self, client=None):
        self.client = client or get_redis_client()

    def get(self, key: str) -> int:
        try:
            raw = self.client.get(key)
        except Exception:  # pylint: disable=broad-except
            logger.exception("quota redis get failed key=%s", key)
            return 0
        if raw is None:
            return 0
        return int(raw)

    def incr(self, key: str, amount: int, ttl: int) -> int:
        try:
            return int(self.client.eval(_INCR_LUA, 1, key, int(amount), int(ttl)))
        except Exception:  # pylint: disable=broad-except
            logger.exception("quota redis incr failed key=%s", key)
            return 0
