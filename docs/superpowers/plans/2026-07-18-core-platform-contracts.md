# Core Platform And Contracts Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Create the tested backend foundation that every later workstream consumes: settings, canonical Provider contracts, shared operation records, SQLite configuration, migrations, health API, and OpenAPI.

**Architecture:** A Python package under `backend/src/pir` separates pure Pydantic contracts from SQLAlchemy persistence and FastAPI delivery. SQLite is configured through one engine factory with required PRAGMAs. The initial migration contains only shared cross-module tables; feature-owned canonical tables arrive in their owning workstreams.

**Tech Stack:** Python 3.12, uv, FastAPI 0.139.x, Pydantic 2.x, pydantic-settings 2.x, SQLAlchemy 2.0.x, Alembic 1.18.x, SQLite, pytest, Ruff, mypy

## Global Constraints

- Python requirement is `>=3.12,<3.14`.
- Application package name is `pir`.
- Source root is `backend/src`.
- Test root is `backend/tests`.
- Default database URL is `sqlite:///./data/pir.db`.
- SQLite must enable `foreign_keys=ON`, `journal_mode=WAL`, `synchronous=NORMAL`, and `busy_timeout=5000`.
- Default bind host is `127.0.0.1`.
- Costs use `Decimal`, never float.
- Canonical contract datetimes must have UTC offset exactly equal to zero.
- Provider adapters convert source timestamps to UTC before constructing canonical contracts.
- Provider-private payload fields remain outside canonical contracts.
- No feature module implementation is included in this plan.

---

### Task 1: Python Toolchain, Package, And Settings

**Files:**
- Create: `pyproject.toml`
- Create: `.python-version`
- Create: `backend/src/pir/__init__.py`
- Create: `backend/src/pir/core/__init__.py`
- Create: `backend/src/pir/core/settings.py`
- Create: `backend/tests/conftest.py`
- Create: `backend/tests/unit/core/test_settings.py`

**Interfaces:**
- Consumes: environment variables prefixed with `PIR_`
- Produces: `Settings`, `get_settings()`

- [ ] **Step 1: Write the failing settings test**

```python
# backend/tests/unit/core/test_settings.py
from pir.core.settings import Settings


def test_settings_default_to_local_only_and_sqlite() -> None:
    settings = Settings(_env_file=None)

    assert settings.app_host == "127.0.0.1"
    assert settings.app_port == 8765
    assert settings.database_url == "sqlite:///./data/pir.db"
    assert settings.log_level == "INFO"


def test_settings_read_pir_prefixed_environment(monkeypatch) -> None:
    monkeypatch.setenv("PIR_APP_PORT", "9001")
    monkeypatch.setenv("PIR_DATABASE_URL", "sqlite:///./data/test.db")

    settings = Settings(_env_file=None)

    assert settings.app_port == 9001
    assert settings.database_url == "sqlite:///./data/test.db"
```

- [ ] **Step 2: Add the package configuration**

```toml
# pyproject.toml
[build-system]
requires = ["hatchling>=1.27"]
build-backend = "hatchling.build"

[project]
name = "personal-intelligence-radar"
version = "0.1.0.dev0"
description = "Local-first personal intelligence and inspiration radar"
readme = "README.md"
requires-python = ">=3.12,<3.14"
license = { file = "LICENSE" }
dependencies = [
  "alembic>=1.18.5,<1.19",
  "fastapi>=0.139.2,<0.140",
  "pydantic>=2.12,<3",
  "pydantic-settings>=2,<3",
  "sqlalchemy>=2.0.51,<2.1",
  "uvicorn[standard]>=0.35,<1",
]

[dependency-groups]
dev = [
  "httpx2>=2,<3",
  "mypy>=1.16,<2",
  "pytest>=8,<10",
  "pytest-cov>=6,<8",
  "ruff>=0.12,<1",
]

[tool.hatch.build.targets.wheel]
packages = ["backend/src/pir"]

[tool.pytest.ini_options]
testpaths = ["backend/tests"]
pythonpath = ["backend/src"]
addopts = "-ra --strict-markers"

[tool.ruff]
target-version = "py312"
line-length = 100
src = ["backend/src", "backend/tests"]

[tool.ruff.lint]
select = ["E", "F", "I", "B", "UP", "RUF"]

[tool.mypy]
python_version = "3.12"
strict = true
files = ["backend/src"]
plugins = ["pydantic.mypy", "sqlalchemy.ext.mypy.plugin"]
```

```text
# .python-version
3.12
```

- [ ] **Step 3: Add the settings implementation**

```python
# backend/src/pir/core/settings.py
from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="PIR_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_host: str = "127.0.0.1"
    app_port: int = Field(default=8765, ge=1, le=65535)
    database_url: str = "sqlite:///./data/pir.db"
    log_level: str = "INFO"


@lru_cache
def get_settings() -> Settings:
    return Settings()
```

```python
# backend/src/pir/__init__.py
__all__ = ["__version__"]

__version__ = "0.1.0.dev0"
```

```python
# backend/src/pir/core/__init__.py
from pir.core.settings import Settings, get_settings

__all__ = ["Settings", "get_settings"]
```

