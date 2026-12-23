
### 功能描述

获取当前支持的通知渠道类型，注意多租户环境每个租户对应的渠道列表可能有差异，例如 A 租户可能支持短信，B 租户不支持；

### 请求参数

#### 说明

| 请求头               | 值        | 说明                             |
|-------------------|----------|--------------------------------|
| blueking-language | en/zh-cn | 语言设置(en:英文, zh-cn:中文, 默认zh-cn) |


#### 示例

```
GET /api/v1/channels/list HTTP/1.1
Host: example.com
blueking-language: en
```

### 响应结果

#### 说明

| 字段   | 类型   | 描述              |
|------|------|-----------------|
| data | list | 结果数据，详细信息请见下面说明 |

data

| 字段      | 类型     | 描述                                               |
|---------|--------|--------------------------------------------------|
| type    | string | 消息类型                                             |
| name    | string | 消息类型名称(header头 blueking-language=en 时, name 返回英文 |
| enabled | bool   | 是否启用                                             |
| icon    | string | 图标base64编码数据                                     |

#### 示例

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
