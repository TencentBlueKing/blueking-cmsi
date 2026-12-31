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

from importlib import import_module
from types import SimpleNamespace

import pytest
from django.apps import apps
from django.contrib.admin.sites import AdminSite
from django.db import connection
from django.utils import timezone

from bkcmsi.apps.weixin.admin import WxmpAccessTokenAdmin
from bkcmsi.apps.weixin.models import WeixinMpAccessToken

pytestmark = pytest.mark.django_db


def test_access_token_stored_encrypted():
    token = WeixinMpAccessToken.objects.create(wx_app_id="wx1", access_token="plain-token", expires=timezone.now())

    with connection.cursor() as cur:
        cur.execute("SELECT access_token FROM weixin_mp_access_token WHERE id = %s", [token.id])
        raw = cur.fetchone()[0]

    assert raw != "plain-token"
    assert WeixinMpAccessToken.objects.get(pk=token.pk).access_token == "plain-token"


def test_admin_hides_access_token(rf, admin_user):
    admin = WxmpAccessTokenAdmin(WeixinMpAccessToken, AdminSite())
    request = rf.get("/")
    request.user = admin_user

    assert "access_token" not in admin.list_display
    assert "access_token" not in admin.search_fields
    assert "access_token" not in admin.get_form(request).base_fields
    assert admin.has_add_permission(request) is False


def test_migration_clears_cached_tokens():
    WeixinMpAccessToken.objects.create(wx_app_id="wx1", access_token="old-token", expires=timezone.now())
    migration = import_module("bkcmsi.apps.weixin.migrations.0002_alter_weixinmpaccesstoken_access_token")

    migration.clear_cached_tokens(apps, SimpleNamespace(connection=connection))

    assert not WeixinMpAccessToken.objects.exists()
