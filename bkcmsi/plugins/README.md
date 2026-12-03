# bk-cmsi 适配器插件开发指南

## 目录结构

假设你要开发名为 Fox 的适配器插件，需要在 `bkcmsi/plugins/` 下新建 fox 目录：

```
bkcmsi/plugins/
├── base.py           # ChannelAdapter
├── registry.py       # 注册表
├── models.py         # AdapterContext, AdapterSendResult, DeliveryItem
├── constants.py      # AddressType, RecipientFailureReason 等常量
├── exceptions.py     # BaseAdapterError：整批无法投递时抛出
│
├── builtin/          # 内置适配器
└── fox/              # ← 你的插件
    ├── __init__.py   # 注册插件
    ├── adapter.py    # FoxAdapter 实现
    ├── base.py       # 按渠道拆分的 Handler 基类（可选，插件内部实现）
    └── exceptions.py # 异常定义（可选）
```

## 框架核心概念

### ChannelAdapter — 适配器基类

每个适配器必须继承 `ChannelAdapter`。协议只有两项要求：实现 `send`，并用 `accepted_address_types` 声明各渠道接受的地址类型。

```python
class ChannelAdapter(ABC):
    id: str                                            # 适配器唯一标识
    accepted_address_types: dict[str, AddressType]     # 渠道 → 该渠道接受的地址类型

    @classmethod
    def get_credential_headers(cls) -> dict[str, str]:
        """声明适配器需要的凭据 Header，框架会自动提取并传入 context.extra_credentials"""
        return {}

    @abstractmethod
    def send(
        self,
        channel_type: str,          # 渠道类型，如 "sms", "mail"
        channel_settings: dict,     # 渠道配置（来自 TenantChannel.settings）
        items: list[DeliveryItem],  # 已确定地址的投递项
        message_data: dict,         # 消息内容
        context: AdapterContext | None = None,  # 调用上下文（凭据等）
    ) -> AdapterSendResult:
        pass
```

### DeliveryItem 与能力声明

核心会在调用 `send` 之前把收件人解析为 `DeliveryItem`：`key` 用于在结果中标识收件人，`address` 是已确定的投递地址（`AddressType` 为 `email`、`phone`、`login_name`、`weixin_id` 之一，手机号额外带 `country_code`）。适配器只需把地址交给下游，并按 `item.key` 回报结果。

适配器通过 `accepted_address_types` 为每个渠道声明一种地址类型：

- 蓝鲸用户（`receiver__username`）：核心从 bk-user 用户信息中取这一项，取不到时在本地判定失败，不会调用适配器；
- 直传联系方式（`receiver`）：地址类型由渠道决定（见 `plugins/constants.py` 的 `CONTACT_ADDRESS_TYPES`：邮件为 `email`、短信和语音为 `phone`、微信为 `weixin_id`、企业微信为 `login_name`），与适配器声明的不一致时整批在本地判定失败。同一套下游网关若需支持不同地址类型（例如内部用户按 `login_name`、外部联系人按 `email`），应拆成两个独立的适配器并分别配置路由。

未声明的渠道视为不支持，`configure_route` 保存路由时也会按它校验。

```python
accepted_address_types = {
    "mail": AddressType.LOGIN_NAME,
    "sms": AddressType.LOGIN_NAME,
}
```

### AdapterContext — 调用上下文

- `extra_credentials`：按 `get_credential_headers` 声明从请求 Header 中取到的凭据。
- `sender`：调用方应用在该渠道上绑定的发送方（`Sender(value, type)`），来自 `SenderBinding`，由 `configure_sender` 管理。核心不解释 `value` 和 `type` 的含义，由适配器自行约定；未绑定时为 `None`，适配器使用自己的默认发送方。例如企业微信适配器可约定只接受 `app`（应用号）和 `robot`（群机器人），其他取值按配置错误处理。

### AdapterSendResult — 发送结果

`send` 按收件人返回成败，没有出现在 `failed` 中的收件人视为成功：

```python
@dataclass(frozen=True)
class AdapterSendResult:
    succeeded: list[str] = []                    # 成功的 item.key
    failed: dict[str, RecipientFailureReason] = {}        # 失败的 item.key → 失败原因
    message: str = ""                            # 结果说明
```

### BaseAdapterError — 整批无法投递

配置缺失、渠道不支持、下游不可用等导致**整批**收件人都无法投递时，抛出 `BaseAdapterError` 的子类，不要返回结果。
异常类通过 `code` 声明失败原因，框架会把这一批收件人都以该原因记为失败，其他适配器的批次不受影响：

