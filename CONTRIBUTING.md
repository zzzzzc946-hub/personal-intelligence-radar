# Contributing

感谢对 Personal Intelligence Radar 的改进。提交前请保持改动可复现、最小化，并避免提交
数据库、`.env`、凭据、真实 RawPayload、构建产物或浏览器报告。

## 本地验证

```bash
uv sync --all-groups
pnpm --dir frontend install --frozen-lockfile
uv run pytest backend/tests -q -W error
pnpm --dir frontend test -- --run
uv build
uv run python scripts/audit_release_artifacts.py --dist-dir dist
uv run python scripts/verify_clean_install.py --wheel dist/*.whl
```

请不要在贡献验证中调用真实 TikHub、QVeris、TrendRadar、RSS 或其他外部 Provider。
涉及 schema、公开接口或 Provider 合同的变更应先单独说明兼容性影响。
