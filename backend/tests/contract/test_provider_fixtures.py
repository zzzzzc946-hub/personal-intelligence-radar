import json
from pathlib import Path

import pytest

from pir.core.contracts import ProviderResult

FIXTURE_DIR = Path("backend/tests/fixtures/provider_results")


@pytest.mark.parametrize(
    ("fixture_name", "expected_provider", "expected_kind"),
    [
        ("trendradar_event.json", "trendradar", "event"),
        ("tikhub_content.json", "tikhub", "content"),
        ("qveris_account.json", "qveris", "account"),
    ],
)
def test_provider_fixture_round_trip(
    fixture_name: str,
    expected_provider: str,
    expected_kind: str,
) -> None:
    payload = json.loads((FIXTURE_DIR / fixture_name).read_text(encoding="utf-8"))

    result = ProviderResult.model_validate(payload)
    serialized = result.model_dump(mode="json")

    assert serialized["envelope"]["provider"] == expected_provider
    assert serialized["envelope"]["raw_payload_reference"]
    assert len(serialized["candidates"]) == 1
    assert serialized["candidates"][0]["kind"] == expected_kind
    assert "provider_fields" not in serialized["candidates"][0]
