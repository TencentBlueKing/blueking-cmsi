# 渠道、路由与运维配置指南

## 1. 租户渠道解析机制

调用方通过蓝鲸 API 网关请求 `bk-cmsi` 时，请求头携带 `X-Bk-Tenant-Id` 标识目标租户（单租户模式下固定为 `default`）。发送消息时按以下优先级解析渠道配置：

```plaintext
send_<channel>
  ├── 当前租户已配置该渠道 → 使用当前租户渠道配置（若 enabled=false 则返回 CHANNEL_DISABLED）
  └── 当前租户未配置该渠道 → 回退查询 default 租户的同类型渠道配置
        ├── 已配置 → 使用 default 租户渠道配置
        └── 未配置 → 返回 CHANNEL_NOT_CONFIGURED (400)
```

---

## 2. 配置与查询通知渠道

推荐使用 Django Management Command 管理渠道配置（按 `(tenant_id, channel_type)` 存在即更新、不存在即创建，敏感凭据自动加密落库）。

### 2.1 配置渠道（`configure_channel`）

```bash
# 配置默认租户的邮件渠道（内置 SMTP）
uv run python manage.py configure_channel default --config '{
    "channel_type": "mail",
    "enabled": true,
    "settings": {
        "smtp_host": "smtp.example.com",
        "smtp_port": 465,
        "smtp_user": "noreply@example.com",
        "smtp_pwd": "<password>",
        "smtp_usessl": true,
        "smtp_usetls": false,
        "mail_sender": "noreply@example.com"
    }
}'

# 配置默认租户的短信渠道（内置腾讯云短信）
uv run python manage.py configure_channel default --config '{
    "channel_type": "sms",
    "enabled": true,
    "settings": {
        "qcloud_app_id": "<app_id>",
        "qcloud_app_key": "<app_key>",
        "qcloud_sms_sign": "【腾讯蓝鲸】"
    }
}'

# 配置默认租户的语音渠道（内置腾讯云语音）
uv run python manage.py configure_channel default --config '{
    "channel_type": "voice",
    "enabled": true,
    "settings": {
        "qcloud_app_id": "<app_id>",
        "qcloud_app_key": "<app_key>"
    }
}'

# 配置默认租户的微信渠道（wx_type 支持 "qy" 企业微信 或 "mp" 微信公众号）
uv run python manage.py configure_channel default --config '{
    "channel_type": "weixin",
    "enabled": true,
    "settings": {
        "wx_type": "qy",
        "corp_id": "<corp_id>",
        "corp_secret": "<corp_secret>",
        "agent_id": "<agent_id>"
    }
}'
```

如需将某渠道转发至自建服务，可在 JSON 中设置 `"custom_channel_url": "https://..."`，协议详见 [自定义消息渠道接口协议](custom_channel_protocol.md)。

### 2.2 查询渠道（`list_channels`）

```bash
uv run python manage.py list_channels --tenant default
uv run python manage.py list_channels --tenant default --channel_type mail
```

### 2.3 从 ESB 迁移渠道配置（`migrate_channels_from_esb`）

升级存量环境时，可只读拉取 `bk-apigateway` ESB 数据库（`esb_channel` 表）中的 `mail` / `sms` / `voice` / `weixin` 渠道配置，跳过空壳配置后写入 `bk-cmsi` 并自动加密敏感凭据：

```bash
# 1. 先 dry-run 预览（敏感字段自动脱敏，不写库；密码支持 --esb-db-password 或 ESB_DB_PASSWORD 环境变量）
ESB_DB_PASSWORD='<password>' uv run python manage.py migrate_channels_from_esb \
  --esb-db-host <host> --esb-db-port 3306 --esb-db-user <user> --esb-db-name bk_esb --tenant default --dry-run

# 2. 确认无误后正式写入
ESB_DB_PASSWORD='<password>' uv run python manage.py migrate_channels_from_esb \
  --esb-db-host <host> --esb-db-port 3306 --esb-db-user <user> --esb-db-name bk_esb --tenant default

# 若在容器内与 bk-cmsi 共用同一 MySQL 实例，可直接传入容器现有环境变量
ESB_DB_PASSWORD="$MYSQL_PASSWORD" python manage.py migrate_channels_from_esb \
  --esb-db-host "$MYSQL_HOST" --esb-db-port "$MYSQL_PORT" --esb-db-user "$MYSQL_USER" --esb-db-name bk_esb \
  --tenant default --dry-run
```

