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
from django.core.validators import MinValueValidator
from django.db import models, transaction
from django.db.models import UniqueConstraint

from bkcmsi.common.models import TimestampedModel

from .constants import (
    SENSITIVE_MASK,
    ChannelTypeEnum,
    QuotaScopeEnum,
    QuotaWindowEnum,
    RecipientType,
)
from .data_models import get_channel_settings_cls
from .managers import TenantChannelManager


class ChannelType(models.Model):
    type = models.CharField(max_length=32, choices=ChannelTypeEnum.get_choices(), verbose_name="渠道类型", unique=True)
    name = models.CharField(max_length=255, verbose_name="渠道名称")

    class Meta:
        verbose_name = "渠道类型"
        verbose_name_plural = "渠道类型"

    def __str__(self):
        return self.type


class TenantChannel(models.Model):
    tenant_id = models.CharField(max_length=255, verbose_name="租户 ID")
    channel_type = models.ForeignKey(ChannelType, on_delete=models.CASCADE, verbose_name="渠道")

    custom_channel_url = models.CharField(
        max_length=255,
        verbose_name="自定义渠道 URL",
        blank=True,
        default="",
    )

    settings = models.JSONField(verbose_name="渠道配置")

    enabled = models.BooleanField(default=True, verbose_name="是否启用")

    objects = TenantChannelManager()

    @property
    def is_customized(self):
        return bool(self.custom_channel_url)

    class Meta:
        verbose_name = "租户消息渠道"
        verbose_name_plural = "租户消息渠道"
        constraints = [
            UniqueConstraint(
                fields=["tenant_id", "channel_type"],
                name="unique_tenant_channel_type",
            )
        ]

    def __str__(self):
        return f"{self.tenant_id} - {self.channel_type.name}"

    def get_settings(self) -> dict:
        """返回含真实凭证的配置

        注意：结果包含敏感信息，接口暴露请谨慎使用
        """
        channel_settings = dict(self.settings)
        for info in self.sensitive_infos.all():
            if info.key in channel_settings:
                channel_settings[info.key] = info.value
        return channel_settings

    @transaction.atomic()
    def set_settings(self, settings: dict) -> None:
        channel_settings = dict(settings)
        for key in get_channel_settings_cls(self.channel_type.type).sensitive_fields:
            sensitive_val = channel_settings.get(key)
            # 如果 value 为空或为 SENSITIVE_MASK，则不进行替换
            if not sensitive_val or sensitive_val == SENSITIVE_MASK:
                continue

            TenantChannelSensitiveInfo.objects.update_or_create(
                channel=self, key=key, defaults={"value": sensitive_val}
            )
            channel_settings[key] = SENSITIVE_MASK

        self.settings = channel_settings
        self.save(update_fields=["settings"])


class AdapterRoute(TimestampedModel):
    """发送路由：决定某租户下、某渠道、某类收件人的消息交给哪个 adapter"""

    tenant_id = models.CharField(max_length=255, verbose_name="租户 ID")
    channel_type = models.CharField(
        max_length=32,
        blank=True,
        default="",
        choices=ChannelTypeEnum.get_choices(),
        verbose_name="渠道类型",
        help_text="为空表示对所有渠道生效",
    )
    recipient_type = models.CharField(
        max_length=16,
        choices=RecipientType.get_choices(),
        default=RecipientType.USER,
        verbose_name="收件人类型",
    )
    # 直传联系方式 data_source_id 为 0 而不是 NULL

    data_source_id = models.IntegerField(default=0, verbose_name="数据源 ID", help_text="仅收件人类型为蓝鲸用户时有效")
    adapter_id = models.CharField(max_length=64, verbose_name="适配器 ID")

    class Meta:
        verbose_name = "发送路由"
        verbose_name_plural = "发送路由"
        constraints = [
            UniqueConstraint(
                fields=["tenant_id", "channel_type", "recipient_type", "data_source_id"],
                name="unique_adapter_route",
            )
        ]

    def __str__(self):
        target = f"data_source({self.data_source_id})" if self.recipient_type == RecipientType.USER else "contact"
        return f"{self.tenant_id}/{self.channel_type or '*'}: {target} → {self.adapter_id}"


