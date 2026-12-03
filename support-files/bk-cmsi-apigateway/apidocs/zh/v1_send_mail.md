
### 功能描述

发送邮件

### 请求参数

#### 说明

| 字段                 | 类型     | 必选 | 描述                                                                                              |
|--------------------|--------|----|-------------------------------------------------------------------------------------------------|
| receiver           | list   | 否  | 邮件接收者列表，包含邮件完整地址，若 receiver、receiver__username 同时存在，以 receiver 为准。使用此字段时，消息通过默认适配器（builtin）直接发送 |
| receiver__username | list   | 否  | 邮件接收者用户名列表，包含蓝鲸用户唯一标识 bk_username，用户需在蓝鲸平台注册。使用此字段时，系统会自动查询用户信息并发送消息，单次请求上限为 100 个用户                |
| sender             | string | 否  | 发件人                                                                                             |
| title              | string | 是  | 邮件主题                                                                                            |
| content            | string | 是  | 邮件内容                                                                                            |
| cc                 | list   | 否  | 抄送人列表，包含邮件完整地址，若 cc、cc__username 同时存在，以 cc 为准                                                   |
| cc__username       | list   | 否  | 抄送人用户名列表，包含用户名，用户需在蓝鲸平台注册，若 cc、cc__username 同时存在，以 cc 为准                                        |
| body_format        | string | 否  | 邮件格式，包含'Html', 'Text'，默认为'Html'                                                                 |
| is_content_base64  | bool   | 否  | 邮件内容是否 base64 编码，默认 False，不编码，请使用 base64.b64encode 方法编码                                         |
| attachments        | list   | 否  | 邮件附件                                                                                            |

attachments

| 字段          | 类型     | 必选 | 描述                                                                                         |
|-------------|--------|----|--------------------------------------------------------------------------------------------|
| filename    | string | 是  | 文件名                                                                                        |
| content     | string | 是  | 文件内容，文件内容为原文件内容的 base64 编码字符串                                                              |
| type        | string | 否  | 文件类型，默认为文件名后缀，如 a.png 文件类型为 'png'                                                          |
| disposition | string | 否  | 文件 Content-Disposition，图片文件 (type=image, jpg, png, jpeg) 默认为 'inline'，其他文件默认为 'attachment' |
| content_id  | string | 否  | 文件 Content-ID，文件为图片文件时生效；默认为 '<文件名>'                                                       |

#### 关于 receiver 与 receiver__username 的区别

- **receiver**：直接传入邮箱地址，消息通过默认适配器（builtin SMTP）发送，不经过用户路由
- **receiver__username**：传入蓝鲸用户名（bk_username），系统会查询蓝鲸用户管理获取用户信息并自动发送消息
- 若同时传入 receiver 和 receiver__username，以 receiver 为准

#### 示例

通过邮箱地址直接发送：

```json
{
    "receiver": ["admin@bking.com"],
    "sender": "admin@bking.com",
    "title": "This is a Test",
    "content": "<html>Welcome to Blueking</html>"
}
```

通过用户名路由发送：

```json
{
    "receiver__username": ["zhangsan", "lisi"],
    "title": "This is a Test",
    "content": "<html>Welcome to Blueking</html>"
}
```

### 响应结果

#### 说明

- status 为 200：至少一个接收人发送成功。全部成功时 `summary.failed` 为 0；部分成功时 `summary.failed` 大于 0，失败的接收人见 `failed`，失败原因见 `details`
- 其他状态码：没有任何接收人发送成功，或请求未通过校验，响应体为 `error` 结构，见下文“错误响应”

| 字段   | 类型   | 描述              |
|------|------|-----------------|
| data | dict | 结果数据，详细信息请见下面说明 |

data

| 字段      | 类型     | 描述 |
|---------|--------|----|
| summary | dict   | 汇总信息 |
| message | string | 发送结果描述：全部成功为空字符串，存在失败时为失败概述（如 `Failed to send to some or all receivers`） |
| failed  | list   | 发送失败的接收人，全部成功时为 `[]` |
| details | list   | 各适配器的失败明细列表（每项含 `adapter_id`、`code`、`message`、`failed`），全部成功时为 `[]` |

summary

| 字段        | 类型  | 描述       |
|-----------|-----|----------|
| total     | int | 邮件总数     |
| succeeded | int | 成功发送邮件数量 |
| failed    | int | 失败发送邮件数量 |

#### 错误响应

| 字段            | 类型     | 描述 |
|---------------|--------|----|
| error.code    | string | 蓝鲸统一错误大类，调用方据此判断错误类型 |
| error.message | string | 错误说明 |
| error.system  | string | 固定为 `bk-cmsi` |
| error.details | list   | 错误明细；第一项的 `code` 为 bk-cmsi 业务码，其后为各适配器的失败明细 |
| error.data    | dict   | 附加数据：发送失败时为失败的接收人 `failed` |

| status | error.code          | error.details[0].code      | 说明 |
|--------|---------------------|----------------------------|----|
| 400    | INVALID_ARGUMENT    | INVALID_ARGUMENT           | 参数不符合格式 |
| 400    | INVALID_REQUEST     | INVALID_RECEIVER           | 全部接收人无效 |
| 400    | INVALID_REQUEST     | ALL_RECEIVERS_FILTERED     | 全部接收人均为受保护用户，当前应用无权发送 |
| 400    | FAILED_PRECONDITION | CHANNEL_NOT_CONFIGURED     | 渠道未配置 |
| 400    | FAILED_PRECONDITION | CHANNEL_DISABLED           | 渠道已禁用 |
| 429    | RESOURCE_EXHAUSTED  | QUOTA_EXCEEDED             | 超过发送配额 |
| 500    | INTERNAL            | SEND_FAILED                | 发送失败，适配器的具体错误见 `error.details` 后续项 |
| 500    | INTERNAL            | CALL_CUSTOM_CHANNEL_FAILED | 调用自定义渠道失败 |

#### 示例

status == 200（全部成功）

```json
{
  "data": {
    "summary": {
      "total": 2,
      "succeeded": 2,
      "failed": 0
    },
    "message": "",
    "failed": [],
    "details": []
  }
}
```

status == 200（部分成功）

```json
{
  "data": {
    "summary": {
      "total": 2,
      "succeeded": 1,
      "failed": 1
    },
    "message": "Failed to send to some or all receivers",
    "failed": [
      "user_without_email"
    ],
    "details": [
      {
        "adapter_id": "builtin",
        "code": "INVALID_RECEIVER",
        "message": "Some users are missing email",
        "failed": [
          "user_without_email"
        ]
      }
    ]
  }
}
```

status == 500（发送失败）

```json
{
  "error": {
    "code": "INTERNAL",
    "message": "Failed to send to some or all receivers",
    "system": "bk-cmsi",
    "details": [
      {
        "code": "SEND_FAILED",
        "message": ""
      },
      {
        "adapter_id": "builtin",
        "code": "REQUEST_ERROR",
        "message": "send mail fail",
        "failed": [
          "user_a"
        ]
      }
    ],
    "data": {
      "failed": [
        "user_a"
      ]
    }
  }
}
```

status == 400（渠道未配置）

```json
{
  "error": {
    "code": "FAILED_PRECONDITION",
    "message": "Notification channel not configured: please contact the administrator to configure and try again.",
    "system": "bk-cmsi",
    "details": [
      {
        "code": "CHANNEL_NOT_CONFIGURED",
        "message": ""
      }
    ],
    "data": {}
  }
}
```