```python
# backend/tests/conftest.py
from collections.abc import Iterator

import pytest

from pir.core.settings import get_settings


@pytest.fixture(autouse=True)
def clear_settings_cache() -> Iterator[None]:
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()
```

- [ ] **Step 4: Run the tests**

Run:

```bash
uv python install 3.12
uv sync --all-groups
uv run pytest backend/tests/unit/core/test_settings.py -q
```

Expected: `2 passed`.

- [ ] **Step 5: Commit**

```bash
git add pyproject.toml .python-version backend/src/pir backend/tests
git commit -m "build: initialize backend toolchain"
```

---

### Task 2: Shared Enums And Provider Contracts

**Files:**
- Create: `backend/src/pir/core/contracts/__init__.py`
- Create: `backend/src/pir/core/contracts/enums.py`
- Create: `backend/src/pir/core/contracts/provider.py`
- Create: `backend/src/pir/core/contracts/candidates.py`
- Test: `backend/tests/unit/core/test_provider_contracts.py`

**Interfaces:**
- Consumes: Provider adapter output
- Produces: `ProviderEnvelope`, `CostAmount`, `EventCandidate`, `ContentCandidate`, `AccountCandidate`, `ProviderResult`

- [ ] **Step 1: Write failing contract tests**

```python
# backend/tests/unit/core/test_provider_contracts.py
from datetime import UTC, datetime, timedelta, timezone
from decimal import Decimal

import pytest
from pydantic import ValidationError

from pir.core.contracts import (
    AccountCandidate,
    CandidateKind,
    ContentCandidate,
    ContentType,
    CostAmount,
    EventCandidate,
    ProviderEnvelope,
    ProviderResult,
)


def envelope() -> ProviderEnvelope:
    return ProviderEnvelope(
        provider="tikhub",
        platform="douyin",
        capability="keyword_search",
        schema_version="tikhub-v5.3.2",
        request_id="req_123",
        collected_at=datetime(2026, 7, 18, 8, 0, tzinfo=UTC),
        parameters_summary={"keyword": "AI"},
        raw_payload_reference="raw/req_123.json",
        estimated_cost=CostAmount(amount=Decimal("0.002"), unit="usd"),
    )


def test_provider_result_accepts_discriminated_candidates() -> None:
    result = ProviderResult(
        envelope=envelope(),
        candidates=[
            EventCandidate(
                title="AI topic rises",
                observed_at=datetime(2026, 7, 18, 8, 0, tzinfo=UTC),
            ),
            ContentCandidate(
                platform_content_id="aweme_1",
                content_type=ContentType.VIDEO,
                title="A video",
            ),
            AccountCandidate(platform_account_id="user_1", display_name="Creator"),
        ],
    )

    assert [item.kind for item in result.candidates] == [
        CandidateKind.EVENT,
        CandidateKind.CONTENT,
        CandidateKind.ACCOUNT,
    ]


def test_provider_result_parses_raw_discriminated_candidate_dict() -> None:
    result = ProviderResult(
        envelope=envelope(),
        candidates=[
            {
                "kind": "event",
                "title": "Raw event",
                "observed_at": "2026-07-18T08:00:00Z",
            }
        ],
    )

    assert isinstance(result.candidates[0], EventCandidate)


def test_provider_envelope_rejects_naive_datetime() -> None:
    with pytest.raises(ValidationError):
        ProviderEnvelope(
            provider="rss",
            platform="rss",
            capability="poll",
            schema_version="1",
            collected_at=datetime(2026, 7, 18, 8, 0),
            raw_payload_reference="raw/rss.json",
        )


def test_event_candidate_rejects_naive_datetime() -> None:
    with pytest.raises(ValidationError):
        EventCandidate(
            title="Naive event",
            observed_at=datetime(2026, 7, 18, 8, 0),
        )


def test_contract_datetime_rejects_non_utc_offset() -> None:
    with pytest.raises(ValidationError):
        ProviderEnvelope(
            provider="rss",
            platform="rss",
            capability="poll",
            schema_version="1",
            collected_at=datetime(
                2026,
                7,
                18,
                16,
                0,
                tzinfo=timezone(timedelta(hours=8)),
            ),
            raw_payload_reference="raw/rss.json",
        )


def test_candidate_rejects_extra_fields() -> None:
    with pytest.raises(ValidationError):
        EventCandidate(
            title="Unexpected field",
            observed_at=datetime(2026, 7, 18, 8, 0, tzinfo=UTC),
            unexpected="blocked",
        )


def test_provider_fields_are_excluded_from_serialization() -> None:
    candidate = EventCandidate(
        title="Provider detail",
        observed_at=datetime(2026, 7, 18, 8, 0, tzinfo=UTC),
        provider_fields={"source_rank": 7},
    )

    assert candidate.provider_fields == {"source_rank": 7}
    assert "provider_fields" not in candidate.model_dump()


def test_cost_amount_rejects_float() -> None:
    with pytest.raises(ValidationError):
        CostAmount(amount=0.1, unit="usd")
```

- [ ] **Step 2: Implement enums**

