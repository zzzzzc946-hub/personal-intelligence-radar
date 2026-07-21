# Workstream 11 Release Readiness Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use `superpowers:executing-plans` to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Produce auditable sdist/wheel artifacts that install PIR with migrations and the compiled local workbench, validate them in a source-free environment, and add public-repository hygiene without publishing anything.

**Architecture:** Move Alembic scripts into `pir` package resources while retaining the root development configuration. A Hatch build hook builds the locked Vite application and force-includes it in the wheel; FastAPI serves that installed static app after API routes. An artifact-audit script is the one reusable authority for local and CI release checks.

**Tech Stack:** Python 3.12, Hatchling, uv, Alembic 1.18, FastAPI, pytest, Ruff, mypy, React, TypeScript, Vite, pnpm 11, GitHub Actions.

## Global Constraints

- No migration revision or database schema change; installed migration head remains `0007_intelligence_resolution`.
- All server defaults remain loopback-only (`127.0.0.1`); verification makes no external Provider request and reads no credential.
- `frontend/dist`, build outputs, test reports, databases, `.codex`, `.worktrees`, `graphify-out`, `.pnpm-store`, `.env`, and private paths never enter source control or release artifacts.
- Use the existing `uv.lock` and `frontend/pnpm-lock.yaml`; do not add a second packaging system or a new runtime service.
- Do not create a remote, push, tag, upload, or use paid Provider capabilities.

---

### Task 1: Installed Runtime Resources And CLI

**Files:**
- Create: `backend/src/pir/migrations/__init__.py`
- Move: `backend/migrations/env.py`, `script.py.mako`, and `versions/*.py` to `backend/src/pir/migrations/`
- Create: `backend/src/pir/migrations/alembic.ini`
- Create: `backend/src/pir/runtime.py`
- Create: `backend/src/pir/cli.py`
- Modify: `backend/src/pir/main.py`
- Modify: `alembic.ini`
- Modify: `pyproject.toml`
- Test: `backend/tests/release/test_runtime.py`

**Interfaces:**
- Produces `build_alembic_config(database_url: str) -> Config`, `upgrade_database(database_url: str) -> None`, and console command `pir` with `migrate` and `serve` subcommands.
- `pir migrate --database-url sqlite:////absolute/path/pir.db` upgrades packaged scripts to `0007_intelligence_resolution`.
- `create_app()` continues to expose `/api/v1/*` and mounts package `pir.web` at `/` only when an `index.html` is installed.

- [ ] **Step 1: Write the failing runtime tests**

```python
def test_packaged_config_upgrades_to_fixed_head(tmp_path: Path) -> None:
    database_url = f"sqlite:///{tmp_path / 'installed.db'}"
    upgrade_database(database_url)
    engine = create_engine(database_url)
    with engine.connect() as connection:
        assert connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one() == (
            "0007_intelligence_resolution"
        )


def test_app_serves_packaged_index_when_present(tmp_path: Path) -> None:
    app = create_app(Settings(database_url=f"sqlite:///{tmp_path / 'pir.db'}", _env_file=None))
    with TestClient(app) as client:
        assert client.get("/api/v1/health").status_code == 200
        assert client.get("/").status_code == 200
```

- [ ] **Step 2: Run the focused tests and record RED**

Run:

```bash
UV_CACHE_DIR=/tmp/pir-uv-cache uv run pytest backend/tests/release/test_runtime.py -q -W error
```

Expected: fail because `pir.runtime` and packaged resources do not exist.

- [ ] **Step 3: Implement package-owned migration configuration and CLI**

```python
# backend/src/pir/runtime.py
def build_alembic_config(database_url: str) -> Config:
    config = Config(str(Path(__file__).with_name("migrations") / "alembic.ini"))
    config.set_main_option("sqlalchemy.url", database_url)
    return config


def upgrade_database(database_url: str) -> None:
    command.upgrade(build_alembic_config(database_url), "0007_intelligence_resolution")
```

```toml
# backend/src/pir/migrations/alembic.ini
[alembic]
script_location = %(here)s
prepend_sys_path = .
sqlalchemy.url = sqlite:///./data/pir.db
```

