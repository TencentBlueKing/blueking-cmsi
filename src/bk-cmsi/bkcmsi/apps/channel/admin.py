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

from django import forms
from django.contrib import admin
from django.db import transaction

# Register your models here.
from .models import ChannelType, Quota, TenantChannel


class ChannelTypeAdmin(admin.ModelAdmin):
    list_display = ("id", "type", "name")
    list_filter = ("type", "name")
    search_fields = ("type", "name")
    list_per_page = 10


class TenantChannelAdminForm(forms.ModelForm):
    class Meta:
        model = TenantChannel
        fields = "__all__"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance and self.instance.pk:
            self.initial["settings"] = self.instance.get_settings()


class TenantChannelAdmin(admin.ModelAdmin):
    form = TenantChannelAdminForm
    # readonly_fields = ("id", "tenant_id", "channel_type")
    list_display = ("id", "tenant_id", "channel_type", "enabled")
    list_filter = ("tenant_id", "channel_type", "enabled")
    search_fields = ("tenant_id", "channel_type")
    list_per_page = 10

    @transaction.atomic()
    def save_model(self, request, obj, form, change):
        channel_settings = obj.settings or {}
        obj.settings = {}
        super().save_model(request, obj, form, change)
        obj.set_settings(channel_settings)


class QuotaAdmin(admin.ModelAdmin):
    list_display = ("id", "scope", "tenant_id", "app_code", "channel_type", "window", "limit_value", "enabled")
    list_filter = ("channel_type", "window", "enabled")
    search_fields = ("tenant_id", "app_code", "channel_type")
    list_per_page = 20


admin.site.register(ChannelType, ChannelTypeAdmin)
admin.site.register(TenantChannel, TenantChannelAdmin)
admin.site.register(Quota, QuotaAdmin)
