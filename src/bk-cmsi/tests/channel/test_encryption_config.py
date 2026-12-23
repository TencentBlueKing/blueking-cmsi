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

from blue_krill.encrypt.handler import EncryptHandler

from bkcmsi.apps.channel.constants import SENSITIVE_MASK


class TestSensitiveConstants:
    def test_mask_value(self):
        assert SENSITIVE_MASK == "*******"


class TestEncryptHandlerRoundTrip:
    """验证项目配置下加解密可用，即密钥与算法配置已正确生效"""

    def test_encrypt_decrypt_with_project_settings(self):
        handler = EncryptHandler()
        assert handler.decrypt(handler.encrypt("s3cret")) == "s3cret"

    def test_ciphertext_differs_from_plaintext(self):
        handler = EncryptHandler()
        assert handler.encrypt("s3cret") != "s3cret"