Keep the existing `include_object` and SQLite-parent behavior in the moved `env.py`. Add `pir.web` package discovery to `main.py` with `StaticFiles(..., html=True)` after all API routers, and use `argparse` in `cli.py` so `pir migrate` delegates to `upgrade_database` and `pir serve` calls uvicorn with the configured loopback default.

- [ ] **Step 4: Make the development Alembic config use the package scripts**

```ini
[alembic]
script_location = backend/src/pir/migrations
prepend_sys_path = backend/src
sqlalchemy.url = sqlite:///./data/pir.db
```

Add the `pir` console script and package-data declaration in `pyproject.toml`:

```toml
[project.scripts]
pir = "pir.cli:main"

[tool.hatch.build.targets.wheel]
packages = ["backend/src/pir"]
```

- [ ] **Step 5: Run GREEN and migration compatibility tests**

Run:

```bash
UV_CACHE_DIR=/tmp/pir-uv-cache uv run pytest backend/tests/release/test_runtime.py backend/tests/integration/db/test_migrations.py -q -W error
UV_CACHE_DIR=/tmp/pir-uv-cache uv run alembic heads
```

Expected: tests pass and exactly one head prints `0007_intelligence_resolution`.

- [ ] **Step 6: Commit the isolated runtime change**

```bash
git add pyproject.toml alembic.ini backend/src/pir backend/tests/release/test_runtime.py
git commit -m "feat: package PIR runtime resources"
```

### Task 2: Reproducible Artifact Build And Audit

**Files:**
- Create: `hatch_build.py`
- Create: `scripts/audit_release_artifacts.py`
- Modify: `pyproject.toml`
- Modify: `.gitignore`
- Test: `backend/tests/release/test_artifacts.py`

**Interfaces:**
- `python3 scripts/audit_release_artifacts.py --dist-dir dist` exits `0` only when the newest sdist/wheel satisfy required and forbidden members.
- The custom Hatch hook runs `pnpm --dir frontend build`, force-includes `frontend/dist/**` as `pir/web/**` in wheel, and never tracks the generated directory.

- [ ] **Step 1: Write failing archive-audit tests**

```python
def test_audit_requires_migrations_and_web_index(tmp_path: Path) -> None:
    wheel = tmp_path / "pir-0.1.0-py3-none-any.whl"
    with ZipFile(wheel, "w") as archive:
        archive.writestr("pir/__init__.py", "")
    assert audit([wheel]) == ["wheel missing pir/migrations/versions/0007_intelligence_resolution.py"]


def test_audit_rejects_private_and_generated_members(tmp_path: Path) -> None:
    source = tmp_path / "pir-0.1.0.tar.gz"
    with tarfile.open(source, "w:gz") as archive:
        add_text_member(archive, ".codex/session.json", "private")
    assert audit([source]) == ["sdist contains forbidden member .codex/session.json"]
```

- [ ] **Step 2: Run RED**

Run:

```bash
UV_CACHE_DIR=/tmp/pir-uv-cache uv run pytest backend/tests/release/test_artifacts.py -q -W error
```

Expected: fail because artifact audit does not exist.

- [ ] **Step 3: Implement the build hook and explicit manifests**

```python
# hatch_build.py
class CustomBuildHook(BuildHookInterface):
    def initialize(self, version: str, build_data: dict[str, object]) -> None:
        subprocess.run(("pnpm", "--dir", "frontend", "build"), check=True)
        force_include = build_data.setdefault("force_include", {})
        force_include[str(ROOT / "frontend" / "dist")] = "pir/web"
```

Configure this hook only for the wheel target. Add explicit sdist include patterns for source, migrations, frontend source/lockfile, license and notices; add explicit exclude patterns for every forbidden class. The audit script must inspect ZIP/TAR names, normalize paths, report one stable line per violation, and require `pir/web/index.html`, migration `0007`, license and notices in the appropriate archive.

- [ ] **Step 4: Build and run audit GREEN**

Run:

