from pir.core.contracts import AccountCandidate, ContentCandidate, EventCandidate
from pir.intelligence.normalize import identity_text, normalize_url

IDENTITY_RULES_VERSION = "phase0-v1"


def account_key(candidate: AccountCandidate, platform: str) -> str:
    return ":".join(
        (
            IDENTITY_RULES_VERSION,
            "account",
            identity_text(platform),
            identity_text(candidate.platform_account_id),
        )
    )


def content_key(candidate: ContentCandidate, platform: str) -> str:
    return ":".join(
        (
            IDENTITY_RULES_VERSION,
            "content",
            identity_text(platform),
            identity_text(candidate.platform_content_id),
        )
    )


def event_key(candidate: EventCandidate) -> str:
    if candidate.source_url:
        return f"{IDENTITY_RULES_VERSION}:event:url:{normalize_url(candidate.source_url)}"
    return ":".join(
        (
            IDENTITY_RULES_VERSION,
            "event",
            identity_text(candidate.title),
            candidate.observed_at.date().isoformat(),
            identity_text(candidate.category or ""),
        )
    )