```python
# backend/src/pir/core/contracts/enums.py
from enum import StrEnum


class CandidateKind(StrEnum):
    EVENT = "event"
    CONTENT = "content"
    ACCOUNT = "account"


class ContentType(StrEnum):
    VIDEO = "video"
    IMAGE = "image"
    ARTICLE = "article"
    AUDIO = "audio"
    POST = "post"
    OTHER = "other"


class JobStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    PARTIALLY_SUCCEEDED = "partially_succeeded"
    FAILED = "failed"
    CANCELLED = "cancelled"


class ToolCallStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    CANCELLED = "cancelled"
```

- [ ] **Step 3: Implement Provider envelope**

```python
# backend/src/pir/core/contracts/provider.py
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Annotated, Any

from pydantic import AfterValidator, BaseModel, ConfigDict, Field


def require_utc_datetime(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() != timedelta(0):
        raise ValueError("datetime must have UTC offset zero")
    return value


UtcDatetime = Annotated[datetime, AfterValidator(require_utc_datetime)]


class CostAmount(BaseModel):
    model_config = ConfigDict(strict=True, frozen=True)

    amount: Decimal = Field(ge=Decimal("0"))
    unit: str = Field(min_length=1, max_length=32)


class ProviderEnvelope(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    provider: str = Field(min_length=1, max_length=64)
    platform: str = Field(min_length=1, max_length=64)
    capability: str = Field(min_length=1, max_length=128)
    schema_version: str = Field(min_length=1, max_length=128)
    request_id: str | None = Field(default=None, max_length=256)
    collected_at: UtcDatetime
    parameters_summary: dict[str, Any] = Field(default_factory=dict)
    raw_payload_reference: str = Field(min_length=1, max_length=1024)
    estimated_cost: CostAmount | None = None
    actual_cost: CostAmount | None = None
```

- [ ] **Step 4: Implement candidate contracts**

```python
# backend/src/pir/core/contracts/candidates.py
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from pir.core.contracts.enums import CandidateKind, ContentType
from pir.core.contracts.provider import ProviderEnvelope, UtcDatetime


class CandidateBase(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_url: str | None = None
    provider_fields: dict[str, Any] = Field(default_factory=dict, exclude=True)


class EventCandidate(CandidateBase):
    kind: Literal[CandidateKind.EVENT] = CandidateKind.EVENT
    external_id: str | None = None
    title: str = Field(min_length=1)
    summary: str | None = None
    category: str | None = None
    observed_at: UtcDatetime


class ContentCandidate(CandidateBase):
    kind: Literal[CandidateKind.CONTENT] = CandidateKind.CONTENT
    platform_content_id: str = Field(min_length=1)
    content_type: ContentType
    title: str | None = None
    description: str | None = None
    author_external_id: str | None = None
    published_at: UtcDatetime | None = None
    interaction_metrics: dict[str, int | float | None] = Field(default_factory=dict)


class AccountCandidate(CandidateBase):
    kind: Literal[CandidateKind.ACCOUNT] = CandidateKind.ACCOUNT
    platform_account_id: str = Field(min_length=1)
    display_name: str | None = None
    profile_url: str | None = None


Candidate = Annotated[
    EventCandidate | ContentCandidate | AccountCandidate,
    Field(discriminator="kind"),
]


class ProviderResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    envelope: ProviderEnvelope
    candidates: list[Candidate] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
```

```python
# backend/src/pir/core/contracts/__init__.py
from pir.core.contracts.candidates import (
    AccountCandidate,
    Candidate,
    ContentCandidate,
    EventCandidate,
    ProviderResult,
)
from pir.core.contracts.enums import CandidateKind, ContentType, JobStatus, ToolCallStatus
from pir.core.contracts.provider import CostAmount, ProviderEnvelope, UtcDatetime

__all__ = [
    "AccountCandidate",
    "Candidate",
    "CandidateKind",
    "ContentCandidate",
    "ContentType",
    "CostAmount",
    "EventCandidate",
    "JobStatus",
    "ProviderEnvelope",
    "ProviderResult",
    "ToolCallStatus",
    "UtcDatetime",
]
```

- [ ] **Step 5: Run contract tests**

Run:

```bash
uv run pytest backend/tests/unit/core/test_provider_contracts.py -q
```

Expected: `8 passed`.

- [ ] **Step 6: Commit**

```bash
git add backend/src/pir/core/contracts backend/tests/unit/core/test_provider_contracts.py
git commit -m "feat: define shared provider contracts"
```

---

### Task 3: SQLite Engine And Shared Persistence Models

**Files:**
- Create: `backend/src/pir/db/__init__.py`
- Create: `backend/src/pir/db/base.py`
- Create: `backend/src/pir/db/session.py`
- Create: `backend/src/pir/db/models/__init__.py`
- Create: `backend/src/pir/db/models/workspace.py`
- Create: `backend/src/pir/db/models/operations.py`
- Test: `backend/tests/integration/db/test_sqlite_engine.py`
- Test: `backend/tests/integration/db/test_operation_persistence.py`
- Test: `backend/tests/unit/db/test_operation_models.py`

**Interfaces:**
- Consumes: `Settings.database_url`, shared enums
- Produces: `Base`, `build_engine()`, `build_session_factory()`, `WorkspaceModel`, `RawPayloadModel`, `ToolCallModel`, `CostLedgerModel`, `JobModel`

- [ ] **Step 1: Write failing SQLite PRAGMA test**

