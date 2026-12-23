### Functional description

Send email

### Request Parameters

#### Description

| Field              | Type   | Required | Description                                                                                                                                                                                                               |
|--------------------|--------|----------|---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| receiver           | list   | No       | Email recipients, including complete email address. When using this field, the message is sent directly via the default adapter (builtin). If both receiver and receiver__username are present, receiver takes precedence |
| receiver__username | list   | No       | Email recipients, including bk_username. Users must be registered on the BlueKing platform. When using this field, the system automatically queries user information and sends messages, max 100 users per request        |
| sender             | string | No       | Sender                                                                                                                                                                                                                    |
| title              | string | Yes      | Email subject                                                                                                                                                                                                             |
| content            | string | Yes      | Email content                                                                                                                                                                                                             |
| cc                 | list   | No       | CC, including complete address of the email                                                                                                                                                                               |
| cc__username       | list   | No       | CC, including bk_username, user shall register on the BlueKing platform; if cc and cc__username exist at the same time, cc takes precedence                                                                               |
| body_format        | string | No       | Email format, including 'Html', 'Text', the default is 'Html'                                                                                                                                                             |
| is_content_base64  | bool   | No       | Whether the Email content is encoded by base64, the default is False; please encode by the base64.b64encode method                                                                                                        |
| attachments        | list   | No       | Mail attachment                                                                                                                                                                                                           |

attachments

| Field       | Type   | Required | Description                                                                                                                 |
|-------------|--------|----------|-----------------------------------------------------------------------------------------------------------------------------|
| filename    | string | Yes      | File name                                                                                                                   |
| content     | string | Yes      | File content, the content of the file is the base64 encoded string of the original file content                             |
| type        | string | No       | File type, default is the file name suffix, such as a.png file type is 'png'                                                |
| disposition | string | No       | File Content-Disposition, image file (type=image, jpg, png, jpeg) defaults to 'inline', other files default to 'attachment' |
| content_id  | string | No       | File Content-ID, effective when the file is an image file; default is '<filename>'                                          |

#### About receiver vs receiver__username

- **receiver**: Pass email addresses directly. Messages are sent via the default adapter (builtin SMTP) without user routing
- **receiver__username**: Pass BlueKing usernames (bk_username). The system queries BlueKing User Management for user information and sends messages automatically
- If both receiver and receiver__username are present, receiver takes precedence

#### Example

Send directly via email address:

```json
{
    "receiver": ["admin@bking.com"],
    "sender": "admin@bking.com",
    "title": "This is a Test",
    "content": "<html>Welcome to Blueking</html>"
}
```

Send via username routing:

```json
{
    "receiver__username": ["zhangsan", "lisi"],
    "title": "This is a Test",
    "content": "<html>Welcome to Blueking</html>"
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

| Field     | Type | Description                  |
|-----------|------|------------------------------|
| total     | int  | Total number of mail         |
| succeeded | int  | Successfully sent mail count |
| failed    | int  | Failed to send mail count    |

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
