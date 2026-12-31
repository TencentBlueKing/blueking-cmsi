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

from blue_krill.models.fields import EncryptField
from django.db import models
from django.utils import timezone


class WeixinMpAccessToken(models.Model):
    """保存微信公众号业务的 AccessToken"""

    wx_app_id = models.CharField("微信 APPID", max_length=128)
    access_token = EncryptField(verbose_name="凭证")
    expires = models.DateTimeField("凭证过期时间")
    last_updated_time = models.DateTimeField("最后访问时间", default=timezone.now)

    class Meta:
        db_table = "weixin_mp_access_token"
        verbose_name = "微信公众号 AccessToken"
        verbose_name_plural = "微信公众号 AccessToken"

    def __str__(self):
        return self.wx_app_id

    def touch(self):
        self.last_updated_time = timezone.now()

    def has_expired(self):
        return self.expires_in() < 300

    def expires_in(self):
        """返回该 token 还有多少秒过期"""
        return int((self.expires - timezone.now()).total_seconds())

    def get_info(self):
        return {
            "access_token": self.access_token,
            "expires_in": self.expires_in(),
        }
