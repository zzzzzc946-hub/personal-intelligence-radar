import re
from dataclasses import dataclass
from hashlib import sha256

HEADING_RE = re.compile(r"^(#{1,6})[ \t]+(.+?)\s*$")


@dataclass(frozen=True, slots=True)
class ChunkDraft:
    ordinal: int
    heading_path: str
    content: str
    content_hash: str


def _split_content(content: str, max_chars: int) -> list[str]:
    remaining = content.strip()
    parts: list[str] = []
    while len(remaining) > max_chars:
        split_at = max(
            remaining.rfind("\n", 0, max_chars + 1),
            remaining.rfind(" ", 0, max_chars + 1),
        )
        if split_at <= 0:
            split_at = max_chars
        part = remaining[:split_at].rstrip()
        if not part:
            split_at = max_chars
            part = remaining[:split_at]
        parts.append(part)
        remaining = remaining[split_at:].lstrip()
    if remaining:
        parts.append(remaining)
    return parts


def chunk_markdown(markdown: str, max_chars: int = 1200) -> list[ChunkDraft]:
    if max_chars < 1:
        raise ValueError("max_chars must be positive")

    heading_levels: list[str] = []
    pending_lines: list[str] = []
    drafts: list[ChunkDraft] = []

    def flush_pending() -> None:
        if not pending_lines:
            return
        content = "\n".join(pending_lines).strip()
        pending_lines.clear()
        if not content:
            return
        heading_path = " > ".join(heading_levels)
        for part in _split_content(content, max_chars):
            drafts.append(
                ChunkDraft(
                    ordinal=len(drafts),
                    heading_path=heading_path,
                    content=part,
                    content_hash=sha256(part.encode("utf-8")).hexdigest(),
                )
            )

    for line in markdown.splitlines():
        match = HEADING_RE.match(line)
        if match:
            flush_pending()
            level = len(match.group(1))
            heading_levels = heading_levels[: level - 1]
            heading_levels.append(match.group(2).strip())
            continue
        if line.strip():
            pending_lines.append(line.strip())

    flush_pending()
    return drafts
