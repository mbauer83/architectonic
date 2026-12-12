"""The index and the write path read an `.outgoing.md`'s connections alike, and read back what the writer wrote.

The connections area opens at the `<!-- §connections -->` marker. A file without it — written by hand, or by
another tool — was read two ways: the index read every section in the file, the write path read none, so an
edit of one of its connections answered that the connection did not exist, and a rewrite of the file dropped
every connection the index still served. The round trip is stated over what the syntax permits (with and
without the marker, with text before it) rather than over what the writer emits today.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from src.application.artifacts.parsing import parse_outgoing_file as index_reading
from src.application.modeling.artifact_write_formatting import format_outgoing_markdown
from src.infrastructure.write.artifact_write.parse_existing import parse_outgoing_text

_FRONTMATTER = (
    "---\nsource-entity: APP@1.aaaaaa.source\nversion: 0.1.0\nstatus: draft\nlast-updated: '2026-12-12'\n---\n"
)
_SECTIONS = (
    "### archimate-serving → APP@2.bbbbbb.target\n\nServes the target.\n\n"
    "### archimate-flow [1] → [0..1] APP@3.cccccc.other\n\nFlows.\n"
)

PERMITTED = {
    "with the marker": _FRONTMATTER + "\n<!-- §connections -->\n\n" + _SECTIONS,
    "without the marker": _FRONTMATTER + "\n" + _SECTIONS,
    "with a heading before the marker": _FRONTMATTER + "\n# Outgoing\n\n<!-- §connections -->\n\n" + _SECTIONS,
}


def _index_pairs(text: str, tmp_path: Path) -> list[tuple[str, str, str | None, str | None]]:
    path = tmp_path / "APP@1.aaaaaa.source.outgoing.md"
    path.write_text(text, encoding="utf-8")
    return [
        (r.conn_type, r.target, r.src_multiplicity or None, r.tgt_multiplicity or None) for r in index_reading(path)
    ]


def _absent_as_none(value: object) -> str | None:
    """Both readers state an absent multiplicity, one as `""` and one by leaving it out; that is not this test."""
    return str(value) if value else None


def _write_path_pairs(text: str) -> list[tuple[str, str, str | None, str | None]]:
    return [
        (str(c["connection_type"]), str(c["target_entity"]), _absent_as_none(c.get("src_multiplicity")),
         _absent_as_none(c.get("tgt_multiplicity")))
        for c in parse_outgoing_text(text).connections
    ]


@pytest.mark.parametrize("text", PERMITTED.values(), ids=PERMITTED.keys())
def test_the_index_and_the_write_path_read_the_same_connections(text: str, tmp_path: Path) -> None:
    index = _index_pairs(text, tmp_path)

    assert len(index) == 2
    assert _write_path_pairs(text) == index


@pytest.mark.parametrize("text", PERMITTED.values(), ids=PERMITTED.keys())
def test_what_the_write_path_writes_back_both_read_as_before(text: str, tmp_path: Path) -> None:
    parsed = parse_outgoing_text(text)
    written = format_outgoing_markdown(
        source_entity=str(parsed.frontmatter["source-entity"]),
        version=str(parsed.frontmatter["version"]),
        status=str(parsed.frontmatter["status"]),
        last_updated=str(parsed.frontmatter["last-updated"]),
        connections=parsed.connections,
    )

    before = _index_pairs(text, tmp_path)
    assert _index_pairs(written, tmp_path) == before
    assert _write_path_pairs(written) == before
