### Functional description

Send WeChat message, with WeChat official account message and WeChat corporation message available

### Request Parameters

#### Description

| Field              | Type   | Required | Description                                                                                                                                                                                                                                                                                           |
|--------------------|--------|----------|-------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| receiver           | list   | No       | WeChat message receiver, including openid of WeChat user bound on the specified official account or user ID on the corporation. When using this field, the message is sent directly via the default adapter (builtin). If both receiver and receiver__username are present, receiver takes precedence |
| receiver__username | list   | No       | WeChat message receiver, including bk_username. Users must be registered on the BlueKing platform. When using this field, the system automatically queries user information and sends messages, max 100 users per request                                                                             |
| message_data       | dict   | Yes      | Message content                                                                                                                                                                                                                                                                                       |
| wx_qy_agentid      | string | No       | agentid of WeChat app, only for WeChat Work; defaults to the agent_id in channel settings                                                                                                                                                                                                             |
| wx_qy_corpsecret   | string | No       | secret of WeChat app, only for WeChat Work; defaults to the corp_secret in channel settings                                                                                                                                                                                                           |
| url                | string | No       | Jump URL of the template message, only for WeChat official account                                                                                                                                                                                                                                    |

message_data

| Field             | Type   | Required | Description                                                                            |
|-------------------|--------|----------|----------------------------------------------------------------------------------------|
| heading           | string | Yes      | Notification header text                                                               |
| message           | string | Yes      | Notification text                                                                      |
| date              | string | No       | Notification sending time, the default is current time with format "YYYY-mm-dd HH:MM"  |
| remark            | string | No       | Notification tail text                                                                 |
| is_message_base64 | bool   | No       | Has the notification text been encoded by base64 or not                                |

#### About receiver vs receiver__username

- **receiver**: Pass WeChat user identifiers (openid or corp user ID) directly. Messages are sent via the default adapter (builtin WeChat) without user routing
- **receiver__username**: Pass BlueKing usernames (bk_username). The system queries BlueKing User Management for user information and sends messages automatically
- If both receiver and receiver__username are present, receiver takes precedence

#### Example

Send directly via WeChat user identifier:

```json
{
    "receiver": ["xxx"],
    "message_data": {
        "heading": "blueking alarm",
        "message": "This is a test.",
        "date": "2017-02-22 15:36",
        "remark": "This is a test!"
    }
}
```

Send via username routing:

```json
{
    "receiver__username": ["zhangsan", "lisi"],
    "message_data": {
        "heading": "blueking alarm",
        "message": "This is a test.",
        "date": "2017-02-22 15:36",
        "remark": "This is a test!"
    }
}
```

### Response Result

#### Description

- status 200: at least one receiver succeeded. `summary.failed` is 0 when all succeeded; when partially succeeded, `summary.failed` is greater than 0, failed receivers are listed in `failed` and reasons in `details`
- Other status codes: no receiver succeeded, or the request failed validation; the body uses the `error` structure described in "Error Response"

| Field | Type | Description                                                                 |
|-------|------|-----------------------------------------------------------------------------|
| data  | dict | Result data, detailed information please refer to the following description |

data

| Field   | Type   | Description |
|---------|--------|-------------|
| summary | dict   | Summary information |
| message | string | Result description: empty when all succeeded, a failure summary when any failed (e.g. `Failed to send to some or all receivers`) |
| failed  | list   | Receivers that failed, `[]` when all succeeded |
| details | list   | Per-adapter failures (each with `adapter_id`, `code`, `message`, `failed`), `[]` when all succeeded |

summary

| Field     | Type | Description                            |
|-----------|------|----------------------------------------|
| total     | int  | Total number of weixin message         |
| succeeded | int  | Successfully sent weixin message count |
| failed    | int  | Failed to send weixin message count    |

#### Error Response

| Field         | Type   | Description |
|---------------|--------|-------------|
| error.code    | string | BlueKing unified error category, used by callers to decide how to handle the error |
| error.message | string | Error message |
| error.system  | string | Always `bk-cmsi` |
| error.details | list   | Error details; the first item's `code` is the bk-cmsi business code, followed by per-adapter failures |
| error.data    | dict   | Extra data: the failed receivers `failed` when sending failed |

| status | error.code          | error.details[0].code      | Description |
|--------|---------------------|----------------------------|-------------|
| 400    | INVALID_ARGUMENT    | INVALID_ARGUMENT           | Invalid parameter format |
| 400    | INVALID_REQUEST     | INVALID_RECEIVER           | All receivers are invalid |
| 400    | INVALID_REQUEST     | ALL_RECEIVERS_FILTERED     | All receivers are protected users the app is not allowed to send to |
| 400    | FAILED_PRECONDITION | CHANNEL_NOT_CONFIGURED     | Channel not configured |
| 400    | FAILED_PRECONDITION | CHANNEL_DISABLED           | Channel disabled |
| 429    | RESOURCE_EXHAUSTED  | QUOTA_EXCEEDED             | Sending quota exceeded |
| 500    | INTERNAL            | SEND_FAILED                | Sending failed; adapter errors follow in `error.details` |
| 500    | INTERNAL            | CALL_CUSTOM_CHANNEL_FAILED | Calling the custom channel failed |

#### Example

status == 200 (all succeeded)

```json
{
  "data": {
    "summary": {
      "total": 1,
      "succeeded": 1,
      "failed": 0
    },
    "message": "",
    "failed": [],
    "details": []
  }
}
```

status == 200 (partially succeeded)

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
      "user_b"
    ],
    "details": [
      {
        "adapter_id": "tof",
        "code": "SEND_FAILED",
        "message": "[tof] could not resolve receivers for: ['user_b']",
        "failed": [
          "user_b"
        ]
      }
    ]
  }
}
```

status == 500 (sending failed)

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
        "adapter_id": "tof",
        "code": "REQUEST_ERROR",
        "message": "send weixin fail",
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

status == 400 (channel not configured)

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
