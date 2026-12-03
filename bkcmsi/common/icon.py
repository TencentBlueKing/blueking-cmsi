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

import base64
import logging
import os

from django.conf import settings
from django.utils.encoding import force_str

ICON_DIR = settings.ICON_DIR


def get_base64_icon(name: str, enabled: bool) -> str:
    """获取 base64 格式图标图像文件。当前仅支持：weixin, sms, mail, voice
    :param name: 图标名
    :param enabled: 渠道是否启动
    :raises ValueError: 当提供的 name 有误时
    """
    icon_base_map = {
        "weixin": ("wechat_active.ico", "wechat_inactive.ico"),
        "sms": ("sms_active.ico", "sms_inactive.ico"),
        "mail": ("mail_active.ico", "mail_inactive.ico"),
        "voice": ("voice_active.ico", "voice_inactive.ico"),
        "rtx": ("default_active.ico", "default_inactive.ico"),
    }
    icon_name = icon_base_map.get(name)
    if icon_name:
        icon_name = icon_name[0] if enabled else icon_name[1]
    if not icon_name:
        raise ValueError(f"Invalid icon name: '{name}'. Supported icons: weixin, sms, mail, voice, rtx")
    try:
        with open(os.path.join(ICON_DIR, icon_name), "rb") as f:
            return force_str(base64.b64encode(f.read()))
    except Exception:  # pylint: disable=broad-except
        logging.warning(
            "Failed to load icon file: %s",
            os.path.join(ICON_DIR, icon_name),
        )
        return ""