注意事项：
- 该命令对 ESB 数据库仅执行只读 `SELECT`，不会修改 ESB 原配置。
- `--tenant` 必填，需根据部署模式选择目标租户：未开启多租户时填 `default`；开启多租户时填具体租户 ID。注意开启多租户时若仍填 `default`，写入的是所有租户共用的兜底渠道配置（未单独配置该渠道的租户都会回退使用它）。
- 该命令只迁移 ESB 数据库（`esb_channel.config`）中的渠道配置。若存量环境是通过修改 ESB 代码中的 `components/generic/templates/cmsi/toolkit/configs.py` 文件配置渠道的，数据库中没有对应配置，命令会将其视为空配置跳过，请改用 `configure_channel` 手工配置。
- 若目标租户的待迁移渠道**已非默认配置**（包括曾被手工修改、仅修改了启用状态、仅配置了 bk-cmsi 独有字段，或已执行过一次迁移），命令默认直接报错并整批拒绝写入；确认需要覆盖时请显式添加 `--overwrite`（覆盖前建议同时备份 `channel_tenantchannel` 与 `channel_tenantchannelsensitiveinfo` 两张表）。因此**迁移成功后再次执行同一命令，也需要添加 `--overwrite`**。
- `--overwrite` 的语义：
  - **ESB 管理的字段以 ESB 为准，包括空值覆盖**：如 ESB 中 `wx_token` 为空，覆盖后 bk-cmsi 中原有的 `wx_token` 凭据会被清除；启用状态（`is_active`）与自定义渠道 URL（`dest_url`）同样以 ESB 为准。ESB 运行时对空值有默认回退的字段，按 ESB 实际生效值迁移：`smtp_port` 为空时迁移为 `25`，`wx_type` 为空时迁移为 `qy`；`mail_sender` 为空时原样迁移，发送时由 bk-cmsi 回退到默认发件人，与 ESB 行为一致。
  - **bk-cmsi 独有的字段保留原有配置**：如 `weixin` 渠道的 `default_sender` / `default_sender_type`。
- dry-run 会为每个渠道输出 `action`，正式执行前请逐项确认：

  | action | 含义 |
  |---|---|
  | `create` | 目标租户尚无该渠道，将新建 |
  | `update` | 目标渠道仍为默认配置，将直接写入 |
  | `conflict` | 目标渠道已非默认配置，未加 `--overwrite` 时正式执行会整批拒绝 |
  | `overwrite` | 目标渠道已非默认配置，已加 `--overwrite`，将按上述语义覆盖 |

- 若同一渠道在不同 `board` 下存在多条有效配置，可通过 `--board <board>` 过滤；若在同一个 `board` 下重复，命令会直接报错，请先在 ESB 中清理重复配置。
- 以下情况命令会报错并拒绝迁移，请先修正 ESB 配置：`config` 不是合法 JSON、`smtp_port` 非整数或不在 `1~65535` 范围内、敏感字段的值恰好等于掩码 `*******`。

---

## 3. 配置发送路由（`configure_route`）

发送路由决定某个租户的消息交给哪个适配器（`ChannelAdapter`）投递，按「**租户 × 渠道 × 收件人来源**」匹配：

- **收件人来源**（二选一）：
  - `--data-source-id`：匹配按 `receiver__username` 发送的蓝鲸用户（按用户在 `bk-user` 所属的数据源 ID）；
  - `--contact`：匹配按 `receiver` 直传的联系方式（邮箱、手机号等）。
- **渠道过滤**：`--channel-type` 指定仅对单个渠道生效；省略时对该租户下所有渠道生效（指定渠道的路由优先级高于通配渠道）。
- **默认回退**：未命中路由时，直传联系方式依次回退至 `default` 租户路由、`DEFAULT_ADAPTER_ID`（默认 `builtin`）；蓝鲸用户直接回退至 `DEFAULT_ADAPTER_ID`。