```python
# backend/tests/integration/db/test_sqlite_engine.py
from pathlib import Path

from sqlalchemy import text

from pir.db.session import build_engine


def test_sqlite_engine_enables_required_pragmas(tmp_path: Path) -> None:
    engine = build_engine(f"sqlite:///{tmp_path / 'pir.db'}")

    with engine.connect() as connection:
        foreign_keys = connection.execute(text("PRAGMA foreign_keys")).scalar_one()
        journal_mode = connection.execute(text("PRAGMA journal_mode")).scalar_one()
        busy_timeout = connection.execute(text("PRAGMA busy_timeout")).scalar_one()

    assert foreign_keys == 1
    assert str(journal_mode).lower() == "wal"
    assert busy_timeout == 5000
```

- [ ] **Step 2: Implement the declarative base and engine**

```python
# backend/src/pir/db/base.py
from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    pass
```

```python
# backend/src/pir/db/session.py
import sqlite3
from collections.abc import Callable

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import Session, sessionmaker


def _configure_sqlite(connection: sqlite3.Connection, _: object) -> None:
    cursor = connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.execute("PRAGMA journal_mode=WAL")
    cursor.execute("PRAGMA synchronous=NORMAL")
    cursor.execute("PRAGMA busy_timeout=5000")
    cursor.close()


def build_engine(database_url: str) -> Engine:
    connect_args = {"check_same_thread": False} if database_url.startswith("sqlite") else {}
    engine = create_engine(database_url, connect_args=connect_args)
    if database_url.startswith("sqlite"):
        event.listen(engine, "connect", _configure_sqlite)
    return engine


def build_session_factory(engine: Engine) -> Callable[[], Session]:
    return sessionmaker(bind=engine, expire_on_commit=False)
```

- [ ] **Step 3: Implement shared models**

```python
# backend/src/pir/db/models/workspace.py
import uuid
from datetime import UTC, datetime

from sqlalchemy import DateTime, String
from sqlalchemy.orm import Mapped, mapped_column

from pir.db.base import Base


class WorkspaceModel(Base):
    __tablename__ = "workspaces"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    industry: Mapped[str | None] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
        nullable=False,
    )
```

```python
# backend/src/pir/db/models/operations.py
import uuid
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import DateTime, ForeignKey, Integer, JSON, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from pir.core.contracts import JobStatus, ToolCallStatus
from pir.db.base import Base


def utc_now() -> datetime:
    return datetime.now(UTC)


class RawPayloadModel(Base):
    __tablename__ = "raw_payloads"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    provider: Mapped[str] = mapped_column(String(64), index=True)
    request_id: Mapped[str | None] = mapped_column(String(256), index=True)
    content_type: Mapped[str] = mapped_column(String(128), default="application/json")
    storage_reference: Mapped[str] = mapped_column(String(1024), unique=True)
    payload_hash: Mapped[str] = mapped_column(String(64), index=True)
    summary: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class ToolCallModel(Base):
    __tablename__ = "tool_calls"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    workspace_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("workspaces.id"), index=True)
    raw_payload_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("raw_payloads.id"))
    provider: Mapped[str] = mapped_column(String(64), index=True)
    platform: Mapped[str] = mapped_column(String(64), index=True)
    capability: Mapped[str] = mapped_column(String(128), index=True)
    status: Mapped[str] = mapped_column(
        String(32),
        default=ToolCallStatus.PENDING.value,
    )
    requested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    parameters_summary: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    retry_count: Mapped[int] = mapped_column(Integer, default=0)
    latency_ms: Mapped[int | None] = mapped_column(Integer)
    result_count: Mapped[int | None] = mapped_column(Integer)
    provider_request_id: Mapped[str | None] = mapped_column(String(256), index=True)
    error_code: Mapped[str | None] = mapped_column(String(128))
    error_message: Mapped[str | None] = mapped_column(Text)

    def __init__(self, **kwargs: Any) -> None:
        kwargs.setdefault("status", ToolCallStatus.PENDING.value)
        super().__init__(**kwargs)


class CostLedgerModel(Base):
    __tablename__ = "cost_ledger"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    workspace_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("workspaces.id"), index=True)
    tool_call_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("tool_calls.id"), index=True)
    provider: Mapped[str] = mapped_column(String(64), index=True)
    cost_type: Mapped[str] = mapped_column(String(32))
    amount: Mapped[Decimal] = mapped_column(Numeric(20, 8))
    unit: Mapped[str] = mapped_column(String(32))
    external_ledger_id: Mapped[str | None] = mapped_column(String(256), index=True)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class JobModel(Base):
    __tablename__ = "jobs"
    __table_args__ = (UniqueConstraint("idempotency_key", name="uq_jobs_idempotency_key"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    workspace_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("workspaces.id"), index=True)
    job_type: Mapped[str] = mapped_column(String(128), index=True)
    idempotency_key: Mapped[str] = mapped_column(String(256))
    status: Mapped[str] = mapped_column(
        String(32),
        default=JobStatus.PENDING.value,
        index=True,
    )
    scheduled_for: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    attempt_count: Mapped[int] = mapped_column(Integer, default=0)
    lease_owner: Mapped[str | None] = mapped_column(String(128))
    lease_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    progress: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    result_summary: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    error_code: Mapped[str | None] = mapped_column(String(128))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        onupdate=utc_now,
    )

    def __init__(self, **kwargs: Any) -> None:
        kwargs.setdefault("status", JobStatus.PENDING.value)
        super().__init__(**kwargs)
```

