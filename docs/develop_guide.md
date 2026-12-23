# 本地开发指引

## 目录结构

```text
blueking-cmsi/
├── docs/                           # 项目文档
├── scripts/                        # 独立运维与辅助脚本
└── src/
    └── bk-cmsi/                    # 后端服务子工程
        ├── bin/                    # 容器启动与网关同步脚本
        ├── bkcmsi/
        │   ├── api/                # HTTP 接口层（DRF Views & Serializers）
        │   ├── apps/               # Django 应用与数据模型（channel / weixin）
        │   ├── biz/                # 核心业务逻辑层（sending / channel / quota）
        │   ├── common/             # 业务通用层（鉴权、错误码、中间件、标准渲染器）
        │   ├── components/         # 外部系统客户端（bk-user、HTTP Session）
        │   ├── config/             # Django 配置与路由入口
        │   ├── home/               # 服务首页
        │   ├── monitoring/         # Prometheus 指标、OpenTelemetry 与 Healthz 探针
        │   ├── plugins/            # 渠道适配器协议与内置实现（builtin）
        │   └── utils/              # 与业务无关的工具库
        ├── data/                   # 渠道图标等静态资源
        ├── support-files/          # 蓝鲸 API 网关资源定义与中英文接口文档
        └── tests/                  # 单元测试
```

## 前置准备

1. **Python 3.14 与 uv**（本项目使用 [uv](https://docs.astral.sh/uv/) 管理虚拟环境与依赖）：

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
cd src/bk-cmsi
uv sync
```

2. **pre-commit**（提交前自动执行 `ruff`、`lint-imports` 等代码规范检查）：

```bash
uv run pre-commit install
```

3. **Redis**（多维配额计数与企业微信 token 缓存使用，本地开发需准备可用的 Redis 实例；单元测试使用内置 `fakeredis`，无需外部 Redis）。

## 环境变量配置

在后端工程目录 `src/bk-cmsi/` 下创建 `.env` 文件。本地开发开启 `IS_LOCAL=true` 时默认使用该目录下的 SQLite（`src/bk-cmsi/db.sqlite3`），无需额外部署 MySQL：

```ini
DEBUG=true
IS_LOCAL=true

# 应用凭据
BK_APP_CODE=bk_cmsi
BK_APP_SECRET=local-dev-secret

# 数据库敏感配置加密密钥（使用 Fernet.generate_key() 生成）
# uv run python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
BKKRILL_ENCRYPT_SECRET_KEY=<your-fernet-key>

# 蓝鲸网关地址模板（用于拼装 bk-user 网关地址）
BK_API_URL_TMPL=http://bkapi.example.com/api/{api_name}/

# Redis 配置（非本地 SQLite 模式下还需配置 MYSQL_*，详见 src/bk-cmsi/bkcmsi/config/settings.py）
REDIS_HOST=127.0.0.1
REDIS_PORT=6379
```

如需连接本地 MySQL，将 `IS_LOCAL` 设为 `false` 并补充 `MYSQL_HOST`、`MYSQL_PORT`、`MYSQL_USER`、`MYSQL_PASSWORD`、`MYSQL_NAME`。更多配置项详见 `src/bk-cmsi/bkcmsi/config/settings.py`。

## 初始化与启动服务

在 `src/bk-cmsi/` 目录下执行：

```bash
# 执行数据库迁移
uv run python manage.py migrate

# 启动本地开发服务器
uv run python manage.py runserver 0.0.0.0:8000
```

如何初始化渠道配置、发送路由及发送配额，请参考 [渠道、路由与运维配置指南](usage.md)。

## 代码检查与测试

在 `src/bk-cmsi/` 目录下执行：

```bash
# 运行全部单元测试
uv run pytest

# 代码静态检查、格式校验与分层依赖检查
uv run ruff check bkcmsi tests
uv run ruff format --check bkcmsi tests
uv run lint-imports
```
