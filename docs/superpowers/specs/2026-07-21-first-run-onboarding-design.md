# PIR 首次启动与自动配置设计规格

日期：2026-07-21  
状态：已批准设计的书面化版本  
所属工作流：`09 First-run Onboarding`

## 1. 目标

把当前依赖手填 UUID 的本地工作台改造成可恢复、可解释、零付费的首次启动流程。用户第一次打开应用时，只需确认 Workspace 名称、可选行业、本地知识路径和免费 RSS 分类；系统负责创建或发现 Workspace、知识源、已确认 Profile 与 RSS 来源，并把内部 ID 保存到工作台设置。

完成后用户直接进入“今日情报”，不需要理解数据库主键。TikHub、QVeris 和任何需要凭证或可能付费的 Provider 不在本工作流中启用。

## 2. 设计原则

- 默认零费用、零凭证、仅监听 loopback。
- 首次启动不自动访问外部网络；RSS 来源创建后由用户明确点击“抓取第一批情报”才联网。
- 所有创建操作可重试，同一 `idempotency_key` 不产生重复 Workspace 或来源。
- 用户提供的 Markdown 文件或目录始终只读，不写入、移动、重命名或删除。
- 未提供知识路径时，只在应用自有数据目录创建一次最小 Profile Markdown；后续同步也只读取该文件。
- 前端只消费 OpenAPI 生成类型，不复制后端 DTO 或业务规则。
- 任何部分失败都返回已完成步骤和下一步，不伪造成整体成功。

## 3. 用户流程

### 3.1 自动发现

应用启动后先请求 `GET /api/v1/setup/state`：

- 如果存在至少一个可用 Workspace，显示 Workspace 选择页。
- 如果只有一个已就绪 Workspace，自动选择并进入工作台。
- 如果没有 Workspace，进入四步首次启动向导。
- 如果存在未完成初始化，向导恢复到第一个未完成步骤。

### 3.2 四步向导

1. **工作区**：输入名称，行业可选。
2. **个人知识**：选择一个 Markdown 文件或目录；也可选择“暂时跳过”。
3. **免费来源**：选择内置 RSS 分类或添加自定义 HTTPS RSS/Atom URL。此步骤只保存配置，不抓取。
4. **确认**：展示将创建的本地数据、明确“不会请求付费 Provider”，提交初始化。

初始化成功后，前端保存 `workspaceId`、`profileDraftId` 和首个 `knowledgeSourceId`。来源 ID 仍可在设置页的高级区域查看和复制，但不再作为普通用户的必填输入。

## 4. 后端接口

新增 loopback-only router：`backend/src/pir/api/routes/setup.py`。

### 4.1 `GET /api/v1/setup/catalog`

返回内置免费 RSS 目录。每项包含：

- `key`
- `name`
- `category`
- `url`
- `language`
- `enabled_by_default=false`

目录是版本控制内的静态数据，不发起网络请求。首版目录包含国际新闻、科技和 AI/开发三个分类；每个 URL 在发布验收时进行真实免费抓取验证。失效来源可在后续版本替换，不影响已创建的用户自定义来源。

### 4.2 `GET /api/v1/setup/state`

返回：

- 所有 Workspace 的 `id`、`name`、`industry`。
- 每个 Workspace 的知识源、RSS 来源和平台来源摘要。
- 最新已确认 Profile Draft ID。
- `ready`、`needs_profile`、`needs_sources` 等明确状态。
- 数据库 revision、API 版本和付费 Provider 是否保持关闭。

该接口不返回凭证、原始 Provider payload 或私有路径以外的文件内容。

### 4.3 `POST /api/v1/setup/bootstrap`

请求：

```json
{
  "idempotency_key": "UUID",
  "workspace_name": "我的情报雷达",
  "industry": null,
  "knowledge_path": null,
  "rss_catalog_keys": ["world", "technology", "ai-development"],
  "custom_rss_urls": []
}
```

行为按可恢复阶段执行：

1. 使用 `idempotency_key` 派生稳定 Workspace UUID；重复请求复用同一记录。
2. 验证 `knowledge_path` 是现有可读 Markdown 文件或目录，且解析后的路径不通过符号链接逃逸。
3. 未提供路径时，在 `PIR_DATA_DIR/workspaces/<workspace-id>/profile.md` 创建一次应用自有模板，仅写入用户提供的 Workspace 名称和行业，不生成虚构关键词。
4. 创建或复用 Knowledge Source，执行同步。
5. 创建并确认与当前知识哈希一致的 Profile Draft；重复请求复用最新有效 confirmed draft。
6. 创建或复用 RSS Trend Sources。来源默认启用，但本接口不进行 HTTP 请求。
7. 返回每一阶段状态、创建的 ID、警告和 `ready`。

失败恢复合同：已经持久化的合法阶段保留；响应使用非 2xx 表示当前请求失败，并在结构化 detail 中给出 `failed_stage`。同一请求重试从已完成阶段继续。

## 5. 路径与 RSS 安全

### 5.1 本地路径