```python
from bkcmsi.plugins.constants import RecipientFailureReason
from bkcmsi.plugins.exceptions import BaseAdapterError, UnsupportedChannelError


class FoxConfigError(BaseAdapterError):
    code = RecipientFailureReason.CONFIG_ERROR
```

`UnsupportedChannelError`（`CHANNEL_ERROR`）由框架提供，可直接使用。未捕获的其他异常同样只影响本批次，原因记为 `SEND_FAILED`。

### RecipientFailureReason — 收件人失败原因

描述单个收件人为什么没有发送成功；整批失败时，异常类的 `code` 也取自这里，并记到这一批的每个收件人上。

| 原因 | 说明 |
|--------|------|
| `SEND_FAILED` | 发送失败（兜底） |
| `CONFIG_ERROR` | 配置缺失/无效 |
| `REQUEST_ERROR` | 下游 API 请求失败 |
| `INVALID_RECEIVER` | 接收人无效 |
| `CHANNEL_ERROR` | 渠道不支持/不可用 |

## 实现步骤

### 1. 实现适配器 (adapter.py)

```python
from bkcmsi.plugins.base import ChannelAdapter
from bkcmsi.plugins.constants import AddressType
from bkcmsi.plugins.exceptions import UnsupportedChannelError
from bkcmsi.plugins.models import AdapterContext, AdapterSendResult, DeliveryItem

from .exceptions import FoxConfigError
from .sms import FoxSMSHandler


class FoxAdapter(ChannelAdapter):
    id = "fox"  # 全局唯一

    accepted_address_types = {"sms": AddressType.PHONE}
    # 插件内部按渠道选择 Handler
    channel_handler_map = {"sms": FoxSMSHandler}

    def send(
        self,
        channel_type: str,
        channel_settings: dict,
        items: list[DeliveryItem],
        message_data: dict,
        context: AdapterContext | None = None,
    ) -> AdapterSendResult:
        handler_cls = self.channel_handler_map.get(channel_type)
        if not handler_cls:
            raise UnsupportedChannelError(f"FoxAdapter does not support channel type: {channel_type}")
        if not channel_settings.get("api_key"):
            raise FoxConfigError("Missing api_key in channel_settings")

        # 下游请求失败时由 handler 抛出 BaseAdapterError 子类
        handler_cls().handle(channel_settings, [item.address for item in items], message_data)
        return AdapterSendResult(succeeded=[item.key for item in items])
```

### 2. （可选）按渠道拆分 Handler

Handler 是插件内部的组织方式，框架不调用、也不约束它；构造参数、方法签名都由插件自己决定。适配器支持多种渠道时，可以为每种渠道实现一个 Handler，在 `send` 中按渠道选择：

```python
from bkcmsi.plugins.models import Address


class FoxSMSHandler:
    def handle(self, settings: dict, receivers: list[Address], message_data: dict) -> dict:
        # 调用下游 API 发送短信：address.value 为手机号，address.country_code 为国际区号
        mobiles = [f"+{address.country_code} {address.value}" for address in receivers]
        ...
        return {"msg_id": "xxx"}
```

### 3. 注册插件 (__init__.py)

```python
from bkcmsi.plugins.registry import register_adapter

from .adapter import FoxAdapter

register_adapter(FoxAdapter)
```

### 4. （可选）凭据透传

如果适配器需要从请求 Header 中获取调用方凭据，重写 `get_credential_headers`：

```python
class FoxAdapter(ChannelAdapter):
    @classmethod
    def get_credential_headers(cls) -> dict[str, str]:
        # key: context.extra_credentials 中的键名
        # value: 对应的 HTTP Header 名
        return {
            "fox_api_key": "X-Bk-Cmsi-Fox-Api-Key",
        }

    def send(self, ..., context=None):
        # 框架会自动提取 Header 值并注入 context.extra_credentials
        api_key = context.extra_credentials.get("fox_api_key") if context else None
        ...
```

## 注意事项

- 适配器 `id` 必须非空且全局唯一，重复注册会在启动时报错；建议带上组织或产品名，避免与其他插件撞名
- 建议参考 `bkcmsi/plugins/builtin/` 的完整实现作为范例
- 日志规范：预期错误使用 `logger.error()`，未知异常使用 `logger.exception()`，统一加 `[request_id=%s]` 前缀；`BaseAdapterError` 与未捕获异常由框架统一记录日志，适配器无需重复记录

## 部署

### ConfigMap 打包

```bash
make package-plugin name=fox
kubectl apply -f bk-cmsi-plugin-fox.yaml
```

### 配置路由

```bash
python manage.py configure_route default --data-source-id=3 --adapter-id=fox
```