```bash
# 指定数据源的蓝鲸用户走自定义适配器 acme
uv run python manage.py configure_route my-tenant --data-source-id=1 --adapter-id=acme

# 外部数据源用户走内置适配器 builtin（使用 bk-user 登记的邮箱/手机号投递）
uv run python manage.py configure_route my-tenant --data-source-id=2 --adapter-id=builtin

# 仅对微信渠道覆盖路由
uv run python manage.py configure_route my-tenant --data-source-id=1 --channel-type=weixin --adapter-id=builtin

# 直传联系方式路由：default 租户直传邮件走指定适配器
uv run python manage.py configure_route default --contact --channel-type=mail --adapter-id=builtin
```

---

## 4. 调用方发送治理

### 4.1 发送方身份绑定（`configure_sender` / `list_senders`）

将特定调用方应用（网关认证的 `app_code`）在某租户、某渠道上绑定到指定发送方身份（由适配器解释 `sender` 与 `type` 的具体语义）：

```bash
# 创建或更新绑定
uv run python manage.py configure_sender \
  --tenant default \
  --app-code bk-monitor \
  --channel-type rtx \
  --type app \
  --sender bk-notice \
  --remark "监控告警通知"

# 查询绑定
uv run python manage.py list_senders --tenant default --channel-type rtx

# 停用或删除绑定
uv run python manage.py configure_sender --tenant default --app-code bk-monitor --channel-type rtx --disable
uv run python manage.py configure_sender --tenant default --app-code bk-monitor --channel-type rtx --delete
```

### 4.2 发送配额管理（`configure_quota` / `list_quotas`）

支持按「租户 × 应用（可选） × 渠道 × 自然日/自然月窗口」限制成功发送收件人数，租户级规则与应用级规则同时存在时按最严格上限生效：

```bash
# 限制租户 acme 每日短信发送上限 5000 人次
uv run python manage.py configure_quota --tenant acme --channel sms --window day --limit 5000

# 限制特定应用每月短信上限 10000 人次
uv run python manage.py configure_quota --tenant acme --app-code bk-monitor --channel sms --window month --limit 10000

# 查询配额规则
uv run python manage.py list_quotas --tenant acme
```

### 4.3 受保护用户过滤

通过环境变量配置禁止普通应用向特定高敏账号（如平台内置管理员）发送通知：

- `PROTECTED_USERS`：逗号分隔的 `<tenant_id>:<bk_username>` 列表（如 `default:admin,acme:boss`）
- `PROTECTED_USERS_ALLOWED_APP_CODES`：允许向受保护用户发送消息的应用白名单（逗号分隔 `app_code`）

---

## 5. 可观测性

- **Prometheus 指标（`/metrics`）**：
  - 生产环境使用多 Gunicorn worker 时，配置 `PROMETHEUS_MULTIPROC_DIR` 指向容器内共享目录，`bin/start.sh` 会在 master 启动前自动清理残留 `.db` 文件并聚合各 worker 指标。
  - 核心业务指标：`cmsi_send_requests_total`、`cmsi_send_recipients_total`、`cmsi_send_latency_seconds`、`cmsi_send_failures_total`。
- **OpenTelemetry 追踪**：
  - 设置 `ENABLE_OTEL_TRACE=true` 与 `OTEL_HTTP_URL`（完整 OTLP/HTTP endpoint，需包含路径，如 `http://<host>:4318/v1/traces`）后，每个 Gunicorn worker 在加载 WSGI 入口（`bkcmsi/wsgi.py`）时自动初始化 `TracerProvider` 与 Django / Requests / PyMySQL / Logging 埋点（`manage.py` 等 CLI 命令不触发）。
- **发送事件日志（`cmsi.send`）**：
  - 每次发送由 `bkcmsi.biz.sending.observability` 输出一条 INFO 级结构化 JSON 日志，包含租户、调用方应用、渠道、各适配器收件人成败统计与耗时；即使全局 `LOG_LEVEL=ERROR`，该 logger 仍保持 INFO 输出以便日志平台采集。