- 用户路径必须通过 `Path.resolve(strict=True)`。
- 文件仅接受 `.md` 或 `.markdown`。
- 目录扫描继续复用现有 scanner 的 root containment 与 symlink 拒绝规则。
- 应用自有模板使用原子创建，已存在时绝不覆盖。
- API 响应默认只返回 source ID 和显示名称；完整绝对路径仅在本机设置详情中按需返回。

### 5.2 RSS URL

- 只接受 `https`。
- 禁止 URL credentials、fragment、空 hostname 和非标准控制字符。
- 抓取阶段必须拒绝 loopback、private、link-local、multicast 和未指定地址。
- 重定向每一跳重新验证，最多三跳。
- 单次响应最大 2 MB，超时 10 秒，最多 50 条。
- 不执行 HTML、脚本、附件或 feed 内嵌资源。

本工作流只保存来源配置；真实抓取和 SSRF 防护执行器属于紧接的工作流 `10 Free Feed Loop`。

## 6. 前端结构

新增：

- `SetupGate`：在普通路由前加载 setup state。
- `OnboardingPage`：四步向导和恢复状态。
- `WorkspaceSwitcher`：在导航区切换已发现 Workspace。
- `AdvancedIds`：设置页折叠区，只读展示内部 ID。

状态规则：

- `checking`：显示稳定骨架，不闪现 UUID 表单。
- `unconfigured`：显示向导。
- `partial`：显示已完成步骤、失败阶段和重试按钮。
- `ready`：保存设置并进入 `/radar`。
- API 不可达：显示启动诊断，不清除现有本地设置。

键盘、焦点和移动端行为沿用指挥台现有可访问性规则。所有按钮必须有 pending/disabled/error/success 状态；不使用教学式大段说明文字。

## 7. 数据一致性

- 不新增 Alembic revision；复用 `workspaces`、`knowledge_sources`、`profile_drafts`、`trend_sources` 和 `platform_sources`。
- 稳定 UUID 使用项目固定 namespace 与 `idempotency_key`/来源 identity 派生。
- RSS 唯一身份继续服从 `(workspace_id, source_key)`；`source_key` 由规范化 URL 的 SHA-256 派生，显示名放入 `config_json`。
- Profile 只在知识源哈希匹配时视为有效；内容变化后由现有 stale-hash 合同阻止错误确认。
- Workspace 删除不属于本工作流，避免误删历史情报。

## 8. 一键启动

本工作流提供跨平台启动入口：

- `scripts/pir.py setup`：检查 `uv`、Node、pnpm，安装锁定依赖，执行 `alembic upgrade head`。
- `scripts/pir.py dev`：启动 loopback FastAPI 与 Vite，转发退出信号，任一子进程失败时给出明确诊断。
- `scripts/pir.py verify`：运行后端、前端、OpenAPI drift、lint、typecheck、build 和迁移 drift 门禁。

脚本不读取或打印 Provider secrets，不自动创建 `.env` 中的凭证，不启用 live TikHub/QVeris。

## 9. 测试与验收

### 9.1 后端

- 空数据库 state。
- 单 Workspace 自动发现。
- bootstrap RED/GREEN：Workspace、知识源、同步、confirmed Profile、RSS source。
- 相同 idempotency key 重试不重复。
- 阶段失败后重试恢复。
- 用户 Markdown 零写入。
- app-owned profile 文件不覆盖。
- 非 Markdown、缺失路径、symlink escape、非法 RSS URL 拒绝。
- OpenAPI operation IDs 稳定。

### 9.2 前端

- 无配置进入向导。
- 单一 ready Workspace 自动配置。
- 多 Workspace 可切换。
- 部分失败保留进度并可重试。
- 不再要求手填 UUID。
- 高级区域只读展示 ID。
- API 不可达时保留旧设置。

### 9.3 浏览器

Playwright 在 `1440x900`、`1024x768`、`390x844` 验证：

- 首次启动完整路径。
- 键盘导航、焦点恢复、无重叠。
- 完成后进入今日情报。
- 网络请求白名单中没有 TikHub、QVeris 或其他付费 Provider。

## 10. 明确不做

- 不进行真实 RSS 抓取；由工作流 10 完成。
- 不安装或启动 TrendRadar Docker Sidecar。
- 不收集 TikHub/QVeris 凭证。
- 不购买额度或创建云资源。
- 不实现 Workspace 删除、团队协作、用户登录或云同步。
- 不改变 canonical intelligence、评分或预算合同。

## 11. 完成定义

本工作流只有在以下条件全部满足后完成：

1. 新用户不输入任何 UUID 即可得到 ready Workspace 与 confirmed Profile。
2. 重复或中断的 bootstrap 不产生重复记录。
3. 用户 Markdown 有自动化零写入证据。
4. 免费 RSS 来源已配置但没有被 bootstrap 自动请求。
5. 前后端、OpenAPI、Playwright 和全仓库门禁通过。
6. 指挥台在桌面、平板宽度和手机视口可正常完成首次启动。
7. 真实 Provider 请求、凭证、费用和购点均为零。
