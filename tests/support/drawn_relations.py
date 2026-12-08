"""Relations some diagram draws, chosen from a repository by their shape: for B201's deletion tests."""

from __future__ import annotations

from typing import Any

import pytest

from src.application.verification.drawn_relations import diagram_body_is_reconcile_owned
from src.domain.artifact_id import stable_id
from src.infrastructure.app_bootstrap import process_runtime_catalogs
from src.infrastructure.write.artifact_write.parse_existing import parse_diagram_file


def hand_laid(diagram: Any) -> bool:
    return parse_diagram_file(diagram.path).frontmatter.get("manual-layout") is True


def reconciled(diagram: Any) -> bool:
    fm = parse_diagram_file(diagram.path).frontmatter
    return diagram_body_is_reconcile_owned(fm, process_runtime_catalogs().diagram_types) and not hand_laid(diagram)


def drawn_by(store: Any, connection: Any) -> list[Any]:
    return list(store.diagrams_referencing_artifact(connection.artifact_id))


def relation_drawn(store: Any, *, by_hand_laid: bool) -> Any:
    """A relation some diagram draws: one a hand-laid diagram draws, or one only reconciled diagrams draw."""
    def fits(connection: Any) -> bool:
        drawing = drawn_by(store, connection)
        if not drawing:
            return False
        return any(map(hand_laid, drawing)) if by_hand_laid else all(map(reconciled, drawing))

    found = sorted((c for c in store.list_connections() if fits(c)), key=lambda c: c.artifact_id)
    if not found:
        pytest.fail(f"the self-model has no relation as this test needs (hand-laid: {by_hand_laid})")
    return found[0]


def recorded_entities(diagram: Any) -> set[str]:
    return {stable_id(str(i)) for i in parse_diagram_file(diagram.path).frontmatter.get("entity-ids-used") or []}
