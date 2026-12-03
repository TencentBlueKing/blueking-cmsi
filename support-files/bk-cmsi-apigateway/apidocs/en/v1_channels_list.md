### Functional description

Get the current supported notification channel types, note that in a multi-tenant environment, the list of channels supported by each tenant may be different, for example, A tenant may support SMS, while B tenant does not;

### Request Parameters

#### Description

| Header            | Value    | Description                                                |
|-------------------|----------|------------------------------------------------------------|
| blueking-language | en/zh-cn | Language setting(en:English, zh-cn:Chinese, default zh-cn) |

#### Example

```
GET /api/v1/channels/list HTTP/1.1
Host: example.com
blueking-language: en
```

### Response Result

#### Description

| Field | Type | Description                              |
|-------|------|------------------------------------------|
| data  | list | result data, details are described below |

data

| Field   | Type   | Description                                                        |
|---------|--------|--------------------------------------------------------------------|
| type    | string | message type                                                       |
| name    | string | message type name(return English when header blueking-language=en) |
| enabled | bool   | activation or not                                                  |
| icon    | string | icon base64 encoded data                                           |

#### Example

```json
{
  "data": [
    {
      "type": "mail",
      "name": "邮件",
      "enabled": true,
      "icon": "iVBORw0KGgoAAAANSUhEUgAA..."
    },
    {
      "type": "sms",
      "name": "短信",
      "enabled": true,
      "icon": "iVBORw0KGgoAAAANSUhEUgAA..."
    },
    {
      "type": "voice",
      "name": "语音",
      "enabled": true,
      "icon": "iVBORw0KGgoAAAANSUhEUgAA..."
    },
    {
      "type": "weixin",
      "name": "微信",
      "enabled": true,
      "icon": "iVBORw0KGgoAAAANSUhEUgAA..."
    }
  ]
}
```