class SenderBinding(TimestampedModel):
    """调用方应用在某渠道上绑定的发送方，由该渠道的 adapter 解释"""

    tenant_id = models.CharField(max_length=255, verbose_name="租户 ID")
    app_code = models.CharField(max_length=64, verbose_name="应用 code")
    channel_type = models.CharField(max_length=32, choices=ChannelTypeEnum.get_choices(), verbose_name="渠道类型")
    sender = models.CharField(max_length=128, verbose_name="发送方标识")
    sender_type = models.CharField(
        max_length=16,
        blank=True,
        default="",
        verbose_name="发送方类型",
        help_text="取值由渠道的 adapter 约定，如企业微信的 app / robot",
    )
    enabled = models.BooleanField(default=True, verbose_name="是否启用")
    remark = models.CharField(max_length=255, blank=True, default="", verbose_name="备注")

    def __str__(self):
        return f"{self.tenant_id}/{self.app_code}/{self.channel_type} sender={self.sender} enabled={self.enabled}"

    class Meta:
        verbose_name = "发送方绑定"
        verbose_name_plural = "发送方绑定"
        constraints = [
            UniqueConstraint(
                fields=["tenant_id", "app_code", "channel_type"],
                name="unique_sender_binding",
            )
        ]
        indexes = [
            models.Index(
                fields=["tenant_id", "app_code", "channel_type", "enabled"],
                name="sender_lookup_idx",
            )
        ]


class TenantChannelSensitiveInfo(TimestampedModel):
    channel = models.ForeignKey(
        TenantChannel, on_delete=models.CASCADE, verbose_name="渠道", related_name="sensitive_infos"
    )
    key = models.CharField(verbose_name="配置字段路径", max_length=255)
    value = EncryptField(verbose_name="敏感信息值")

    class Meta:
        verbose_name = "渠道敏感信息配置"
        verbose_name_plural = "渠道敏感信息配置"
        constraints = [
            UniqueConstraint(fields=["channel", "key"], name="uniq_channel_key"),
        ]

    def __str__(self):
        return f"{self.channel_id} - {self.key}"


class Quota(TimestampedModel):
    """按接收人条数计量，日/月自然窗口。"""

    tenant_id = models.CharField(max_length=255, verbose_name="租户 ID")
    channel_type = models.CharField(max_length=32, choices=ChannelTypeEnum.get_choices(), verbose_name="渠道类型")
    app_code = models.CharField(max_length=64, blank=True, default="", verbose_name="应用 code")
    window = models.CharField(max_length=8, choices=QuotaWindowEnum.get_choices(), verbose_name="窗口")
    limit_value = models.IntegerField(validators=[MinValueValidator(1)], verbose_name="最大接收人条数")
    enabled = models.BooleanField(default=True, verbose_name="是否启用")
    remark = models.CharField(max_length=255, blank=True, default="", verbose_name="备注")

    class Meta:
        verbose_name = "发送配额"
        verbose_name_plural = "发送配额"
        constraints = [
            UniqueConstraint(
                fields=["tenant_id", "channel_type", "app_code", "window"],
                name="uniq_quota",
            ),
        ]
        indexes = [
            models.Index(fields=["tenant_id", "channel_type", "enabled"], name="quota_lookup_idx"),
        ]

    @property
    def scope(self):
        return QuotaScopeEnum.TENANT_APP_CHANNEL if self.app_code else QuotaScopeEnum.TENANT_CHANNEL

    def __str__(self):
        target = self.tenant_id if not self.app_code else f"{self.tenant_id}/{self.app_code}"
        return f"{self.scope} {target} {self.channel_type} {self.window}={self.limit_value}"
