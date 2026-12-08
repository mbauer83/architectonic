"""W388 — a box the diagram states that holds nothing; and which boxes those are, which a write leaves out.

A saved diagram holds no empty box: every write that states groupings leaves out those nothing settles in, and
says which (`_empty_boxes`). Nothing is drawn for one either, as nothing has been for a grouping nothing
settles in. A file can still hold one — written before this rule, or edited by hand — and the verifier names it
as a warning, because nothing about it stops the diagram being read.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping

from src.application.modeling.diagram_identities import drawn_instances
from src.application.verification._verifier_rules_layout import drawing_traits
from src.application.verification.artifact_verifier_registry import ArtifactRegistry
from src.application.verification.artifact_verifier_types import Issue, Severity, VerificationResult
from src.domain.artifact_id import canonical_entity_key
from src.domain.diagrams.authored_groupings import check_groupings
from src.domain.diagrams.grouping_membership import place_in_groupings


def boxes_holding_nothing(
    fm: Mapping[str, object], registry: ArtifactRegistry, *, domain_of_type: Callable[[str], str],
) -> list[Mapping[str, object]]:
    """Every grouping *fm* states, at any depth, that nothing settles in: the declarations, in document order.
    Empty where its groupings are not sound (E373 says what is wrong with them)."""
    groupings = fm.get("authored-groupings")
    if not isinstance(groupings, list) or not groupings or check_groupings(groupings):
        return []
    stated = fm.get("entity-ids-used")
    entity_ids = [str(one) for one in stated] if isinstance(stated, list) else []
    instances = drawn_instances(entity_ids, fm.get("diagram-entities"), fm.get("bindings"))
    held = set(instances)
    placement = place_in_groupings(
        groupings, drawings=sorted(instances),
        named=lambda name: key if (key := canonical_entity_key(name)) in held else None,
        traits=drawing_traits(fm, registry, domain_of_type),
    )
    return [placed.declaration for placed in placement.every_grouping() if placed.is_empty()]


def check_boxes_hold_something(
    fm: Mapping[str, object], registry: ArtifactRegistry, result: VerificationResult, loc: str, *,
    domain_of_type: Callable[[str], str],
) -> None:
    """W388 for every grouping the diagram states that holds nothing: content from before a write left such a
    box out (a write never stores one), or a hand edit."""
    empty = [str(one.get("label", "")) for one in boxes_holding_nothing(fm, registry, domain_of_type=domain_of_type)]
    if empty:
        result.issues.append(Issue(
            Severity.WARNING, "W388",
            "These boxes hold nothing, so nothing is drawn for them: "
            f"{', '.join(f'“{label}”' for label in empty)}. Delete a box from its menu, add an element it takes, "
            "or check the switch that draws boxes of its kind automatically.",
            loc, details={"boxes": empty},
        ))
