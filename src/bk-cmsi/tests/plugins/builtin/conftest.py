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


@pytest.fixture
def mail_settings():
    return {
        "smtp_host": "smtp.example.com",
        "smtp_port": 25,
        "smtp_user": "test@example.com",
        "smtp_pwd": "password",
        "smtp_usessl": False,
        "smtp_usetls": False,
        "mail_sender": "test@example.com",
    }


@pytest.fixture
def sms_settings():
    return {
        "qcloud_app_id": "test_app_id",
        "qcloud_app_key": "test_app_key",
        "qcloud_sms_sign": "test_sign",
    }
