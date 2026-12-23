# 蓝鲸消息管理（Backend）

本目录为蓝鲸消息管理（`bk-cmsi`）的后端服务子工程，基于 Django 5.2 + Django REST Framework 构建，使用 `uv` 管理 Python 3.14 环境与依赖。

## 目录结构

```text
src/bk-cmsi/
├── bin/                # 容器启动与数据库迁移后置脚本
├── bkcmsi/             # Python 顶层包（api / apps / biz / common / components / config / home / monitoring / plugins / utils）
├── data/               # 渠道图标等静态资源
├── support-files/      # 蓝鲸 API 网关资源定义与接口文档
├── tests/              # 单元测试
├── Dockerfile          # 后端容器镜像构建文件（构建上下文为 src/bk-cmsi/）
├── Makefile            # test / image / package-plugin
├── manage.py
├── pyproject.toml
└── uv.lock
```

## 常用命令

请在 `src/bk-cmsi/` 目录下执行：

```bash
# 安装依赖
uv sync

# 数据库迁移与本地启动
uv run python manage.py migrate
uv run python manage.py runserver 0.0.0.0:8000

# 代码检查与单元测试
uv run ruff check --force-exclude bkcmsi tests
uv run ruff format --check --force-exclude bkcmsi tests
uv run lint-imports
uv run pytest

# 构建容器镜像
make image
```

更多说明请查阅仓库文档：
- [本地开发指引](../../docs/develop_guide.md)
- [渠道、路由与运维配置指南](../../docs/usage.md)
- [适配器插件开发指南](bkcmsi/plugins/README.md)
