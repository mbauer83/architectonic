"""Tests for _promote_planning.py helper functions.

Covers: _entity_frontmatter error paths and _partition_selected GAR skipping.
"""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock

from src.infrastructure.write.artifact_write._promote_planning import (
    _entity_frontmatter,
    _partition_selected,
)

# ---------------------------------------------------------------------------
# _entity_frontmatter
# ---------------------------------------------------------------------------


class TestEntityFrontmatter:
    def test_returns_empty_when_file_not_found(self) -> None:
        registry = MagicMock()
        registry.find_file_by_id = lambda eid: None
        result = _entity_frontmatter(registry, "REQ@9.ZZZ.not-found")
        assert result == {}

    def test_returns_empty_on_parse_exception(self, tmp_path: Path) -> None:
        bad_file = tmp_path / "bad.md"
        bad_file.write_text("not valid frontmatter at all")
        registry = MagicMock()
        registry.find_file_by_id = lambda eid: bad_file
        result = _entity_frontmatter(registry, "REQ@1.A.any")
        assert result == {}

    def test_returns_frontmatter_for_valid_file(self, tmp_path: Path) -> None:
        good_file = tmp_path / "entity.md"
        good_file.write_text(
            "---\nartifact-id: REQ@1.A.a\nname: Test\nartifact-type: requirement\n"
            "version: 0.1.0\nstatus: draft\nlast-updated: '2026-01-01'\n---\nbody\n"
        )
        registry = MagicMock()
        registry.find_file_by_id = lambda eid: good_file
        result = _entity_frontmatter(registry, "REQ@1.A.a")
        assert "name" in result
        assert result["name"] == "Test"


# ---------------------------------------------------------------------------
# _partition_selected
# ---------------------------------------------------------------------------


class TestPartitionSelected:
    def test_already_enterprise_partitioned(self) -> None:
        already, candidates = _partition_selected(
            ["ENT@1.A.a"],
            enterprise_ids={"ENT@1.A.a"},
            gar_ids=set(),
            warnings=[],
        )
        assert "ENT@1.A.a" in already
        assert candidates == []

    def test_gar_skipped_with_warning(self) -> None:
        warnings: list[str] = []
        already, candidates = _partition_selected(
            ["GAR@1.A.a"],
            enterprise_ids=set(),
            gar_ids={"GAR@1.A.a"},
            warnings=warnings,
        )
        assert already == []
        assert candidates == []
        assert any("GAR@1.A.a" in w for w in warnings)

    def test_fresh_candidate_partitioned(self) -> None:
        already, candidates = _partition_selected(
            ["REQ@1.A.a"],
            enterprise_ids=set(),
            gar_ids=set(),
            warnings=[],
        )
        assert already == []
        assert "REQ@1.A.a" in candidates
