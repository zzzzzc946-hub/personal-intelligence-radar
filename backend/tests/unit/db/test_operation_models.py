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
