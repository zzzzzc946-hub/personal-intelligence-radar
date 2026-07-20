# 本地 Web 工作台实施计划

> **执行要求：** 工作流 `08` 使用 `subagent-driven-development` 或
> `executing-plans`，逐 Task TDD、独立审查、分段提交。功能分支不得修改
> `CURRENT_STATE.md`、`NEXT_STEPS.md`，不得自行 merge 或 push。

**目标：** 基于已合并的 FastAPI OpenAPI，交付可实际操作的本地 React
工作台，覆盖 Today Radar、素材池、知识状态、任务运行、Provider 健康、费用
与反馈闭环。

**架构：** `frontend/` 为 Vite + React + TypeScript 单页应用。TypeScript
schema 必须由 FastAPI OpenAPI 生成，API 调用使用生成 schema 驱动的 typed
client。开发与本地验收通过 Vite `/api` proxy 访问 FastAPI，避免新增 CORS
或后端业务逻辑。工作台设置仅保存在浏览器本地，不写入仓库或后端。

**技术栈：** React 19、TypeScript、Vite、TanStack Query、React Router、
openapi-typescript、openapi-fetch、Lucide React、Vitest、Testing Library、
Playwright、pnpm。

## 全局约束

- 后端最低基线：`e491231`，其中 backend merge 为 `0f645d7`；实际启动
  基线由 `00` 下发，且必须包含本计划提交。
- 只拥有 `frontend/`、OpenAPI 导出脚本、前端说明与前端测试文件。
- 不修改 backend 业务规则、数据库模型、迁移、Provider adapter 或共享 DTO。
- 禁止手写与 OpenAPI 重复的 request/response interface；业务展示模型只能由
  generated schema 派生。
- API base path 固定为相对路径 `/api/v1`；Vite dev/preview proxy 指向
  `http://127.0.0.1:8765`。
- `workspace_id`、`profile_draft_id`、可选 knowledge/trend source IDs 由本地
  Settings 设置并存入 `localStorage`；不得提交真实 ID、凭证或 secrets。
- 默认只读。Provider live fetch、购点、付费调用、凭证录入均不进入本计划。
- 允许的写操作仅限现有 loopback API：intelligence feedback、knowledge sync/
  profile confirm、mock/dry-run fetch、operations backup；所有操作必须显示
  pending/running/partial/success/failure 与 output location。
- UI 是安静、密集、可扫描的本地操作台；不做 landing page、hero、装饰性
  卡片堆叠、渐变球或营销文案。
- 桌面与移动视口均不得出现文字溢出、控件重叠或横向页面滚动。
- 不进行任何真实外部 HTTP Provider 调用；测试只访问本地 mock/stub API。

---

### Task 1：前端基线与 OpenAPI 生成链

**文件：**

- Create: `frontend/package.json`
- Create: `frontend/pnpm-lock.yaml`
- Create: `frontend/tsconfig*.json`
- Create: `frontend/vite.config.ts`
- Create: `frontend/index.html`
- Create: `frontend/src/main.tsx`
- Create: `frontend/src/app/App.tsx`
- Create: `frontend/src/styles.css`
- Create: `frontend/src/api/client.ts`
- Generate: `frontend/src/api/schema.d.ts`
- Create: `frontend/scripts/export-openapi.py`
- Create: `frontend/src/api/client.test.ts`

**接口：**

- Consumes: `create_app(...).openapi()` from backend HEAD
- Produces: reproducible OpenAPI JSON and generated TypeScript schema

- [ ] **Step 1：RED，锁定生成合同**

测试必须证明：

```text
generated schema contains all 24 merged API paths
five intelligence operationIds remain stable
client uses /api/v1 relative paths
no manually declared backend response interfaces exist under frontend/src
```

- [ ] **Step 2：实现可重复生成命令**

`pnpm api:generate` 必须：

```text
uv run python frontend/scripts/export-openapi.py
openapi-typescript frontend/openapi.json -o frontend/src/api/schema.d.ts
```

导出使用结构化 JSON 序列化；生成后 `git diff --exit-code` 可用于 drift gate。

- [ ] **Step 3：建立 React/Vite 基线**

配置：

```text
dev server: 127.0.0.1:5173
preview server: 127.0.0.1:4173
/api proxy: http://127.0.0.1:8765
strict TypeScript
Vitest jsdom
```

首屏直接进入工作台 shell，不创建欢迎页或产品宣传页。

- [ ] **Step 4：验证并提交**

```bash
pnpm api:generate
pnpm typecheck
pnpm test --run
pnpm build
git diff --check
git commit -m "feat: scaffold generated web workbench client"
```

---

### Task 2：工作台框架、设置与 Today Radar

**文件：**

- Create: `frontend/src/app/router.tsx`
- Create: `frontend/src/app/Shell.tsx`
- Create: `frontend/src/components/AppNav.tsx`
- Create: `frontend/src/components/StatusBadge.tsx`
- Create: `frontend/src/components/EmptyState.tsx`
- Create: `frontend/src/features/settings/*`
- Create: `frontend/src/features/radar/*`
- Create: `frontend/src/features/materials/*`
- Create: `frontend/src/test/*`

**接口：**

- Consumes: health, intelligence radar/detail/evidence/conflicts/feedback
- Produces: Today Radar and material pool workflows

- [ ] **Step 1：RED，定义主工作流行为**

