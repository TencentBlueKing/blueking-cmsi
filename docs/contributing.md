# 贡献指南（Contributing to blueking-cmsi）

蓝鲸团队秉持开放的态度，欢迎开发者通过 Issue 或 Pull Request 一起完善 `blueking-cmsi`。在开始之前，请阅读以下指引。

## 开源协议

本项目基于 [MIT LICENSE](../LICENSE.txt) 开源，提交的任何代码与文档贡献均受该协议约束。

## 开发环境与规范

1. 请参照 [本地开发指引](develop_guide.md) 使用 `uv` 初始化 Python 3.14 环境并启用 `pre-commit`。
2. 代码分层约束遵循 `(api | home) → biz → plugins → (components | apps | monitoring) → common → utils` 单向依赖原则（具体边界与例外以 `src/bk-cmsi/pyproject.toml` 中的 `import-linter` 契约为准）。
3. 提交前请确保所有检查与测试通过（在 `src/bk-cmsi/` 目录下执行）：

```bash
cd src/bk-cmsi
uv run ruff check bkcmsi tests
uv run ruff format --check bkcmsi tests
uv run lint-imports
uv run pytest
```

## Git 提交规范

提交信息遵循 Conventional Commits 规范：

```text
<type>(<scope>): <subject>
```

常用 `type`：

| 类型 | 说明 |
|---|---|
| `feat` | 新增功能 |
| `fix` | 修复缺陷 |
| `refactor` | 重构代码（不改变外部语义或清理结构） |
| `perf` | 性能优化 |
| `test` | 新增或修改测试用例 |
| `docs` | 文档变更 |
| `chore` | 构建配置、依赖或辅助工具变更 |

## 提交 Pull Request

1. Fork 本仓库并从最新主干分支创建特性/修复分支（如 `feat/xxx` 或 `fix/xxx`）。
2. 编写清晰、简洁的代码，并为新增功能或缺陷修复补充对应的 `pytest` 单元测试。
3. 如涉及对外接口、配置项或插件协议变更，请同步更新 `docs/`、`src/bk-cmsi/bkcmsi/plugins/README.md` 或 `src/bk-cmsi/support-files/bk-cmsi-apigateway/apidocs/`。
4. 发起 Pull Request，简要说明背景、改动点与验证结果，等待审查合并。
