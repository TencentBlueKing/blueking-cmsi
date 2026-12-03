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

import json
import os
import sys
import types

import pytest
from django.core.exceptions import ImproperlyConfigured

from bkcmsi.config import kms


def _install_sdk(monkeypatch, plaintext: str):
    module = types.ModuleType("bk_kms")

    class CryptoError(Exception):
        pass

    class CryptoBackendUnavailableError(CryptoError):
        pass

    def decrypt(*, envelope: str, private_key: str) -> str:
        assert envelope
        assert private_key
        return plaintext

    module.CryptoError = CryptoError
    module.CryptoBackendUnavailableError = CryptoBackendUnavailableError
    module.decrypt = decrypt
    monkeypatch.setitem(sys.modules, "bk_kms", module)
    return module


def _enable(monkeypatch, tmp_path, plaintext: str, **environ):
    envelope = tmp_path / "envelope"
    envelope.write_text("envelope-body\n", encoding="utf-8")
    monkeypatch.setattr(kms, "KMS_ENVELOPE_PATH", envelope)
    monkeypatch.setenv("ENABLE_KMS", "True")
    monkeypatch.setenv("BK_CMSI_KMS_PRIVATE_KEY", "private-key")
    monkeypatch.delenv("REDIS_USE_SENTINEL", raising=False)
    for name, value in environ.items():
        monkeypatch.setenv(name, value)
    _install_sdk(monkeypatch, plaintext)
    return envelope


def _credentials(**overrides):
    credentials = {
        "bkapp_id_secret": {"default": {"app_code": "bk_cmsi", "app_secret": "$app-secret"}},
        "mysql": {"default": {"username": "cmsi-user", "password": "mysql-password"}},
        "redis": {"default": {"password": "redis-password", "sentinel_password": "sentinel-password"}},
        "encryption": {"bkkrill_secret_key": "A" * 43 + "="},
    }
    credentials.update(overrides)
    return json.dumps(credentials)


def test_disabled_flag_keeps_environment_and_skips_envelope(monkeypatch, tmp_path):
    monkeypatch.delenv("ENABLE_KMS", raising=False)
    monkeypatch.setenv("BK_APP_SECRET", "legacy-secret")
    missing = tmp_path / "missing"
    monkeypatch.setattr(kms, "KMS_ENVELOPE_PATH", missing)

    env = kms.get_env()

    assert env.str("BK_APP_SECRET") == "legacy-secret"
    assert not missing.exists()


@pytest.mark.parametrize("flag", ["", "false", "False", "TRUE", " true", "True ", "1", "yes"])
def test_only_exact_true_enables_kms(monkeypatch, flag):
    monkeypatch.setenv("ENABLE_KMS", flag)
    monkeypatch.delenv("BK_CMSI_KMS_PRIVATE_KEY", raising=False)

    env = kms.get_env()

    assert env.str("ENABLE_KMS") == flag


def test_enabled_overrides_credentials_without_changing_environment(monkeypatch, tmp_path):
    _enable(monkeypatch, tmp_path, _credentials(), REDIS_USE_SENTINEL="true")
    monkeypatch.setenv("BK_APP_SECRET", "legacy-secret")
    monkeypatch.setenv("MYSQL_HOST", "mysql.internal")
    original_secret = os.environ["BK_APP_SECRET"]

    env = kms.get_env()

    assert env.str("BK_APP_CODE") == "bk_cmsi"
    assert env.str("BK_APP_SECRET") == "$app-secret"
    assert env.str("MYSQL_USER") == "cmsi-user"
    assert env.str("MYSQL_PASSWORD") == "mysql-password"
    assert env.str("REDIS_PASSWORD") == "redis-password"
    assert env.str("REDIS_SENTINEL_PASSWORD") == "sentinel-password"
    assert env.str("BKKRILL_ENCRYPT_SECRET_KEY") == "A" * 43 + "="
    assert env.str("MYSQL_HOST") == "mysql.internal"
    assert os.environ["BK_APP_SECRET"] == original_secret


def test_optional_credentials_are_not_required_when_features_are_off(monkeypatch, tmp_path):
    payload = json.loads(_credentials())
    del payload["redis"]["default"]["sentinel_password"]
    _enable(monkeypatch, tmp_path, json.dumps(payload))

    env = kms.get_env()

    assert env.str("REDIS_PASSWORD") == "redis-password"
    assert env.str("REDIS_SENTINEL_PASSWORD", "absent") == "absent"


@pytest.mark.parametrize(
    ("path", "options"),
    [
        (("encryption", "bkkrill_secret_key"), {}),
        (("redis", "default", "sentinel_password"), {"REDIS_USE_SENTINEL": "true"}),
    ],
)
def test_missing_required_field_fails_closed(monkeypatch, tmp_path, path, options):
    payload = json.loads(_credentials())
    cursor = payload
    for part in path[:-1]:
        cursor = cursor[part]
    cursor[path[-1]] = "  "
    _enable(monkeypatch, tmp_path, json.dumps(payload), **options)

    with pytest.raises(ImproperlyConfigured, match="\\.".join(path)):
        kms.get_env()


def test_missing_private_key_fails(monkeypatch):
    monkeypatch.setenv("ENABLE_KMS", "true")
    monkeypatch.delenv("BK_CMSI_KMS_PRIVATE_KEY", raising=False)

    with pytest.raises(ImproperlyConfigured, match="BK_CMSI_KMS_PRIVATE_KEY"):
        kms.get_env()


def test_missing_envelope_does_not_include_secret_values(monkeypatch, tmp_path):
    missing = tmp_path / "missing"
    monkeypatch.setattr(kms, "KMS_ENVELOPE_PATH", missing)
    monkeypatch.setenv("ENABLE_KMS", "True")
    monkeypatch.setenv("BK_CMSI_KMS_PRIVATE_KEY", "super-secret-key")

    with pytest.raises(ImproperlyConfigured, match="Unable to read KMS credential envelope") as exc_info:
        kms.get_env()

    assert "super-secret-key" not in str(exc_info.value)


def test_decrypt_error_hides_sdk_message(monkeypatch, tmp_path):
    module = _install_sdk(monkeypatch, "unused")

    def decrypt(*, envelope: str, private_key: str) -> str:
        raise module.CryptoError("plaintext-password")

    module.decrypt = decrypt
    envelope = tmp_path / "envelope"
    envelope.write_text("envelope-body", encoding="utf-8")
    monkeypatch.setattr(kms, "KMS_ENVELOPE_PATH", envelope)
    monkeypatch.setenv("ENABLE_KMS", "True")
    monkeypatch.setenv("BK_CMSI_KMS_PRIVATE_KEY", "private-key")

    with pytest.raises(ImproperlyConfigured, match="Unable to decode or decrypt") as exc_info:
        kms.get_env()

    assert "plaintext-password" not in str(exc_info.value)
