"""The scope-filtered id sets are read from the scope each record was indexed with (B155).

Every write asks them — "is this end an enterprise entity" — and they used to be recomputed after each
write by resolving the path of every record in the repository: on a tenfold self-model, adding one
relation took 119 ms instead of 17. The scope is fixed when a record is indexed, so the sets are now a
read of that stored scope. These tests hold both halves: the answer is the one the paths give, and a
write followed by the question resolves only the paths the write touched.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from src.domain.ontology_representation.artifact_types import RepoMount
from src.infrastructure.artifact_index.service import ArtifactIndex

from ._combined_fixtures import ENG_B, ENG_D, ENT_A, ENT_C, build_two_repo_fixture, write_entity


def _index(tmp_path: Path) -> tuple[ArtifactIndex, Path]:
    engagement, enterprise = build_two_repo_fixture(tmp_path)
    index = ArtifactIndex([
        RepoMount(root=engagement, scope="engagement", engagement_label="ENG"),
        RepoMount(root=enterprise, scope="enterprise", engagement_label="ENG"),
    ])
    index.refresh()
    return index, engagement


def test_each_scope_set_holds_the_records_whose_file_lies_in_that_scope(tmp_path: Path) -> None:
    index, _ = _index(tmp_path)
    try:
        assert {ENT_A, ENT_C} <= index.enterprise_entity_ids()
        assert {ENG_B, ENG_D} <= index.engagement_entity_ids()
        assert not index.enterprise_entity_ids() & index.engagement_entity_ids()
        for ids, scope in (
            (index.enterprise_entity_ids(), "enterprise"),
            (index.engagement_entity_ids(), "engagement"),
            (index.enterprise_connection_ids(), "enterprise"),
            (index.engagement_connection_ids(), "engagement"),
        ):
            records = [index.get_entity(i) or index.get_connection(i) for i in ids]
            assert all(r is not None and index.scope_for_path(r.path) == scope for r in records)
        assert "DIA@1.entDia.entDia" in index.enterprise_diagram_ids()
        assert "ADR@1.entDoc.entDoc" in index.enterprise_document_ids()
    finally:
        index.close()


def test_a_write_then_the_question_resolves_only_the_written_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    index, engagement = _index(tmp_path)
    try:
        index.engagement_entity_ids()
        added = "REQ@5.engE.engE"
        path = engagement / "model" / "motivation" / "requirement" / f"{added}.md"
        write_entity(path, added, "Engagement Epsilon")

        index.apply_file_changes([path])
        resolved: list[str] = []
        original = os.path.realpath

        def counting(p: str, *args: object, **kwargs: object) -> str:
            resolved.append(str(p))
            return original(p, *args, **kwargs)  # type: ignore[arg-type]

        monkeypatch.setattr(os.path, "realpath", counting)

        assert added in index.engagement_entity_ids()
        assert added not in index.enterprise_entity_ids()
        index.enterprise_connection_ids()
        assert resolved == [], "the scope sets resolved record paths instead of reading the indexed scope"
    finally:
        index.close()
