# PIR 本地 Web 工作台

## 开发启动

- Node.js 与 `pnpm 11.9.0`
- 项目根目录可用的 `uv` Python 环境
- 开发联调时，本地 FastAPI 服务监听 `http://127.0.0.1:8765`

工作台不收集或保存 Provider 凭证。TikHub 操作只提供 `dry_run`，不得用于 live 调用。

```bash
cd frontend
pnpm install
pnpm api:generate
pnpm dev
```

浏览器访问 `http://127.0.0.1:5173`。API 请求固定使用相对路径 `/api/v1`，由 Vite 代理到本地 FastAPI。

首次打开由 SetupGate 自动发现本地 Workspace。无配置时显示四步向导，成功后自动将
`workspace_id`、`profile_draft_id` 及可用的 knowledge/platform source ID 保存在当前
浏览器的 `localStorage` 中。Settings 只在“高级信息”中只读展示这些 ID，不接收凭证。

推荐从仓库根目录统一启动：

```bash
python3 scripts/pir.py setup
python3 scripts/pir.py dev
```

## 验证

```bash
pnpm lint
pnpm typecheck
pnpm test --run
pnpm build
pnpm playwright test
```

Playwright 使用本地 route interception fixture，不需要启动 FastAPI，也不访问真实 Provider。三种项目视口为 `1440x900`、`1024x768` 和 `390x844`。

OpenAPI drift 检查：

```bash
pnpm api:generate
git diff --exit-code -- openapi.json src/api/schema.d.ts
```
