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

from datetime import datetime, timedelta

from django.utils import timezone

from bkcmsi.apps.channel.constants import QuotaWindowEnum


def window_bucket(window: str, now: datetime | None = None) -> str:
    """返回窗口的桶名"""
    local = timezone.localtime(now or timezone.now())
    if window == QuotaWindowEnum.DAY:
        return local.strftime("%Y%m%d")
    if window == QuotaWindowEnum.MONTH:
        return local.strftime("%Y%m")
    raise ValueError(f"unsupported quota window: {window}")


def window_ttl(window: str, now: datetime | None = None) -> int:
    """返回窗口的过期时间（秒）"""
    local = timezone.localtime(now or timezone.now())
    if window == QuotaWindowEnum.DAY:
        next_start = (local + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    elif window == QuotaWindowEnum.MONTH:
        if local.month == 12:
            next_start = local.replace(year=local.year + 1, month=1, day=1, hour=0, minute=0, second=0, microsecond=0)
        else:
            next_start = local.replace(month=local.month + 1, day=1, hour=0, minute=0, second=0, microsecond=0)
    else:
        raise ValueError(f"unsupported quota window: {window}")
    return max(int((next_start - local).total_seconds()), 1)
