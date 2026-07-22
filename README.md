# Personal Intelligence Radar

中文名：个人全网情报与灵感雷达

Personal Intelligence Radar 是一个本地优先、来源可追溯、成本可控制的全网情报发现系统。它把人工配置、只读个人知识库、实时热点、内容平台数据和历史反馈组合成多个独立 Workspace 的长期情报工作台。

## 当前阶段

项目处于 `Phase 0: 开源发布准备`。工作流 `01` 至 `10` 已合并；工作流 `09` 已完成
首次启动验收，工作流 `10` 已完成真实免费 RSS/Atom 闭环验收：
包括知识库、公共趋势、受控内容平台、Provider 治理、持久任务、情报归一化与评分，
以及生成 OpenAPI 客户端的本地 Web 工作台。无付费调用的本地 SQLite/Web 闭环和一次
公开 HTTPS RSS 实机抓取已经验收；TikHub、QVeris 与 TrendRadar Sidecar 仍未进行真实
调用。下一步是公开仓库准备和受审批 Provider 实机验证。新用户现在可以通过四步向导
自动创建或发现 Workspace、只读知识源、confirmed
Profile 与免费 RSS 配置，不再需要手填 UUID。

本地工作台的首页提供卡片式的“今日情报” command center、最近八条实时脉冲和按用途
筛选；完整时间线仅呈现当前 Radar API 返回范围。详情抽屉与完整分析页会在可验证的
`http`/`https` canonical source 存在时展示来源链接，否则显示本地回退状态。外观主题和
雷达密度保存在浏览器本地设置中。上述界面行为由 loopback API fixture 的浏览器测试
覆盖，不代表实时外部采集、Provider 媒体或已部署服务。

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

## 快速开始

需要 Python 3.12、`uv`、Node.js 与 `pnpm 11.9.0`。在项目根目录运行：

```bash
python3 scripts/pir.py setup
python3 scripts/pir.py dev
```

浏览器访问：

- 工作台：`http://127.0.0.1:5173`
- API 文档：`http://127.0.0.1:8765/docs`

首次打开会进入本地四步向导。Bootstrap 只创建本地数据与来源配置，不抓取 RSS，
不请求 TikHub/QVeris，也不会产生外部费用。已有 Markdown 文件或目录始终只读。
进入“今日情报”后，点击“抓取免费来源”才会访问当前 Workspace 已启用的 HTTPS
RSS/Atom；请求受 DNS/IP 绑定、重定向重验、10 秒总时限、2 MB 响应上限和每源
50 条限制保护。完成后页面显示来源级结果并刷新情报卡片。

运行核心验证：

```bash
python3 scripts/pir.py verify
```

按 `Ctrl+C` 同时停止 API 与前端。高级后端开发仍可单独运行：

```bash
uv run uvicorn pir.main:app --app-dir backend/src --host 127.0.0.1 --port 8765
```

## Frontend 开发与验证

本地工作台也可在 `frontend/` 目录中单独验证：

```bash
pnpm --dir frontend test -- --run
pnpm --dir frontend lint
pnpm --dir frontend typecheck
pnpm --dir frontend build
pnpm --dir frontend playwright test
```

浏览器测试的 API 流量固定由 `127.0.0.1` loopback fixture 响应，未配置任何真实凭据或
付费 Provider 调用。

## 开源与许可证

核心仓库采用 Apache License 2.0。TrendRadar 以 GPL-3.0 独立 Sidecar 方式运行，不复制进核心源码。所有第三方组件和外部服务边界记录在 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。

## 安装与发行验证

发行 wheel 可在干净的 Python 3.12 环境中安装：

```bash
python -m pip install personal_intelligence_radar-*.whl
pir migrate --database-url sqlite:///./data/pir.db
pir serve --host 127.0.0.1 --port 8765 --database-url sqlite:///./data/pir.db
```

`pir serve` 默认只监听 loopback。源码开发继续使用 `uv sync --all-groups`、前端
`pnpm --dir frontend install --frozen-lockfile` 和本地验证命令。发行候选可用：

```bash
uv build
uv run python scripts/audit_release_artifacts.py --dist-dir dist
uv run python scripts/verify_clean_install.py --wheel dist/*.whl
```

这些命令只构建和验证本地产物，不创建 remote、不 push、不打 tag，也不上传 PyPI。
任何公开操作都需要维护者另行确认正式 Git author identity 与 GitHub owner/repository。

## 安全边界

- 默认只监听 `127.0.0.1`。
- API Key 只保存在本地环境变量或密钥存储中。
- `.env`、真实知识库内容、真实 RawPayload 和本机私有路径不得提交到公开仓库。
- 云端 AI 默认可关闭，发送内容必须最小化。
