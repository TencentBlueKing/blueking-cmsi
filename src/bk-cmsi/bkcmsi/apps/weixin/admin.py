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

from django.contrib import admin

from .models import WeixinMpAccessToken


class WxmpAccessTokenAdmin(admin.ModelAdmin):
    list_display = ("wx_app_id", "expires", "last_updated_time")
    search_fields = ("wx_app_id",)
    exclude = ("access_token",)

    def has_add_permission(self, request):
        return False


admin.site.register(WeixinMpAccessToken, WxmpAccessTokenAdmin)