```python
# backend/src/pir/db/models/__init__.py
from pir.db.models.operations import CostLedgerModel, JobModel, RawPayloadModel, ToolCallModel
from pir.db.models.workspace import WorkspaceModel

__all__ = [
    "CostLedgerModel",
    "JobModel",
    "RawPayloadModel",
    "ToolCallModel",
    "WorkspaceModel",
]
```

```python
# backend/src/pir/db/__init__.py
from pir.db.base import Base
from pir.db.session import build_engine, build_session_factory

__all__ = ["Base", "build_engine", "build_session_factory"]
```

- [ ] **Step 4: Add model tests**

```python
# backend/tests/unit/db/test_operation_models.py
import uuid
from decimal import Decimal

from pir.core.contracts import JobStatus, ToolCallStatus
from pir.db.models import CostLedgerModel, JobModel, ToolCallModel


def test_operation_models_use_shared_status_values() -> None:
    workspace_id = uuid.UUID("00000000-0000-0000-0000-000000000001")
    tool_call = ToolCallModel(
        workspace_id=workspace_id,
        provider="rss",
        platform="rss",
        capability="poll",
    )
    job = JobModel(
        workspace_id=workspace_id,
        job_type="rss_poll",
        idempotency_key="workspace:rss:2026-07-18T08",
    )
    cost = CostLedgerModel(
        workspace_id=workspace_id,
        provider="rss",
        cost_type="actual",
        amount=Decimal("0"),
        unit="usd",
    )

    assert tool_call.status == ToolCallStatus.PENDING.value
    assert job.status == JobStatus.PENDING.value
    assert cost.amount == Decimal("0")
```

- [ ] **Step 5: Add SQLite persistence contract tests**

```python
# backend/tests/integration/db/test_operation_persistence.py
import uuid
from decimal import Decimal
from pathlib import Path

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from pir.db import Base, build_engine, build_session_factory
from pir.db.models import (
    CostLedgerModel,
    JobModel,
    RawPayloadModel,
    ToolCallModel,
    WorkspaceModel,
)


def test_operation_models_round_trip_through_sqlite(tmp_path: Path) -> None:
    engine = build_engine(f"sqlite:///{tmp_path / 'round-trip.db'}")
    Base.metadata.create_all(engine)
    session_factory = build_session_factory(engine)

    workspace_id = uuid.UUID("00000000-0000-0000-0000-000000000001")
    raw_payload_id = uuid.UUID("00000000-0000-0000-0000-000000000002")
    tool_call_id = uuid.UUID("00000000-0000-0000-0000-000000000003")
    cost_id = uuid.UUID("00000000-0000-0000-0000-000000000004")
    job_id = uuid.UUID("00000000-0000-0000-0000-000000000005")

    with session_factory() as session:
        session.add_all(
            [
                WorkspaceModel(id=workspace_id, name="MAX"),
                RawPayloadModel(
                    id=raw_payload_id,
                    provider="rss",
                    storage_reference="raw/rss-1.json",
                    payload_hash="a" * 64,
                ),
                ToolCallModel(
                    id=tool_call_id,
                    workspace_id=workspace_id,
                    raw_payload_id=raw_payload_id,
                    provider="rss",
                    platform="rss",
                    capability="poll",
                ),
                CostLedgerModel(
                    id=cost_id,
                    workspace_id=workspace_id,
                    tool_call_id=tool_call_id,
                    provider="rss",
                    cost_type="actual",
                    amount=Decimal("0.12500000"),
                    unit="usd",
                ),
                JobModel(
                    id=job_id,
                    workspace_id=workspace_id,
                    job_type="rss_poll",
                    idempotency_key="workspace:rss:2026-07-18T08",
                ),
            ]
        )
        session.commit()

    with engine.connect() as connection:
        tool_status = connection.execute(text("SELECT status FROM tool_calls")).scalar_one()
        job_status = connection.execute(text("SELECT status FROM jobs")).scalar_one()

    assert tool_status == "pending"
    assert job_status == "pending"

    with session_factory() as session:
        loaded_tool_call = session.get(ToolCallModel, tool_call_id)
        loaded_cost = session.get(CostLedgerModel, cost_id)
        loaded_job = session.get(JobModel, job_id)

    assert loaded_tool_call is not None
    assert loaded_tool_call.workspace_id == workspace_id
    assert isinstance(loaded_tool_call.workspace_id, uuid.UUID)
    assert loaded_cost is not None
    assert loaded_cost.amount == Decimal("0.12500000")
    assert loaded_job is not None
    assert loaded_job.id == job_id
    assert isinstance(loaded_job.id, uuid.UUID)


def test_sqlite_rejects_missing_workspace_foreign_key(tmp_path: Path) -> None:
    engine = build_engine(f"sqlite:///{tmp_path / 'foreign-key.db'}")
    Base.metadata.create_all(engine)
    session_factory = build_session_factory(engine)

    with session_factory() as session:
        session.add(
            ToolCallModel(
                workspace_id=uuid.uuid4(),
                provider="rss",
                platform="rss",
                capability="poll",
            )
        )
        with pytest.raises(IntegrityError):
            session.commit()
```

