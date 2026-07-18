from hashlib import sha256

import pytest

from pir.knowledge.chunker import chunk_markdown


def test_chunk_markdown_preserves_heading_paths_and_source_order() -> None:
    chunks = chunk_markdown("# A\n\none\n\n## B\n\ntwo", max_chars=20)

    assert [(chunk.ordinal, chunk.heading_path) for chunk in chunks] == [
        (0, "A"),
        (1, "A > B"),
    ]
    assert [chunk.content for chunk in chunks] == ["one", "two"]


def test_chunk_markdown_splits_long_unicode_content_without_breaking_code_points() -> None:
    content = "中文" * 7

    chunks = chunk_markdown(content, max_chars=5)

    assert [len(chunk.content) for chunk in chunks] == [5, 5, 4]
    assert "".join(chunk.content for chunk in chunks) == content
    assert all(chunk.content.encode("utf-8").decode("utf-8") == chunk.content for chunk in chunks)
    assert chunks[0].content_hash == sha256(chunks[0].content.encode("utf-8")).hexdigest()


def test_chunk_markdown_ignores_blank_sections_and_requires_positive_max_chars() -> None:
    assert chunk_markdown("# Empty\n\n## Also empty\n\n") == []

    with pytest.raises(ValueError, match="max_chars"):
        chunk_markdown("content", max_chars=0)
