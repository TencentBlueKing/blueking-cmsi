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

from bkcmsi.apps.channel.constants import ChannelTypeEnum
from bkcmsi.apps.channel.data_models import get_channel_settings_cls


class TestSettingsClsRegistry:
    @pytest.mark.parametrize("channel_type", list(ChannelTypeEnum))
    def test_every_channel_type_registered(self, channel_type):
        """漏注册会导致该渠道 sensitive_fields 为空、凭证静默明文入库"""
        assert get_channel_settings_cls(channel_type) is not None

    def test_unknown_channel_type_raises(self):
        with pytest.raises(KeyError):
            get_channel_settings_cls("no-such-channel")


class TestSensitiveFieldsDeclaration:
    @pytest.mark.parametrize(
        ("channel_type", "expected"),
        [
            ("mail", {"smtp_pwd"}),
            ("sms", {"qcloud_app_key"}),
            ("voice", {"qcloud_app_key"}),
            ("weixin", {"wx_secret", "wx_token", "corp_secret", "default_sender"}),
            ("rtx", {"default_sender"}),
        ],
    )
    def test_declared_sensitive_fields(self, channel_type, expected):
        assert set(get_channel_settings_cls(channel_type).sensitive_fields) == expected

    @pytest.mark.parametrize("channel_type", list(ChannelTypeEnum))
    def test_sensitive_fields_are_real_model_fields(self, channel_type):
        """sensitive_fields 必须是模型上真实存在的字段，防止字段改名后声明失配"""
        cls = get_channel_settings_cls(channel_type)
        assert set(cls.sensitive_fields) <= set(cls.model_fields)