- [ ] **Step 6: Run database tests**

Run:

```bash
uv run pytest \
  backend/tests/integration/db/test_sqlite_engine.py \
  backend/tests/integration/db/test_operation_persistence.py \
  backend/tests/unit/db/test_operation_models.py -q
```

Expected: `4 passed`.

- [ ] **Step 7: Commit**

```bash
git add backend/src/pir/db backend/tests/integration/db backend/tests/unit/db
git commit -m "feat: add shared sqlite persistence"
```

---

### Task 4: Alembic Initial Migration

**Files:**
- Create: `alembic.ini`
- Create: `backend/migrations/env.py`
- Create: `backend/migrations/script.py.mako`
- Create: `backend/migrations/versions/0001_shared_core.py`
- Test: `backend/tests/integration/db/test_migrations.py`

**Interfaces:**
- Consumes: SQLAlchemy metadata from `pir.db.models`
- Produces: migration revision `0001_shared_core`

- [ ] **Step 1: Write the migration test**

```python
# backend/tests/integration/db/test_migrations.py
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect, text


def test_initial_migration_round_trips_shared_schema(tmp_path: Path) -> None:
    database_url = f"sqlite:///{tmp_path / 'migration.db'}"
    config = Config("alembic.ini")
    config.set_main_option("sqlalchemy.url", database_url)
    engine = create_engine(database_url)
    expected_tables = {
        "alembic_version",
        "workspaces",
        "raw_payloads",
        "tool_calls",
        "cost_ledger",
        "jobs",
    }

    command.upgrade(config, "head")

    assert set(inspect(engine).get_table_names()) == expected_tables
    with engine.connect() as connection:
        revision = connection.execute(
            text("SELECT version_num FROM alembic_version")
        ).scalar_one()
    assert revision == "0001_shared_core"

    command.downgrade(config, "base")

    assert set(inspect(engine).get_table_names()) == {"alembic_version"}
    with engine.connect() as connection:
        version_rows = connection.execute(
            text("SELECT COUNT(*) FROM alembic_version")
        ).scalar_one()
    assert version_rows == 0

    command.upgrade(config, "head")

    inspector = inspect(engine)
    assert set(inspector.get_table_names()) == expected_tables
    with engine.connect() as connection:
        revision = connection.execute(
            text("SELECT version_num FROM alembic_version")
        ).scalar_one()
    assert revision == "0001_shared_core"

    tool_call_columns = {
        column["name"]: column for column in inspector.get_columns("tool_calls")
    }
    job_columns = {
        column["name"]: column for column in inspector.get_columns("jobs")
    }
    assert str(tool_call_columns["status"]["type"]) == "VARCHAR(32)"
    assert str(job_columns["status"]["type"]) == "VARCHAR(32)"

    job_unique_constraints = {
        constraint["name"] for constraint in inspector.get_unique_constraints("jobs")
    }
    assert "uq_jobs_idempotency_key" in job_unique_constraints
```

- [ ] **Step 2: Initialize Alembic configuration**

```ini
# alembic.ini
[alembic]
script_location = backend/migrations
prepend_sys_path = backend/src
sqlalchemy.url = sqlite:///./data/pir.db

[loggers]
keys = root,sqlalchemy,alembic

[handlers]
keys = console

[formatters]
keys = generic

[logger_root]
level = WARN
handlers = console
qualname =

[logger_sqlalchemy]
level = WARN
handlers =
qualname = sqlalchemy.engine

[logger_alembic]
level = INFO
handlers =
qualname = alembic

[handler_console]
class = StreamHandler
args = (sys.stderr,)
level = NOTSET
formatter = generic

[formatter_generic]
format = %(levelname)-5.5s [%(name)s] %(message)s
datefmt = %H:%M:%S
```

```python
# backend/migrations/env.py
from logging.config import fileConfig
from pathlib import Path

from alembic import context
from sqlalchemy import engine_from_config, pool

from pir.db.base import Base
from pir.db import models  # noqa: F401

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def ensure_sqlite_parent(database_url: str) -> None:
    if not database_url.startswith("sqlite:///"):
        return

    database_path = Path(database_url.removeprefix("sqlite:///"))
    if database_path.name != ":memory:":
        database_path.parent.mkdir(parents=True, exist_ok=True)


def run_migrations_offline() -> None:
    context.configure(
        url=config.get_main_option("sqlalchemy.url"),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    database_url = config.get_main_option("sqlalchemy.url")
    ensure_sqlite_parent(database_url)
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata, compare_type=True)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
```

Use the standard Alembic `script.py.mako` produced by:

```bash
uv run alembic init --template generic /tmp/pir-alembic-template
cp /tmp/pir-alembic-template/script.py.mako backend/migrations/script.py.mako
```

- [ ] **Step 3: Generate and review the initial migration**

Run:

```bash
mkdir -p data
uv run alembic revision --autogenerate -m "shared core" --rev-id 0001_shared_core
```

Rename the generated file to:

```text
backend/migrations/versions/0001_shared_core.py
```

Review that it creates only:

