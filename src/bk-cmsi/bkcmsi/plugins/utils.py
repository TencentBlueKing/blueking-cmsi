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

import random
import string


def generate_random_str(length: int = 8, allowed_chars: str = "") -> str:
    """
    生成指定长度的随机字符串
    :param length: 指定的长度，默认8位
    :param allowed_chars: 随机串里允许出现字符，默认是a-zA-Z0-9
    """
    if not allowed_chars:
        # a-zA-Z0-9
        allowed_chars = string.ascii_letters + string.digits

    return "".join(random.choices(allowed_chars, k=length))
