import json
import logging
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

_REDACTED = "[REDACTED]"
_SENSITIVE_KEYS = {
    "api_key",
    "authorization",
    "access_token",
    "refresh_token",
    "secret",
    "credential",
    "credentials",
    "cookie",
}
_PAYLOAD_BODY_KEYS = {
    "body",
    "raw_payload",
    "raw_payload_body",
    "request_body",
    "response_body",
}
_PRIVATE_PATH = re.compile(r"/(?:Users|home|private|var)/[^\s\"']+")
_NAMED_SECRET = re.compile(
    r"(?i)\b(api[_-]?key|access[_-]?token|refresh[_-]?token|authorization)"
    r"\s*[:=]\s*[^\s,;]+"
)
_BEARER_SECRET = re.compile(r"(?i)\bBearer\s+[^\s,;]+")


def _is_sensitive_key(key: str) -> bool:
    normalized = key.strip().lower().replace("-", "_")
    return normalized in _SENSITIVE_KEYS or normalized.endswith(
        (
            "_api_key",
            "_access_token",
            "_refresh_token",
            "_authorization",
            "_secret",
            "_credential",
            "_credentials",
            "_cookie",
        )
    )


def _is_payload_body_key(key: str) -> bool:
    normalized = key.strip().lower().replace("-", "_")
    return normalized in _PAYLOAD_BODY_KEYS or normalized.endswith(
        ("_raw_payload_body", "_request_body", "_response_body")
    )


def _sanitize_string(value: str) -> str:
    value = _NAMED_SECRET.sub(lambda match: f"{match.group(1)}={_REDACTED}", value)
    value = _BEARER_SECRET.sub(f"Bearer {_REDACTED}", value)
    if Path(value).is_absolute():
        return f"<private-path>/{Path(value).name}"
    return _PRIVATE_PATH.sub(
        lambda match: f"<private-path>/{Path(match.group(0)).name}",
        value,
    )


def _sanitize(value: object, key: str | None = None) -> object:
    if key is not None and (_is_sensitive_key(key) or _is_payload_body_key(key)):
        return _REDACTED
    if isinstance(value, dict):
        return {
            str(item_key): _sanitize(item_value, str(item_key))
            for item_key, item_value in value.items()
        }
    if isinstance(value, (list, tuple)):
        return [_sanitize(item) for item in value]
    if isinstance(value, Path):
        return f"<private-path>/{value.name}"
    if isinstance(value, str):
        return _sanitize_string(value)
    if value is None or isinstance(value, (bool, int, float)):
        return value
    return _sanitize_string(str(value))


def operation_logger(event: str, **fields: object) -> None:
    if not event.strip():
        raise ValueError("event must not be empty")
    payload: dict[str, Any] = {
        "event": _sanitize_string(event),
        "timestamp": datetime.now(UTC).isoformat(),
    }
    payload.update({key: _sanitize(value, key) for key, value in fields.items()})
    logger = logging.getLogger("pir.operations")
    logger.disabled = False
    logger.info(json.dumps(payload, sort_keys=True, separators=(",", ":")))