```text
workspaces
raw_payloads
tool_calls
cost_ledger
jobs
their foreign keys, indexes, and uq_jobs_idempotency_key
```

Confirm the migration module contains:

```python
revision: str = "0001_shared_core"
down_revision: str | Sequence[str] | None = None
```

- [ ] **Step 4: Run migration tests**

Run:

```bash
uv run pytest backend/tests/integration/db/test_migrations.py -q
uv run alembic upgrade head
uv run alembic check
```

Expected: the upgrade/downgrade/re-upgrade test passes; the stored revision is
`0001_shared_core`; `alembic check` reports no new upgrade operations.

- [ ] **Step 5: Commit**

```bash
git add alembic.ini backend/migrations backend/tests/integration/db/test_migrations.py
git commit -m "feat: add initial database migration"
```

---

### Task 5: FastAPI App, Health, And OpenAPI Contract

**Files:**
- Modify: `pyproject.toml`
- Create or update: `uv.lock`
- Create: `backend/src/pir/api/__init__.py`
- Create: `backend/src/pir/api/dependencies.py`
- Create: `backend/src/pir/api/routes/__init__.py`
- Create: `backend/src/pir/api/routes/health.py`
- Create: `backend/src/pir/main.py`
- Test: `backend/tests/integration/api/test_health.py`
- Test: `backend/tests/contract/test_openapi.py`

**Interfaces:**
- Consumes: `Settings`, SQLite engine
- Produces: reproducible TestClient dependency graph, `create_app()`, `GET /api/v1/health`, OpenAPI schema

- [ ] **Step 1: Write failing API tests**

```python
# backend/tests/integration/api/test_health.py
import asyncio
from pathlib import Path
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

import pir.main as main_module
from pir.core.settings import Settings
from pir.db.session import build_engine


def test_health_reports_application_and_database(tmp_path: Path) -> None:
    app = main_module.create_app(
        Settings(database_url=f"sqlite:///{tmp_path / 'health.db'}", _env_file=None)
    )

    with TestClient(app) as client:
        response = client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "application": "ok",
        "database": "ok",
    }


def test_lifespan_disposes_engine_when_lifespan_context_raises(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    database_url = f"sqlite:///{tmp_path / 'exception.db'}"
    engine = build_engine(database_url)
    dispose = Mock(wraps=engine.dispose)
    monkeypatch.setattr(engine, "dispose", dispose)
    monkeypatch.setattr(main_module, "build_engine", lambda _: engine)
    app = main_module.create_app(Settings(database_url=database_url, _env_file=None))

    async def raise_inside_lifespan() -> None:
        async with app.router.lifespan_context(app):
            raise RuntimeError("lifespan body failed")

    with pytest.raises(RuntimeError, match="lifespan body failed"):
        asyncio.run(raise_inside_lifespan())

    dispose.assert_called_once_with()
```

```python
# backend/tests/contract/test_openapi.py
from pir.core.settings import Settings
from pir.main import create_app


def test_openapi_has_stable_title_version_and_health_operation() -> None:
    schema = create_app(Settings(_env_file=None)).openapi()

    assert schema["info"]["title"] == "Personal Intelligence Radar API"
    assert schema["info"]["version"] == "0.1.0"
    assert schema["paths"]["/api/v1/health"]["get"]["operationId"] == "get_health"
```

- [ ] **Step 2: Implement dependencies and health route**

```python
# backend/src/pir/api/dependencies.py
from collections.abc import Iterator

from fastapi import Request
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from pir.db.session import build_session_factory


def get_engine(request: Request) -> Engine:
    return request.app.state.engine


def get_session(request: Request) -> Iterator[Session]:
    factory = build_session_factory(get_engine(request))
    with factory() as session:
        yield session
```

```python
# backend/src/pir/api/routes/health.py
from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import Engine, text

from pir.api.dependencies import get_engine

router = APIRouter(tags=["health"])


class HealthResponse(BaseModel):
    status: Literal["ok"]
    application: Literal["ok"]
    database: Literal["ok"]


@router.get("/health", operation_id="get_health", response_model=HealthResponse)
def get_health(engine: Engine = Depends(get_engine)) -> HealthResponse:
    with engine.connect() as connection:
        connection.execute(text("SELECT 1")).scalar_one()
    return HealthResponse(status="ok", application="ok", database="ok")
```

- [ ] **Step 3: Implement application factory**

```python
# backend/src/pir/main.py
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI

from pir.api.routes.health import router as health_router
from pir.core.settings import Settings, get_settings
from pir.db.session import build_engine


def create_app(settings: Settings | None = None) -> FastAPI:
    resolved = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if resolved.database_url.startswith("sqlite:///"):
            database_path = Path(resolved.database_url.removeprefix("sqlite:///"))
            database_path.parent.mkdir(parents=True, exist_ok=True)
        engine = build_engine(resolved.database_url)
        app.state.engine = engine
        try:
            yield
        finally:
            engine.dispose()

    app = FastAPI(
        title="Personal Intelligence Radar API",
        version="0.1.0",
        lifespan=lifespan,
    )
    app.include_router(health_router, prefix="/api/v1")
    return app


app = create_app()
```

```python
# backend/src/pir/api/__init__.py
```

```python
# backend/src/pir/api/routes/__init__.py
```

