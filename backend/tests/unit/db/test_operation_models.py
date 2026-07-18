from decimal import Decimal

from sqlalchemy import Numeric

from pir.core.contracts import JobStatus, ToolCallStatus
from pir.db.models import CostLedgerModel, JobModel, ToolCallModel


def test_operation_models_use_shared_status_values_and_decimal_costs() -> None:
    tool_call = ToolCallModel(
        workspace_id="00000000-0000-0000-0000-000000000001",
        provider="rss",
        platform="rss",
        capability="poll",
    )
    job = JobModel(
        workspace_id="00000000-0000-0000-0000-000000000001",
        job_type="rss_poll",
        idempotency_key="workspace:rss:2026-07-18T08",
    )
    cost = CostLedgerModel(
        workspace_id="00000000-0000-0000-0000-000000000001",
        provider="rss",
        cost_type="actual",
        amount=Decimal("0"),
        unit="usd",
    )

    amount_column = CostLedgerModel.__table__.c.amount

    assert tool_call.status == ToolCallStatus.PENDING
    assert job.status == JobStatus.PENDING
    assert cost.amount == Decimal("0")
    assert isinstance(amount_column.type, Numeric)
