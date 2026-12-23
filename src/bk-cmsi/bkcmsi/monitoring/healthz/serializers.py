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

from rest_framework import serializers


class IssueSerializer(serializers.Serializer):
    fatal = serializers.BooleanField(help_text="是否致命")
    description = serializers.CharField(help_text="问题描述")


class DiagnosisSerializer(serializers.Serializer):
    system_name = serializers.CharField(help_text="子系统名称")
    alive = serializers.BooleanField(help_text="是否存活")
    healthy = serializers.BooleanField(help_text="是否健康")
    issues = IssueSerializer(many=True, help_text="问题列表")
