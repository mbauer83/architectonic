"""The digest of what a promotion plan would do, and the refusal of an execution over a plan that changed.

Execution plans again from the selection, so what it carries out is the plan as it stands then, not the one
its caller read: an entity the enterprise came to hold meanwhile becomes a conflict, a relation starts or
stops going along, a conflict's enterprise side is edited. The plan read carries `plan_digest`, and an
execution that states it is refused where its own plan's digest differs — naming which parts changed, as a
diagram write over a stale revision is refused (`diagram_revision.DiagramChanged`), with the same conflict
answer on every surface. A caller that accepts the plan as it now stands says so (`accept_current_plan`).

A caller that states neither is carried out as before, as a write that sends no `base_revision` is, and the
answer warns that nothing was compared. The digest covers what the act writes, never its advice or warnings.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from src.application.change_sets.base import record_revision
from src.infrastructure.write.artifact_write.promote_leaving_relations import leaving_relation_rows
from src.infrastructure.write.artifact_write.promote_to_enterprise import PromotionPlan

#: Each part of what a plan would do, by what a refusal calls it, in the order the digest spells them.
_PARTS: tuple[tuple[str, Callable[[PromotionPlan], Any]], ...] = (
    ("the entities added", lambda plan: plan.entities_to_add),
    ("the documents, diagrams and icons added", lambda plan: {
        "documents": plan.documents_to_add, "diagrams": plan.diagrams_to_add, "icons": plan.icons_to_add,
        "icons_held_by_picture": plan.icons_held_by_picture,
    }),
    ("the relations going along", lambda plan: plan.connection_ids),
    ("the relations leaving and their outcomes", lambda plan: leaving_relation_rows(plan.leaving_relations)),
    ("the conflicts, what each is held as, and what a resolution replaces", lambda plan: {
        "entities": [
            {"engagement": one.engagement_id, "held_as": one.enterprise_id, "enterprise": one.enterprise_fields}
            for one in plan.conflicts
        ],
        "documents": [{"engagement": one.engagement_id, "held_as": one.enterprise_id} for one in plan.doc_conflicts],
        "diagrams": [
            {"engagement": one.engagement_id, "held_as": one.enterprise_id} for one in plan.diagram_conflicts
        ],
    }),
    ("the originals to replace", lambda plan: plan.originals_to_replace),
)
_SEPARATOR = "-"

#: The warning an execution that stated no digest is answered with.
NOT_COMPARED = (
    "No plan_digest was sent, so the plan carried out was not compared with one read; plan_digest in this "
    "answer is the plan that was."
)


def plan_digest(plan: PromotionPlan) -> str:
    """The digest of what `plan` would do, one revision per part (`_PARTS`)."""
    return _SEPARATOR.join(record_revision({"part": read(plan)}) for _, read in _PARTS)


class PromotionPlanChanged(ValueError):
    """An execution over a plan other than the one its caller read; nothing is written."""

    def __init__(self, *, read: str, current: str) -> None:
        self.current = current
        was, now = read.split(_SEPARATOR), current.split(_SEPARATOR)
        changed = [
            name for index, (name, _) in enumerate(_PARTS) if index >= len(was) or was[index] != now[index]
        ]
        super().__init__(
            f"The promotion plan changed since it was read: {', '.join(changed)}. Nothing was written. Read the "
            f"plan again — its plan_digest is now {current} — and promote over that, or state accept_current_plan."
        )


def hold_to_the_plan_read(plan: PromotionPlan, *, read: str | None, accept_current: bool) -> str | None:
    """Raise `PromotionPlanChanged` where `plan` is not the one its caller read (`read`), unless the caller
    accepts the plan as it now stands. Answers the warning for an execution that compared nothing, or None."""
    if accept_current:
        return None
    if read is None:
        return NOT_COMPARED
    if read != (current := plan_digest(plan)):
        raise PromotionPlanChanged(read=read, current=current)
    return None
