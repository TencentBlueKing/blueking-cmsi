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

from django.urls import path

from .views.channel import ChannelListApi, ChannelWeixinSettingsApi, ChannelWeixinTokenApi
from .views.send_mail import SendMailApi
from .views.send_rtx import SendRtxApi
from .views.send_sms import SendSMSApi
from .views.send_voice import SendVoiceApi
from .views.send_weixin import SendWeixinApi

urlpatterns = [
    path("channels/", ChannelListApi.as_view(), name="api.v1.channel"),
    path("send_mail/", SendMailApi.as_view(), name="api.v1.send_mail"),
    path("send_sms/", SendSMSApi.as_view(), name="api.v1.send_sms"),
    path("send_voice/", SendVoiceApi.as_view(), name="api.v1.send_voice"),
    path("send_weixin/", SendWeixinApi.as_view(), name="api.v1.send_weixin"),
    path("send_rtx/", SendRtxApi.as_view(), name="api.v1.send_rtx"),
    # for bk-user
    path("channels/weixin/settings/", ChannelWeixinSettingsApi.as_view(), name="api.v1.channel_weixin_settings"),
    path("channels/weixin/token/", ChannelWeixinTokenApi.as_view(), name="api.v1.channel_weixin_token"),
]
