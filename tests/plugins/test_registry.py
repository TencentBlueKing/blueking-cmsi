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

"""Tests for bkcmsi.plugins.registry module."""

import pytest

from bkcmsi.plugins.base import ChannelAdapter
from bkcmsi.plugins.models import AdapterContext, AdapterSendResult
from bkcmsi.plugins.registry import (
    _adapter_cls_map,
    get_adapter_cls,
    get_all_adapters,
    get_all_credential_headers,
    is_adapter_exists,
    register_adapter,
)
from bkcmsi.utils import log_scrubber


@pytest.fixture(autouse=True)
def _isolate_adapter_registry():
    """使用空注册表执行测试，并在测试后恢复应用已注册的 adapter。"""
    original = dict(_adapter_cls_map)
    _adapter_cls_map.clear()
    yield
    _adapter_cls_map.clear()
    _adapter_cls_map.update(original)


# --- Mock adapter classes for testing ---


class MockBuiltinAdapter(ChannelAdapter):
    """Mock builtin adapter with id='builtin'."""

    id = "builtin"

    def send(
        self,
        channel_type: str,
        channel_settings: dict,
        users: list[dict],
        message_data: dict,
        context: AdapterContext | None = None,
    ) -> AdapterSendResult:
        return AdapterSendResult()


class MockCustomAdapter(ChannelAdapter):
    """Mock custom adapter with id='custom_foo'."""

    id = "custom_foo"

    def send(
        self,
        channel_type: str,
        channel_settings: dict,
        users: list[dict],
        message_data: dict,
        context: AdapterContext | None = None,
    ) -> AdapterSendResult:
        return AdapterSendResult()


class MockTrustedExternalAdapter(ChannelAdapter):
    """Mock trusted external adapter with a stable id."""

    id = "partner_stable"

    def send(
        self,
        channel_type: str,
        channel_settings: dict,
        users: list[dict],
        message_data: dict,
        context: AdapterContext | None = None,
    ) -> AdapterSendResult:
        return AdapterSendResult()


class MockAdapterWithHeaders(ChannelAdapter):
    """Mock adapter that returns credential headers."""

    id = "custom_with_headers"

    @classmethod
    def get_credential_headers(cls) -> dict[str, str]:
        return {"X-Auth-Token": "header-auth-token", "X-API-Key": "header-api-key"}

    def send(
        self,
        channel_type: str,
        channel_settings: dict,
        users: list[dict],
        message_data: dict,
        context: AdapterContext | None = None,
    ) -> AdapterSendResult:
        return AdapterSendResult()


class MockAdapterWithEmptyId(ChannelAdapter):
    """Mock adapter with empty id - for testing RuntimeError."""

    id = ""

    def send(
        self,
        channel_type: str,
        channel_settings: dict,
        users: list[dict],
        message_data: dict,
        context: AdapterContext | None = None,
    ) -> AdapterSendResult:
        return AdapterSendResult()


# --- register_adapter tests ---


class TestRegisterAdapter:
    def test_register_builtin_id(self):
        """Builtin adapter id ('builtin') can be registered."""
        register_adapter(MockBuiltinAdapter)
        assert is_adapter_exists("builtin")
        assert get_adapter_cls("builtin") is MockBuiltinAdapter

    def test_register_id_without_prefix(self):
        """id 只要求非空且唯一，不要求前缀"""
        register_adapter(MockTrustedExternalAdapter)
        assert is_adapter_exists("partner_stable")
        assert get_adapter_cls("partner_stable") is MockTrustedExternalAdapter

    def test_register_custom_prefix_id(self):
        """Custom adapter id starting with 'custom_' can be registered."""
        register_adapter(MockCustomAdapter)
        assert is_adapter_exists("custom_foo")
        assert get_adapter_cls("custom_foo") is MockCustomAdapter

    def test_register_duplicate_raises_runtime_error(self):
        """Registering same adapter id twice raises RuntimeError."""
        register_adapter(MockBuiltinAdapter)
        with pytest.raises(RuntimeError, match=r"Adapter 'builtin' already registered"):
            register_adapter(MockBuiltinAdapter)

    def test_register_empty_id_raises_runtime_error(self):
        """Adapter with empty id raises RuntimeError."""
        with pytest.raises(RuntimeError, match=r"must define id"):
            register_adapter(MockAdapterWithEmptyId)

    def test_register_registers_credential_headers_for_log_scrubbing(self, monkeypatch):
        monkeypatch.setattr(log_scrubber, "_registered_sensitive_headers", set())
        register_adapter(MockAdapterWithHeaders)

        assert {"header-auth-token", "header-api-key"} <= log_scrubber._registered_sensitive_headers


