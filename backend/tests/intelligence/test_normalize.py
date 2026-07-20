from datetime import UTC, datetime

from pir.core.contracts import AccountCandidate, ContentCandidate, ContentType, EventCandidate
from pir.intelligence.identity import (
    IDENTITY_RULES_VERSION,
    account_key,
    content_key,
    event_key,
)
from pir.intelligence.normalize import (
    identity_text,
    normalize_candidate,
    normalize_text,
    normalize_url,
)


def test_text_normalization_is_nfkc_and_preserves_display_case() -> None:
    assert normalize_text("  \uff21\uff29\tRadar\n  Update  ") == "AI Radar Update"
    assert identity_text("  Stra\u00dfe  ") == "strasse"


def test_url_normalization_only_lowers_scheme_host_and_removes_fragment() -> None:
    assert normalize_url("HTTPS://Example.COM/Path?Token=AbC&x=1#section") == (
        "https://example.com/Path?Token=AbC&x=1"
    )
    assert normalize_url("https://example.com/item?x=1") != normalize_url(
        "https://example.com/item?x=2"
    )


def test_normalized_candidate_keeps_original_display_evidence() -> None:
    candidate = AccountCandidate(
        platform_account_id="  Creator-01 ",
        display_name="  \uff21\uff29  Creator ",
        profile_url="HTTPS://Example.COM/Profile#bio",
        provider_fields={"private_cursor": "secret"},
    )

    normalized = normalize_candidate(candidate)

    assert normalized.canonical_fields == {
        "display_name": "AI Creator",
        "profile_url": "https://example.com/Profile",
    }
    assert normalized.evidence_fields["display_name"] == "  \uff21\uff29  Creator "
    assert normalized.evidence_fields["profile_url"] == "HTTPS://Example.COM/Profile#bio"
    assert "provider_fields" not in normalized.evidence_fields
    assert "private_cursor" not in normalized.evidence_fields


def test_identity_keys_are_versioned_and_deterministic() -> None:
    account = AccountCandidate(platform_account_id=" \uff21ccount-01 ")
    content = ContentCandidate(
        platform_content_id=" Video-01 ",
        content_type=ContentType.VIDEO,
    )
    event = EventCandidate(
        title="  AI\tLaunch ",
        category=" Technology ",
        observed_at=datetime(2026, 7, 20, 23, 30, tzinfo=UTC),
    )

    assert IDENTITY_RULES_VERSION == "phase0-v1"
    assert account_key(account, "DouYin") == "phase0-v1:account:douyin:account-01"
    assert content_key(content, "DouYin") == "phase0-v1:content:douyin:video-01"
    assert event_key(event) == "phase0-v1:event:ai launch:2026-07-20:technology"


def test_event_url_has_priority_over_title_date_category() -> None:
    first = EventCandidate(
        title="First title",
        category="technology",
        observed_at=datetime(2026, 7, 20, tzinfo=UTC),
        source_url="HTTPS://Example.COM/Event?id=One#top",
    )
    second = EventCandidate(
        title="Entirely different title",
        category="business",
        observed_at=datetime(2026, 7, 21, tzinfo=UTC),
        source_url="https://example.com/Event?id=One",
    )

    assert event_key(first) == event_key(second)


def test_event_fallback_requires_exact_normalized_components() -> None:
    exact = EventCandidate(
        title="AI Launch",
        category="Technology",
        observed_at=datetime(2026, 7, 20, tzinfo=UTC),
    )
    near = EventCandidate(
        title="AI Launches",
        category="Technology",
        observed_at=datetime(2026, 7, 20, tzinfo=UTC),
    )

    assert event_key(exact) != event_key(near)
