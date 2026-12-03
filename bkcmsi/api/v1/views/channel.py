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

from apigw_manager.drf.utils import gen_apigateway_resource_config
from drf_spectacular.utils import extend_schema
from rest_framework import generics
from rest_framework.response import Response

from bkcmsi.api.v1.serializers import (
    ChannelListOutputSLZ,
    ChannelWeixinSettingsOutputSLZ,
    ChannelWeixinTokenOutputSLZ,
)
from bkcmsi.apps.channel.constants import ChannelTypeEnum
from bkcmsi.apps.channel.models import TenantChannel
from bkcmsi.biz.channel import WeixinChannelHandler, resolve_channel
from bkcmsi.common.permissions import OpenApiV1Permission


class ChannelListApi(generics.ListAPIView):
    permission_classes = [OpenApiV1Permission]
    serializer_class = ChannelListOutputSLZ
    app_verified_required = True
    user_verified_required = False

    @extend_schema(
        operation_id="v1_channels_list",
        description="获取当前环境支持的通知渠道类型列表",
        parameters=[],
        responses={200: ChannelListOutputSLZ(many=True)},
        tags=["v1"],
        extensions=gen_apigateway_resource_config(
            is_public=True,
            allow_apply_permission=True,
            user_verified_required=user_verified_required,
            app_verified_required=app_verified_required,
            # 该接口不需要申请权限
            resource_permission_required=False,
            description_en="Get the list of notification channel types supported in the current environment.",
            match_subpath=False,
        ),
    )
    def get(self, request, *args, **kwargs):
        channels = TenantChannel.objects.list_tenant_or_default_channels(request.tenant_id)
        return Response(data=self.get_serializer(channels, many=True).data)


class ChannelWeixinSettingsApi(generics.RetrieveAPIView):
    serializer_class = ChannelWeixinSettingsOutputSLZ

    app_verified_required = True
    user_verified_required = False

    @extend_schema(
        operation_id="v1_channels_weixin_settings",
        description="获取微信配置",
        parameters=[],
        responses={200: ChannelWeixinSettingsOutputSLZ},
        tags=["v1"],
        extensions=gen_apigateway_resource_config(
            is_public=False,
            allow_apply_permission=True,
            user_verified_required=user_verified_required,
            app_verified_required=app_verified_required,
            resource_permission_required=True,
            description_en="Get WeChat configuration",
            match_subpath=False,
        ),
    )
    def get(self, request, *args, **kwargs):
        channel = resolve_channel(request.tenant_id, ChannelTypeEnum.WEIXIN)
        return Response(data=ChannelWeixinSettingsOutputSLZ(channel.settings).data)


class ChannelWeixinTokenApi(generics.RetrieveAPIView):
    serializer_class = ChannelWeixinTokenOutputSLZ

    app_verified_required = True
    user_verified_required = False

    @extend_schema(
        operation_id="v1_channels_weixin_token",
        description="获取微信 token",
        parameters=[],
        responses={200: ChannelWeixinTokenOutputSLZ},
        tags=["v1"],
        extensions=gen_apigateway_resource_config(
            is_public=False,
            allow_apply_permission=True,
            user_verified_required=user_verified_required,
            app_verified_required=app_verified_required,
            resource_permission_required=True,
            description_en="Get WeChat token",
            match_subpath=False,
        ),
    )
    def get(self, request, *args, **kwargs):
        return Response(data=ChannelWeixinTokenOutputSLZ(WeixinChannelHandler.get_token(request.tenant_id)).data)
