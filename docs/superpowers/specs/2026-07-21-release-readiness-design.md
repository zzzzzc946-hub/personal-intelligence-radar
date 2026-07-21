# Workstream 11: 开源发行准备设计规格

日期：2026-07-21  
状态：已批准设计的书面化版本  
所属工作流：`11 Release Readiness`

## 1. 目标

将已通过本地源码验收的 Personal Intelligence Radar 整理为可审计的开源发行候选：
从干净 checkout 生成 sdist 与 wheel，wheel 独立包含 PIR 后端、Alembic migration 和已构建的
前端静态资源；在没有源码目录的干净 Python 环境中完成安装、迁移、loopback health 与静态
workbench 验收。GitHub remote、公开 push 和正式发布不属于本工作流。

## 2. 范围与约束

- Python 发行继续使用 `pyproject.toml` 中的 Hatchling；不引入第二套构建系统。
- wheel 必须安装 `pir` Python package、`pir.migrations` 及 `pir.web` 静态资源。运行时不得依赖
  checkout 的 `backend/`、`frontend/`、根目录 `alembic.ini` 或相对工作目录。
- sdist 必须保留构建所需的 Python 源码、迁移、`frontend/` 源码、锁文件、许可证和文档；不包含
  已生成的 build、test 或本机状态。
- 前端编译产物在构建过程中生成并注入 wheel；`frontend/dist`、Playwright report、screenshots、
  SQLite 数据库和本地 data 不得进入 Git 或 sdist。
- 迁移 revision、顺序和唯一 head `0007_intelligence_resolution` 保持不变；只允许迁移文件位置和
  资源发现机制变化，不创建 schema migration。
- 默认只监听 `127.0.0.1`。发布验证不得请求 RSS/Atom、TikHub、QVeris、TrendRadar 或其他
  外部 Provider；不得读取、打印或生成 credentials。
- 不创建 GitHub remote、不 push、不发 tag、不上传 PyPI。公开操作须另行获得正式 Git author
  name/email 与 GitHub owner/repository。

## 3. 发行结构

### 3.1 Python 与迁移

将当前 `backend/migrations/` 作为 Python package data 随 `pir` 分发，并提供安装后可定位的
Alembic 配置/入口。安装后执行迁移时，`script_location` 从包资源解析，不依赖源码树。
`alembic upgrade head` 保持支持；同时提供面向安装用户的 PIR 命令入口，将数据库 URL 和
loopback server 启动统一到已安装的资源布局。

### 3.2 前端

构建 hook 使用锁定的前端依赖生成 Vite 静态产物，并将该产物写入 wheel 的 `pir.web` package
data。FastAPI 在 loopback 路径提供该工作台，同时 API 仍保留 `/api/v1` 前缀。开发模式继续
允许 Vite 独立运行；发行运行不要求用户在安装后安装 Node、pnpm 或 checkout 前端源码。

### 3.3 清单与忽略规则

Hatch build include/exclude 采用明确白名单而非依赖 VCS 默认推断。发行审计必须证明：

- sdist 有 `pyproject.toml`、`README.md`、`LICENSE`、`THIRD_PARTY_NOTICES.md`、PIR 源码、
  迁移、前端源码和 `frontend/pnpm-lock.yaml`；
- wheel 有 Python 模块、迁移版本文件、Alembic 资源和前端静态入口；
- 两种产物均没有 `.codex/`、`.worktrees/`、`graphify-out/`、`.pnpm-store/`、数据库、`.env`、
  screenshots、Playwright report、`node_modules/`、覆盖率或本机绝对路径。

## 4. 自动化与验收

新增 GitHub Actions workflow，在 Python 3.12 与锁定 Node/pnpm 环境运行以下分层门禁：

1. 后端格式、类型、针对性迁移测试和完整后端测试；前端 API generation drift、Vitest、lint、
   typecheck、build。
2. 通过 `uv build` 生成发行产物，程序化检查 sdist/wheel 成员清单与禁止项。
3. 创建无源码目录的临时 venv，只从 wheel 安装，运行安装后的 migration、启动 loopback app，
   验证 `/api/v1/health` 与 `/` 返回静态应用；测试数据库位于临时目录。
4. 检查 `git diff --exit-code`，确保 OpenAPI/前端生成物与 build 不产生未跟踪或未提交的发行文件。

CI 不执行真实 RSS、Sidecar、TikHub 或 QVeris 调用。Playwright 全视口回归保留为 release
candidate 的明确高成本门禁，在 Workstream 11 主实现验证中按已有 fixture 运行一次，而不是在
每个普通 CI push 上重复。

## 5. 开源卫生与文档

README 增加 install/run、源码开发与发行验证的分离说明；发布前提明确列出 Git author 和 GitHub
remote 的用户输入。补充贡献、security reporting、issue/PR 模板和 release checklist，且不包含
维护者私人邮箱、私有路径或任何 secret。第三方 notices 与 Apache-2.0 许可证保持为发行必需文件。

`CURRENT_STATE.md` 与 `NEXT_STEPS.md` 仅在 Workstream 11 合并且验收证据完整后由总控更新；
feature branch 不修改它们。

## 6. 测试策略

- 先写失败的 packaging tests：wheel 资源、sdist/wheel 禁止项、安装后 migration 和静态页面。
- 再以最小 build hook、资源定位和 app static mount 使测试转绿。
- migration 测试固定升级到 `0007_intelligence_resolution`，并用新 Session/临时 SQLite 文件验证，
  不依赖 global head 假设。
- CI workflow 用本地可重放的脚本封装；shell 测试不读取用户环境中的 credentials。
- 实现完成后独立 review 发行清单、源码泄漏风险和 clean-install 流程，再运行工作流级门禁。

## 7. 明确不做

- Tauri、macOS/Windows 原生安装器、Docker image、容器 Sidecar 或云部署。
- 版本发布、PyPI upload、GitHub remote、tag、push 或 PR 创建。
- 任何新 Provider、真实网络采集、凭证读取、消费额度或付费资源。
- 修改业务 schema、canonical intelligence、评分、任务执行、用户 Markdown 处理或 Provider
  governance 合同。

## 8. 完成定义

Workstream 11 仅在以下全部满足后完成：

1. clean checkout 能构建检查过内容的 sdist 和 wheel。
2. wheel 在无源码临时环境中安装后，migration、health API 和前端页面可运行。
3. 产物清单证明迁移与运行资产完整，且所有禁止的本机/构建文件均被排除。
4. 后端、前端、OpenAPI、迁移、CI 定义与一次 fixture-only 浏览器验收有可复现证据。
5. Git tree 没有发行生成物；GitHub 发布所需的正式身份与 remote 仍被明确保留为后续用户门禁。
