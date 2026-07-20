# Personal Intelligence Radar

中文名：个人全网情报与灵感雷达

Personal Intelligence Radar 是一个本地优先、来源可追溯、成本可控制的全网情报发现系统。它把人工配置、只读个人知识库、实时热点、内容平台数据和历史反馈组合成多个独立 Workspace 的长期情报工作台。

## 当前阶段

项目处于 `Phase 0: 开源发布准备`。工作流 `01` 至 `08` 的工程基线已经合并：
包括知识库、公共趋势、受控内容平台、Provider 治理、持久任务、情报归一化与评分，
以及生成 OpenAPI 客户端的本地 Web 工作台。无付费调用的本地 SQLite/Web 闭环已经
验收；当前仍不宣称真实 Provider 已验收。下一步是公开仓库准备和显式 Provider 实机
验证。

详见：

- [CURRENT_STATE.md](CURRENT_STATE.md)
- [NEXT_STEPS.md](NEXT_STEPS.md)
- [产品章程](docs/product-charter.md)
- [系统架构](docs/architecture.md)
- [能力矩阵](docs/capability-matrix.md)
- [Phase 0 验证计划](docs/phase-0-validation-plan.md)
- [许可证与外部服务](docs/licenses-and-services.md)
- [路线图](docs/roadmap.md)
- [工作流与窗口分工](docs/workstreams.md)

## 核心原则

- 能力并集、结果去重、来源可追溯。
- 知识库默认只读，不自动修改原始 Markdown。
- Provider 私有字段不进入核心业务合同。
- 外部调用先估价、再执行、后对账。
- 每个阶段保持可运行、可恢复、可回滚。
- 不伪造成功数据，不隐藏部分失败。

## 目标技术栈

- Frontend: React + TypeScript
- Backend: Python 3.12 + FastAPI
- Database: SQLite + WAL + Alembic
- Search: SQLite FTS5
- Packaging: Docker Compose 和 Windows 本地启动脚本
- Future option: Tauri desktop shell

## Backend 开发

准备 Python、依赖和本地环境配置：

```bash
uv python install 3.12
uv sync --all-groups
cp .env.example .env
uv run alembic upgrade head
```

启动本地 API：

```bash
uv run uvicorn pir.main:app --app-dir backend/src --host 127.0.0.1 --port 8765
```

健康检查：

```bash
curl --fail http://127.0.0.1:8765/api/v1/health
```

运行测试：

```bash
uv run pytest backend/tests -q
```

## 开源与许可证

核心仓库采用 Apache License 2.0。TrendRadar 以 GPL-3.0 独立 Sidecar 方式运行，不复制进核心源码。所有第三方组件和外部服务边界记录在 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。

## 安全边界

- 默认只监听 `127.0.0.1`。
- API Key 只保存在本地环境变量或密钥存储中。
- `.env`、真实知识库内容、真实 RawPayload 和本机私有路径不得提交到公开仓库。
- 云端 AI 默认可关闭，发送内容必须最小化。