- [ ] **Step 4: Install the supported TestClient dependency**

Replace the legacy development dependency with:

```toml
"httpx2>=2,<3",
```

Then update and verify the lockfile:

```bash
uv sync --all-groups
uv lock --check
uv run python -c "import httpx2; print(httpx2.__version__)"
```

Expected: `httpx2` imports successfully and the lockfile matches
`pyproject.toml`.

- [ ] **Step 5: Run warning-free API tests**

Run:

```bash
uv run pytest \
  backend/tests/integration/api/test_health.py \
  backend/tests/contract/test_openapi.py -q -W error
```

Expected: `3 passed` with no warnings.

- [ ] **Step 6: Commit**

```bash
git add pyproject.toml uv.lock backend/src/pir/api backend/src/pir/main.py backend/tests/integration/api backend/tests/contract
git commit -m "feat: add application health api"
```

---

### Task 6: Contract Fixtures And Serialization Guard

**Files:**
- Create: `backend/tests/fixtures/provider_results/trendradar_event.json`
- Create: `backend/tests/fixtures/provider_results/tikhub_content.json`
- Create: `backend/tests/fixtures/provider_results/qveris_account.json`
- Create: `backend/tests/contract/test_provider_fixtures.py`

**Interfaces:**
- Consumes: Provider contract JSON
- Produces: cross-workstream fixture format that later adapters must satisfy

- [ ] **Step 1: Add representative fixtures**

Each fixture must contain:

```json
{
  "envelope": {
    "provider": "provider-name",
    "platform": "platform-name",
    "capability": "capability-name",
    "schema_version": "pinned-version",
    "request_id": "redacted-request-id",
    "collected_at": "2026-07-18T08:00:00Z",
    "parameters_summary": {},
    "raw_payload_reference": "fixtures/raw/provider.json",
    "estimated_cost": null,
    "actual_cost": null
  },
  "candidates": [],
  "warnings": []
}
```

Populate:

- TrendRadar fixture with one `event` candidate.
- TikHub fixture with one `content` candidate.
- QVeris fixture with one `account` candidate.

- [ ] **Step 2: Add serialization contract test**

```python
# backend/tests/contract/test_provider_fixtures.py
import json
from pathlib import Path

import pytest

from pir.core.contracts import ProviderResult

FIXTURE_DIR = Path("backend/tests/fixtures/provider_results")


@pytest.mark.parametrize(
    "fixture_name",
    [
        "trendradar_event.json",
        "tikhub_content.json",
        "qveris_account.json",
    ],
)
def test_provider_fixture_round_trip(fixture_name: str) -> None:
    payload = json.loads((FIXTURE_DIR / fixture_name).read_text(encoding="utf-8"))

    result = ProviderResult.model_validate(payload)
    serialized = result.model_dump(mode="json")

    assert serialized["envelope"]["raw_payload_reference"]
    assert "provider_fields" not in serialized["candidates"][0]
```

- [ ] **Step 3: Run contract tests**

Run:

```bash
uv run pytest backend/tests/contract -q
```

Expected: all contract tests pass.

- [ ] **Step 4: Commit**

```bash
git add backend/tests/fixtures backend/tests/contract
git commit -m "test: add provider contract fixtures"
```

---

### Task 7: Wave 1 Verification And Handoff

**Files:**
- Create: `.env.example`
- Modify: `README.md`
- Verify only: `uv.lock`
- Do not modify: `CURRENT_STATE.md`
- Do not modify: `NEXT_STEPS.md`

**Interfaces:**
- Consumes: completed Wave 1 implementation
- Produces: reproducible commands and handoff report to workstream `00`

- [ ] **Step 1: Add safe environment example**

```dotenv
# .env.example
PIR_APP_HOST=127.0.0.1
PIR_APP_PORT=8765
PIR_DATABASE_URL=sqlite:///./data/pir.db
PIR_LOG_LEVEL=INFO
```

- [ ] **Step 2: Add backend development commands to README**

Document:

```bash
uv python install 3.12
uv sync --all-groups
uv run alembic upgrade head
uv run uvicorn pir.main:app --app-dir backend/src --host 127.0.0.1 --port 8765
uv run pytest backend/tests -q
```

- [ ] **Step 3: Run complete verification**

Run:

```bash
uv lock --check
uv run ruff check backend
uv run ruff format --check backend
uv run mypy backend/src
uv run pytest backend/tests -q --cov=pir --cov-report=term-missing
uv run alembic upgrade head
uv run alembic check
```

Expected:

```text
all commands exit 0
no missing migration operations
all tests pass
```

- [ ] **Step 4: Start the API and run smoke request**

Run:

```bash
uv run uvicorn pir.main:app --app-dir backend/src --host 127.0.0.1 --port 8765
curl --fail http://127.0.0.1:8765/api/v1/health
```

Expected:

```json
{"status":"ok","application":"ok","database":"ok"}
```

- [ ] **Step 5: Commit documentation**

```bash
git add .env.example README.md
git commit -m "docs: add backend development workflow"
```

- [ ] **Step 6: Report to workstream 00**

Report:

```text
scope completed
commit list
files changed
contract names and signatures
migration revision
test commands and exact results
coverage result
known issues
merge recommendation
```
