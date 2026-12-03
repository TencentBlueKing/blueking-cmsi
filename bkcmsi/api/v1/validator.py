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

import phonenumbers
from email_validator import EmailNotValidError, validate_email

from bkcmsi.common.error_codes import error_codes


def valid_email(email: str) -> bool:
    try:
        validate_email(email, check_deliverability=False)
    except EmailNotValidError:
        return False

    return True


def valid_phone(phone: str) -> bool:
    # default country code is CN
    try:
        parsed = phonenumbers.parse(phone, "CN")
        return phonenumbers.is_valid_number(parsed)
    except phonenumbers.NumberParseException:
        return False


def validate_email_receiver(receiver: list[str]) -> list[str]:
    invalid = [r for r in receiver if not valid_email(r)]
    if invalid:
        raise error_codes.INVALID_ARGUMENT.f(
            "User message failed to send. The following users contact format are incorrect: %s, please check"
            % ",".join(invalid)
        )
    return receiver


def validate_phone_receiver(receiver: list[dict]) -> list[dict]:
    invalid = [r["phone"] for r in receiver if not valid_phone(r["phone"])]
    if invalid:
        raise error_codes.INVALID_ARGUMENT.f(
            "User message failed to send. The following users contact format are incorrect: %s, please check"
            % ",".join(invalid)
        )
    return receiver
