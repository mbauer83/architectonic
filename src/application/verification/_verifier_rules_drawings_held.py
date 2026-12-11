"""W390 — a diagram that states a drawing of an entity it does not hold.

A diagram drawn from the model states things of the drawings of its entities: a further drawing of one, and
a label and an icon per drawing. An entity that leaves the diagram takes these with it, whichever way it
leaves (`diagram_recorded_entities.without_the_drawings_of`). A file can still state one — written before
every way of leaving took them, edited by hand, or merged — and nothing is drawn for it, so it is a
warning: the diagram reads as before, and goes on naming an entity it has stopped drawing.
"""

from __future__ import annotations

from collections.abc import Mapping

from src.application.diagram_occurrences import stated_of_entities_not_held
from src.application.modeling.binding_normalize import restore_diagram_shorthand
from src.application.verification.artifact_verifier_types import Issue, Severity, VerificationResult

_CALLED = {"occurrence": "a further drawing", "display_labels": "a label for", "display_icons": "an icon for"}


def check_drawings_are_of_entities_held(fm: Mapping[str, object], result: VerificationResult, loc: str) -> None:
    """W390 for what the diagram states of the drawings of an entity that is not in its ``entity-ids-used``."""
    statements = fm.get("diagram-entities")
    if not isinstance(statements, Mapping):
        return
    recorded = fm.get("entity-ids-used")
    held = [str(one) for one in recorded] if isinstance(recorded, list) else []
    restored = restore_diagram_shorthand(dict(statements), fm.get("bindings")) or statements
    stated = stated_of_entities_not_held(restored, held)
    if not stated:
        return
    named = "; ".join(
        f"{_CALLED.get(key, key)} {', '.join(repr(instance) for instance in instances)}"
        for key, instances in stated.items()
    )
    result.issues.append(Issue(
        Severity.WARNING, "W390",
        f"The diagram states drawings of entities it does not hold, and draws nothing for them: {named}. Take "
        "them off diagram-entities, or add the entity to the diagram.",
        loc, details={"stated": stated},
    ))