```bash
rm -rf dist build
UV_CACHE_DIR=/tmp/pir-uv-cache uv build
UV_CACHE_DIR=/tmp/pir-uv-cache uv run python scripts/audit_release_artifacts.py --dist-dir dist
```

Expected: one sdist and one wheel, audit exits `0`, and `git status --short` reports no tracked generated files.

- [ ] **Step 5: Commit artifact policy**

```bash
git add hatch_build.py scripts/audit_release_artifacts.py pyproject.toml .gitignore backend/tests/release/test_artifacts.py
git commit -m "build: package audited release artifacts"
```

### Task 3: Source-Free Installation Check And CI

**Files:**
- Create: `scripts/verify_clean_install.py`
- Create: `.github/workflows/ci.yml`
- Test: `backend/tests/release/test_clean_install.py`

**Interfaces:**
- `python3 scripts/verify_clean_install.py --wheel dist/*.whl` creates temporary venv/database directories, installs only the wheel, invokes `pir migrate`, starts `pir serve` on a selected loopback port, and validates health plus `/`.
- GitHub Actions calls the same artifact audit and clean-install script after backend/frontend gates.

- [ ] **Step 1: Write the failing subprocess contract test**

```python
def test_clean_install_command_requires_exactly_one_wheel(tmp_path: Path) -> None:
    result = subprocess.run(
        [sys.executable, "scripts/verify_clean_install.py", "--wheel", str(tmp_path / "missing.whl")],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 2
    assert "wheel 不存在" in result.stderr
```

- [ ] **Step 2: Run RED**

Run:

```bash
UV_CACHE_DIR=/tmp/pir-uv-cache uv run pytest backend/tests/release/test_clean_install.py -q -W error
```

Expected: fail because the verifier is absent.

- [ ] **Step 3: Implement source-free verification**

```python
with tempfile.TemporaryDirectory(prefix="pir-clean-install-") as directory:
    root = Path(directory)
    venv.create(root / "venv", with_pip=True)
    run((python, "-m", "pip", "install", str(wheel)))
    run((pir, "migrate", "--database-url", f"sqlite:///{root / 'data' / 'pir.db'}"))
    process = Popen((pir, "serve", "--host", "127.0.0.1", "--port", str(port), "--database-url", database_url))
    assert request(f"http://127.0.0.1:{port}/api/v1/health").status == 200
    assert request(f"http://127.0.0.1:{port}/").status == 200
```

Ensure `finally` terminates the child process and the verifier redacts paths from output. The workflow uses `actions/checkout`, `astral-sh/setup-uv`, `actions/setup-node`, `pnpm/action-setup`, frozen lock installs, all backend/frontend non-browser gates, `uv build`, archive audit, and clean-install verification. It does not configure secrets or external Provider inputs.

- [ ] **Step 4: Run local GREEN**

Run:

```bash
UV_CACHE_DIR=/tmp/pir-uv-cache uv run pytest backend/tests/release/test_clean_install.py -q -W error
UV_CACHE_DIR=/tmp/pir-uv-cache uv run python scripts/verify_clean_install.py --wheel dist/*.whl
```

Expected: both exit `0`; verifier reports only local health/static success and no credential or endpoint value.

- [ ] **Step 5: Commit CI and verification**

```bash
git add scripts/verify_clean_install.py .github/workflows/ci.yml backend/tests/release/test_clean_install.py
git commit -m "ci: verify source-free PIR installation"
```

### Task 4: Public Repository Hygiene And Documentation

**Files:**
- Modify: `README.md`
- Create: `CONTRIBUTING.md`
- Create: `SECURITY.md`
- Create: `.github/ISSUE_TEMPLATE/bug_report.yml`
- Create: `.github/ISSUE_TEMPLATE/feature_request.yml`
- Create: `.github/pull_request_template.md`
- Create: `docs/release-checklist.md`
- Test: `backend/tests/release/test_repository_hygiene.py`