# --- get_adapter_cls tests ---


class TestGetAdapterCls:
    def test_get_adapter_cls_found(self):
        """get_adapter_cls returns the registered adapter class."""
        register_adapter(MockCustomAdapter)
        result = get_adapter_cls("custom_foo")
        assert result is MockCustomAdapter

    def test_get_adapter_cls_not_found_raises_not_implemented_error(self):
        """get_adapter_cls raises NotImplementedError when adapter not registered."""
        with pytest.raises(NotImplementedError, match=r"Adapter 'nonexistent' not registered"):
            get_adapter_cls("nonexistent")


# --- is_adapter_exists tests ---


class TestIsAdapterExists:
    def test_is_adapter_exists_true(self):
        """is_adapter_exists returns True when adapter is registered."""
        register_adapter(MockCustomAdapter)
        assert is_adapter_exists("custom_foo") is True

    def test_is_adapter_exists_false(self):
        """is_adapter_exists returns False when adapter is not registered."""
        assert is_adapter_exists("nonexistent") is False


# --- get_all_adapters tests ---


class TestGetAllAdapters:
    def test_get_all_adapters_returns_all_registered(self):
        """get_all_adapters returns dict of all registered adapters."""
        register_adapter(MockBuiltinAdapter)
        register_adapter(MockCustomAdapter)
        result = get_all_adapters()
        assert result == {"builtin": MockBuiltinAdapter, "custom_foo": MockCustomAdapter}

    def test_get_all_adapters_returns_copy(self):
        """get_all_adapters returns a copy, not the internal dict."""
        register_adapter(MockBuiltinAdapter)
        result = get_all_adapters()
        result["mutated"] = "should not affect registry"
        assert "mutated" not in get_all_adapters()

    def test_get_all_adapters_empty_when_none_registered(self):
        """get_all_adapters returns empty dict when no adapters registered."""
        result = get_all_adapters()
        assert result == {}


# --- get_all_credential_headers tests ---


class TestGetAllCredentialHeaders:
    def test_get_all_credential_headers_collects_from_all_adapters(self):
        """get_all_credential_headers collects headers from all registered adapters."""
        register_adapter(MockAdapterWithHeaders)
        register_adapter(MockCustomAdapter)  # default returns {}
        result = get_all_credential_headers()
        assert result == {"X-Auth-Token": "header-auth-token", "X-API-Key": "header-api-key"}

    def test_get_all_credential_headers_merges_multiple_adapters(self):
        """get_all_credential_headers merges headers from multiple adapters."""
        register_adapter(MockAdapterWithHeaders)

        class AnotherAdapterWithHeaders(ChannelAdapter):
            id = "custom_another"

            @classmethod
            def get_credential_headers(cls) -> dict[str, str]:
                return {"X-Another": "another-value"}

            def send(self, channel_type, channel_settings, users, message_data, context=None):
                return AdapterSendResult()

        register_adapter(AnotherAdapterWithHeaders)
        result = get_all_credential_headers()
        assert "X-Auth-Token" in result
        assert "X-Another" in result
        assert result["X-Another"] == "another-value"

    def test_get_all_credential_headers_empty_when_no_adapters(self):
        """get_all_credential_headers returns empty dict when no adapters registered."""
        result = get_all_credential_headers()
        assert result == {}

    def test_get_all_credential_headers_empty_when_adapters_return_empty(self):
        """get_all_credential_headers returns empty dict when all adapters return empty."""
        register_adapter(MockBuiltinAdapter)
        register_adapter(MockCustomAdapter)
        result = get_all_credential_headers()
        assert result == {}
