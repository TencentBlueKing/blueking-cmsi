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

# 不开启多租户时唯一的租户，与 bk-user 内置租户 default 一致
DEFAULT_TENANT_ID = "default"

# 默认渠道所属的 tenant_id，租户未配置渠道时回退到这里
# Note: 多租户模式下不存在名为 default 的租户（首个租户为 system），它只是默认渠道的存放位置（历史包袱）
DEFAULT_CHANNEL_TENANT_ID = "default"

# 手机号未带国际区号时的默认区号（中国大陆）
DEFAULT_PHONE_COUNTRY_CODE = "86"
