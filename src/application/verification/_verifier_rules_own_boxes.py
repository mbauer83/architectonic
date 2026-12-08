"""W388 — a box the diagram states that holds nothing.

A box is kept when what it held leaves it: an own layer or type box whose last member was removed, or whose
layer left the diagram. Nothing is drawn for it, as nothing has been for a grouping nothing settles in; the
author decides — delete it, refill it, or give its kind back to the renderer. A warning, because nothing
about it stops the diagram being read; it says which box, so it can be found.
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


def check_boxes_hold_something(
    fm: Mapping[str, object], registry: ArtifactRegistry, result: VerificationResult, loc: str, *,
    domain_of_type: Callable[[str], str],
) -> None:
    """W388 for every grouping the diagram states that holds nothing, at any depth."""
    groupings = fm.get("authored-groupings")
    if not isinstance(groupings, list) or not groupings or check_groupings(groupings):
        return  # E373 says what is wrong with groupings that are not sound
    stated = fm.get("entity-ids-used")
    entity_ids = [str(one) for one in stated] if isinstance(stated, list) else []
    instances = drawn_instances(entity_ids, fm.get("diagram-entities"), fm.get("bindings"))
    held = set(instances)
    placement = place_in_groupings(
        groupings, drawings=instances,
        named=lambda name: key if (key := canonical_entity_key(name)) in held else None,
        traits=drawing_traits(fm, registry, domain_of_type),
    )
    empty = [str(placed.declaration.get("label", "")) for placed in placement.every_grouping() if placed.is_empty()]
    if empty:
        result.issues.append(Issue(
            Severity.WARNING, "W388",
            "These boxes hold nothing, so nothing is drawn for them: "
            f"{', '.join(f'“{label}”' for label in empty)}. Delete a box from its menu, add an element it takes, "
            "or check the switch that draws boxes of its kind automatically.",
            loc, details={"boxes": empty},
        ))
