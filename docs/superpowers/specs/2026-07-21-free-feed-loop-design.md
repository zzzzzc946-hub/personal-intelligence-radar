# Workstream 10: 真实免费 RSS/Atom 数据闭环设计

## 目标

首页由用户显式触发已启用 RSS/Atom 来源的抓取。每次动作创建持久 `Job`，逐来源隔离失败，持久化 `RawPayload` 与 `TrendObservation`，解析为 canonical intelligence，并在完成后刷新 Today Radar。bootstrap、应用启动和 scheduler 均不自动联网或轮询。

## 范围与边界

- 只处理 `TrendSourceModel(provider="rss", source_kind="feed", enabled=True)`；读取已存在的 `config_json["endpoint"]`。
- 不读取 credentials，不调用 TikHub、QVeris 或 TrendRadar sidecar，不创建 `ToolCall`、预算预留或费用记录；免费动作费用恒为零。
- 不新增表或 Alembic revision，不改 `CURRENT_STATE.md`、`NEXT_STEPS.md`，不写用户 Markdown。
- API 与 UI 只在现有 local workbench 内使用；真实 RSS 只经显式点击触发，测试全部使用可注入 resolver/transport。

## 安全获取器

新增独立的 `pir.trends.free_feed` 服务，接收可注入的 `Resolver` 与已解析地址绑定的 `Transport`。它仅允许绝对 HTTPS URL，拒绝 credentials、fragment、空 host 和非 443 默认/显式协议以外的降级。

每一次初始 URL 和最多三次重定向都执行 DNS 解析，并拒绝 loopback、private、link-local、multicast、unspecified、reserved 及其他非 global-unicast IPv4/IPv6。Transport 必须用本次验证的 IP 建连并保持 TLS `server_hostname` 为原 hostname，因此解析结果直接约束连接，不能先预检 hostname 后交给普通客户端再次 DNS；这防止 DNS rebinding 与解析-连接竞态。每个请求总 timeout 为 10 秒，流式累计不超过 2,000,000 bytes，响应最多解析 50 条；错误输出稳定错误码如 `invalid_url`、`unsafe_address`、`redirect_limit`、`timeout`、`response_too_large`、`http_4xx`、`invalid_xml`。

现有 `RSSAdapter` 保持 XML 到 `ProviderResult` 的 RSS/Atom 映射与 identity 规则（guid/id、canonical URL、stable content hash）。新服务负责实际安全传输；adapter 仅消费受控 response，避免其现有 query 参数代理式请求路径。

## Job 与数据流

`POST /api/v1/trends/free-feeds/fetch` 接收 `workspace_id` 与 client idempotency key，确认 workspace 下存在启用来源后创建或复用 `JobModel(job_type="free_feed.fetch")`，并先提交 transaction。随后用单次调度执行该 Job；外部网络调用期间没有打开 SQLAlchemy transaction。

handler 按稳定 source 顺序逐个抓取。每个来源得到 `ProviderResult` 后在短 transaction 中执行 `ingest_trend_result`，取得/复用 RawPayload 并持久化去重的 TrendObservation；再用同一 raw payload id 调用 `resolve_provider_result`。来源结果记录 source id、显示名、status、inserted/duplicate/warning counts、error_code。单个来源失败继续其余来源。

没有成功来源时 Job 为 `failed`；成功且任一来源失败/有 warning 时为 `partially_succeeded`；全成功为 `succeeded`。重复相同 idempotency key 返回同一 Job 的已持久化摘要，不重复发网请求或记录 observation。这个终态需要对 operations `JobExecutionResult`/Scheduler 增加一个只允许 `succeeded|partially_succeeded` 的结果状态字段，作为 Workstream 10 的窄共享合同例外；不更改 schema。

## API 契约

新增 loopback-protected `trends` router 端点：

- `POST /api/v1/trends/free-feeds/fetch`：建立或返回 Job，响应操作 id、overall status、来源级 summary 与 error code。
- `GET /api/v1/trends/free-feeds/jobs/{job_id}?workspace_id=...`：读取同一持久摘要，供页面重载/轮询恢复。

返回值不暴露 endpoint、raw payload 或解析地址。API 的 source id、name、status、计数和稳定 error code 可观察；`operations/jobs` 继续是通用审计视图。

## 前端

RadarHeader 增加图标加文字的“抓取免费来源”命令。未配置 workspace 或无启用 RSS 时禁用并给出当前状态；运行中禁用重复点击；完成页内展示紧凑来源级结果。成功或部分成功时 invalidates/refetches radar query；失败保留现有 Radar 内容并显示错误状态。布局复用当前 command-center CSS，在 1440x900、1024x768、390x844 不能横向溢出。

## 测试与验收

- 后端：transport/resolver mock 覆盖 URL、每跳重定向、防 DNS rebinding、timeout、byte cap、RSS/Atom、50 条限制和 source 隔离。
- 垂直切片：job 创建后外部执行无 transaction、RawPayload/TrendObservation/canonical resolution、幂等重放、三种 overall status、零 ToolCall/ledger/paid provider 调用。
- API/OpenAPI：loopback、防越权 workspace、稳定 operation id 和响应 DTO。
- 前端：按钮所有状态、来源结果、Radar invalidate；Vitest 和 Playwright 三视口验证无溢出。
- 真实 RSS 验收只在明确请求后执行，并记录请求来源、HTTP 结果和零付费调用证据。

## 明确不做

- 定时抓取、后台自动刷新、bootstrap 联网。
- 新迁移、付费 provider、credentials、sidecar 或 budget/ToolCall 集成。
- 改动评分、canonical intelligence 数据模型、用户 Markdown 或总控状态文件。