**Interfaces:**
- README documents `pip install`/wheel use, `pir migrate`, `pir serve`, source-development commands, and explicit no-publish boundary.
- `docs/release-checklist.md` lists public identity/remote approval, artifact audit, CI green proof, license/notices and secret scan without recording personal data.

- [ ] **Step 1: Write failing hygiene tests**

```python
def test_public_docs_have_no_private_absolute_paths() -> None:
    documents = [Path("README.md"), Path("CONTRIBUTING.md"), Path("SECURITY.md")]
    assert all("/Users/" not in document.read_text(encoding="utf-8") for document in documents)


def test_repository_has_required_public_templates() -> None:
    assert Path(".github/ISSUE_TEMPLATE/bug_report.yml").is_file()
    assert Path(".github/pull_request_template.md").is_file()
```

- [ ] **Step 2: Run RED**

Run:

```bash
UV_CACHE_DIR=/tmp/pir-uv-cache uv run pytest backend/tests/release/test_repository_hygiene.py -q -W error
```

Expected: fail because hygiene documents and templates do not yet exist.

- [ ] **Step 3: Implement concise public documents and templates**

Document responsible disclosure through GitHub private reporting when enabled, otherwise instruct users to open a non-sensitive issue; do not embed any email address. Require contributors to run the local verifier and never commit databases, credentials or generated artifacts. The issue and PR forms collect reproducible, non-sensitive reports only. The release checklist makes Git author name/email and GitHub owner/repository explicit manual gates before any remote operation.

- [ ] **Step 4: Run GREEN**

Run:

```bash
UV_CACHE_DIR=/tmp/pir-uv-cache uv run pytest backend/tests/release/test_repository_hygiene.py -q -W error
git diff --check
```

Expected: both commands exit `0`.

- [ ] **Step 5: Commit public hygiene**

```bash
git add README.md CONTRIBUTING.md SECURITY.md docs/release-checklist.md .github backend/tests/release/test_repository_hygiene.py
git commit -m "docs: prepare public repository hygiene"
```

### Task 5: Workstream Review And Release-Candidate Gate

**Files:**
- Modify: `CURRENT_STATE.md` (controller only, after merge)
- Modify: `NEXT_STEPS.md` (controller only, after merge)

**Interfaces:**
- Consumes the four previous commits and produces auditable local release-candidate evidence only.

- [ ] **Step 1: Run focused release tests**

```bash
UV_CACHE_DIR=/tmp/pir-uv-cache uv run pytest backend/tests/release -q -W error
```

- [ ] **Step 2: Run release code-quality and package gates**

```bash
UV_CACHE_DIR=/tmp/pir-uv-cache uv run ruff check backend scripts hatch_build.py
UV_CACHE_DIR=/tmp/pir-uv-cache uv run ruff format --check backend scripts hatch_build.py
UV_CACHE_DIR=/tmp/pir-uv-cache uv run mypy backend/src
UV_CACHE_DIR=/tmp/pir-uv-cache uv run pytest backend/tests -q -W error
pnpm --dir frontend test -- --run
pnpm --dir frontend lint
pnpm --dir frontend typecheck
pnpm --dir frontend build
UV_CACHE_DIR=/tmp/pir-uv-cache uv build
UV_CACHE_DIR=/tmp/pir-uv-cache uv run python scripts/audit_release_artifacts.py --dist-dir dist
UV_CACHE_DIR=/tmp/pir-uv-cache uv run python scripts/verify_clean_install.py --wheel dist/*.whl
```

Expected: every command exits `0`; all HTTP traffic is loopback-only.

- [ ] **Step 3: Run the explicit high-cost browser release gate once**

Run existing fixture-only Playwright suite at `1440x900`, `1024x768`, and `390x844` after the normal gates. Record only pass counts and viewport evidence; do not commit reports/screenshots.

- [ ] **Step 4: Independent review and controller merge**

Review the archive members, package resource paths, temporary-process cleanup, CI pinned actions, documentation privacy, and diff scope. Merge only with no Critical or Important finding. The controller then updates `CURRENT_STATE.md` and `NEXT_STEPS.md` with commit IDs and verification evidence, commits the state change under the approved public identity, and does not push.
