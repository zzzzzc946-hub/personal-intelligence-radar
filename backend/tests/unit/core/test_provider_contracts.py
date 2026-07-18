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
