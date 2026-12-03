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

import pytest

from bkcmsi.apps.channel.models import AdapterRoute, ChannelType, TenantChannel


@pytest.fixture
def mail_channel_type(db):
    ct, _ = ChannelType.objects.get_or_create(type="mail", defaults={"name": "邮件"})
    return ct


@pytest.fixture
def sms_channel_type(db):
    ct, _ = ChannelType.objects.get_or_create(type="sms", defaults={"name": "短信"})
    return ct


@pytest.fixture
def voice_channel_type(db):
    ct, _ = ChannelType.objects.get_or_create(type="voice", defaults={"name": "语音"})
    return ct


@pytest.fixture
def weixin_channel_type(db):
    ct, _ = ChannelType.objects.get_or_create(type="weixin", defaults={"name": "微信"})
    return ct


@pytest.fixture
def default_mail_channel(mail_channel_type, db):
    tc, _ = TenantChannel.objects.get_or_create(
        tenant_id="default",
        channel_type=mail_channel_type,
        defaults={
            "settings": {
                "smtp_host": "smtp.example.com",
                "smtp_port": 25,
                "smtp_user": "test@example.com",
                "smtp_pwd": "password",
                "smtp_usessl": False,
                "smtp_usetls": False,
                "mail_sender": "test@example.com",
            },
        },
    )
    return tc


@pytest.fixture
def tenant_mail_channel(mail_channel_type, db):
    return TenantChannel.objects.create(
        tenant_id="tenant_a",
        channel_type=mail_channel_type,
        settings={
            "smtp_host": "smtp.tenant.com",
            "smtp_port": 465,
            "smtp_user": "admin@tenant.com",
            "smtp_pwd": "secret",
            "smtp_usessl": True,
            "smtp_usetls": False,
            "mail_sender": "admin@tenant.com",
        },
    )


@pytest.fixture
def custom_mail_channel(mail_channel_type, db):
    return TenantChannel.objects.create(
        tenant_id="tenant_custom",
        channel_type=mail_channel_type,
        custom_channel_url="http://custom-mail.example.com/send",
        settings={},
    )


@pytest.fixture
def default_sms_channel(sms_channel_type, db):
    tc, _ = TenantChannel.objects.get_or_create(
        tenant_id="default",
        channel_type=sms_channel_type,
        defaults={
            "settings": {
                "qcloud_app_id": "test_app_id",
                "qcloud_app_key": "test_app_key",
                "qcloud_sms_sign": "test_sign",
            },
        },
    )
    return tc


@pytest.fixture
def data_source_route_builtin(db):
    return AdapterRoute.objects.create(
        tenant_id="tenant_a",
        data_source_id=1,
        adapter_id="builtin",
    )


@pytest.fixture
def data_source_route_partner(db):
    return AdapterRoute.objects.create(
        tenant_id="tenant_a",
        data_source_id=2,
        adapter_id="partner_example",
    )


@pytest.fixture
def data_source_route_offshore(db):
    return AdapterRoute.objects.create(
        tenant_id="tenant_a",
        data_source_id=3,
        adapter_id="tof_external",
    )