覆盖：未配置、loading、empty、partial data、API error、success、feedback replay。
验证 workspace/profile 参数始终进入请求，cross-workspace 数据不进入 UI。

- [ ] **Step 2：实现稳定工作台 shell**

桌面使用紧凑侧栏，移动端使用底部导航或抽屉。导航包含：

```text
今日雷达
素材池
知识
运行
Provider 与费用
设置
```

所有 icon button 使用 Lucide 并带 accessible label/tooltip。Settings 提供 UUID
格式校验、保存、清除和连接测试，不展示或收集 API key。

- [ ] **Step 3：实现 Today Radar 与详情**

Radar 支持 entity kind、score、feedback state 的客户端筛选和稳定排序。详情采用
unframed split view/drawer，显示 score components、provenance、conflicts 与 evidence；
永不显示 raw payload body、payload hash 或 Provider-private fields。

- [ ] **Step 4：实现素材池**

素材池由 Radar 中 `content`/`account` 及 `saved`/`relevant` feedback 派生，不创建
第二份后端实体。反馈操作显示 pending/success/failure，重复 idempotency key 复用
同一 operation ID；失败不得乐观伪造成功。

- [ ] **Step 5：验证并提交**

```bash
pnpm test --run
pnpm typecheck
pnpm build
git commit -m "feat: add today radar and material workspace"
```

---

### Task 3：知识、运行、Provider 与费用可观测视图

**文件：**

- Create: `frontend/src/features/knowledge/*`
- Create: `frontend/src/features/operations/*`
- Create: `frontend/src/features/providers/*`
- Create: `frontend/src/features/costs/*`
- Create: `frontend/src/features/platforms/*`

**接口：**

- Consumes: knowledge status/sync/profile, operations jobs/health/backup,
  governance health/capabilities/tool-calls/budget, platform sources/observations
- Produces: observable local operating workflows

- [ ] **Step 1：RED，定义状态矩阵**

每个异步操作至少覆盖：

```text
pending
running
partial / partially_succeeded
success / succeeded
failure / failed / unavailable
output_location when present
```

- [ ] **Step 2：实现知识视图**

使用 Settings 中可选 `knowledge_source_id` 读取状态并触发 sync；profile 创建/确认
必须要求明确按钮操作。未配置 source ID 时显示结构化空状态，不猜测来源。

- [ ] **Step 3：实现运行视图**

展示 jobs 的状态、进度、重试原因、更新时间和 output location；显示 operations
health。Backup 使用明确 command button，返回 location/checksum/revision/counts，
不下载或暴露数据库文件内容。

- [ ] **Step 4：实现 Provider 与费用视图**

展示 Provider health、capabilities、workspace budget、ToolCall 状态与 Decimal cost。
金额按字符串/Decimal 展示，禁止 JavaScript float 重算账本。TikHub 页面只允许
dry-run/mock 操作；`live` mode 不提供 UI 控件。

- [ ] **Step 5：验证并提交**

```bash
pnpm test --run
pnpm typecheck
pnpm build
git commit -m "feat: add observable local operations views"
```

---

### Task 4：集成、可访问性与真实浏览器验收

**文件：**

- Create: `frontend/playwright.config.ts`
- Create: `frontend/e2e/workbench.spec.ts`
- Create: `frontend/e2e/fixtures/*`
- Create: `frontend/README.md`
- Modify: frontend components/styles only as required by verification

**接口：**

- Consumes: complete frontend and local stubbed API
- Produces: verified desktop/mobile Phase 0 workbench

- [ ] **Step 1：建立可控 E2E server**

Playwright 使用本地 fixture server 或 route interception，禁止真实 Provider 请求。
测试数据覆盖 radar、conflict、partial job、failed ToolCall、budget 和 empty state。

- [ ] **Step 2：主路径浏览器测试**

至少验证：

```text
save settings and reconnect
load Today Radar
open entity evidence/conflicts
submit feedback and observe operation result
inspect material pool
inspect knowledge and job state
inspect Provider health and costs
```

- [ ] **Step 3：视觉与可访问性验收**

使用 Playwright 截图并人工检查：

```text
desktop 1440x900
compact desktop 1024x768
mobile 390x844
```

检查无页面横向滚动、无文字/按钮重叠、focus 可见、键盘可操作、状态不只依赖颜色、
最长 operation/error 文本可换行。不得用 viewport width 缩放字体。

- [ ] **Step 4：全项目最终门禁**

```bash
pnpm api:generate
git diff --exit-code -- frontend/openapi.json frontend/src/api/schema.d.ts
pnpm lint
pnpm typecheck
pnpm test --run
pnpm build
pnpm playwright test
UV_CACHE_DIR=/tmp/pir-uv-cache uv run pytest backend/tests -q -W error
UV_CACHE_DIR=/tmp/pir-uv-cache uv run ruff check backend
UV_CACHE_DIR=/tmp/pir-uv-cache uv run mypy backend/src
uv lock --check
git diff --check
```

- [ ] **Step 5：提交与报告**

```bash
git commit -m "test: verify local web workbench workflows"
```

报告准确提交链、生成 schema drift 结果、unit/E2E/backend 门禁、三种 viewport
截图路径、真实 Provider request/credentials/cost 计数，以及仍缺少的 live validation。
不得 merge/push，不得修改项目状态文档。
