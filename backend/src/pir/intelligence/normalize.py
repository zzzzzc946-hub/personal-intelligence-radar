import unicodedata
from dataclasses import dataclass
from typing import Any
from urllib.parse import SplitResult, urlsplit, urlunsplit

from pir.core.contracts import AccountCandidate, ContentCandidate, EventCandidate

CandidateType = AccountCandidate | ContentCandidate | EventCandidate


@dataclass(frozen=True, slots=True)
class NormalizedCandidate:
    canonical_fields: dict[str, Any]
    evidence_fields: dict[str, Any]


def normalize_text(value: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", value).split())


def identity_text(value: str) -> str:
    return normalize_text(value).casefold()


def normalize_url(value: str) -> str:
    normalized = normalize_text(value)
    parts = urlsplit(normalized)
    if not parts.scheme or not parts.hostname:
        return normalized

    host = parts.hostname.casefold()
    if ":" in host and not host.startswith("["):
        host = f"[{host}]"
    userinfo = ""
    if parts.username is not None:
        userinfo = parts.username
        if parts.password is not None:
            userinfo += f":{parts.password}"
        userinfo += "@"
    port = f":{parts.port}" if parts.port is not None else ""
    return urlunsplit(
        SplitResult(
            scheme=parts.scheme.casefold(),
            netloc=f"{userinfo}{host}{port}",
            path=parts.path,
            query=parts.query,
            fragment="",
        )
    )


def _optional_text(value: str | None) -> str | None:
    if value is None:
        return None
    normalized = normalize_text(value)
    return normalized or None


def _optional_url(value: str | None) -> str | None:
    if value is None:
        return None
    normalized = normalize_url(value)
    return normalized or None


def normalize_candidate(candidate: CandidateType) -> NormalizedCandidate:
    evidence = candidate.model_dump(
        mode="json",
        exclude={"provider_fields", "kind"},
        exclude_none=False,
    )
    canonical: dict[str, Any]
    if isinstance(candidate, AccountCandidate):
        evidence["profile_url"] = candidate.profile_url or candidate.source_url
        canonical = {
            "display_name": _optional_text(candidate.display_name),
            "profile_url": _optional_url(candidate.profile_url or candidate.source_url),
        }
    elif isinstance(candidate, ContentCandidate):
        canonical = {
            "content_type": candidate.content_type.value,
            "title": _optional_text(candidate.title),
            "description": _optional_text(candidate.description),
            "source_url": _optional_url(candidate.source_url),
            "published_at": candidate.published_at,
        }
    else:
        canonical = {
            "title": normalize_text(candidate.title),
            "summary": _optional_text(candidate.summary),
            "category": _optional_text(candidate.category),
        }
    return NormalizedCandidate(canonical_fields=canonical, evidence_fields=evidence)
