"""A diagram's stored bindings changed by id: one restated, one taken away, and what its record then holds.

A binding has an id. Stated again under it, a binding is the stored one changed — appended beside it, the
two named one subject or one target twice and the write was refused as a duplicate (E404, E408), so
restating what was read could not be told from adding. Taken away, the entity it recorded leaves the
record where nothing else binds it. Both are said here once, for the edit that merges bindings, the patch
that sets and removes them, and the mode that detaches one.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from src.application.modeling.binding_normalize import bindings_of_drawn_elements
from src.domain.artifact_id import stable_id
from src.domain.diagrams.diagram_type_field import stated_diagram_type

from .coerce import mapping_entries
from .diagram_references import diagram_entities_are_authoritative


def _id(binding: Mapping[str, object]) -> str:
    return str(binding.get("id") or "")


def bindings_of_elements_kept(frontmatter: Mapping[str, object], restated_elements: object) -> list[dict[str, object]]:
    """The stored bindings, less those of an element a write that restates the elements took away (none where
    *restated_elements* is None): a binding of an element goes with it."""
    stored = mapping_entries(frontmatter.get("bindings"))
    return stored if restated_elements is None else bindings_of_drawn_elements(stored, restated_elements)


def bindings_restated(
    stored: Sequence[dict[str, object]], stated: Sequence[dict[str, object]],
) -> list[dict[str, object]]:
    """*stored* with each of *stated* laid over it: one whose id is stored takes that binding's place, any
    other follows the stored ones in the order stated."""
    restated = {_id(binding): binding for binding in stated if _id(binding)}
    held = {_id(binding) for binding in stored}
    return [
        *(restated.get(_id(binding), binding) for binding in stored),
        *(binding for binding in stated if not _id(binding) or _id(binding) not in held),
    ]


def bindings_without(
    stored: Sequence[dict[str, object]], binding_ids: Sequence[str],
) -> tuple[list[dict[str, object]], list[str]]:
    """*stored* less the bindings *binding_ids* name, and the ids among them no stored binding has."""
    held = {_id(binding) for binding in stored}
    taken = set(binding_ids)
    return [binding for binding in stored if _id(binding) not in taken], [one for one in binding_ids if one not in held]


def recorded_without_the_unbound(
    frontmatter: Mapping[str, object], before: Sequence[dict[str, object]], after: Sequence[dict[str, object]],
    verifier: object,
) -> list[str] | None:
    """`entity-ids-used` without the entities only a binding taken away recorded, or None to keep the list.

    Only for a type whose body is rendered from its elements: there the edit redraws the body from the
    remaining bindings and adds back every entity it still draws, so what is taken out here is exactly
    what no longer appears. A binding recorded its target when it was made; detached, the target stayed
    recorded on a diagram that no longer drew it, no sync took it out (a re-render respells the lists,
    it does not shrink them), and the entity could not be deleted because the diagram still named it.
    Elsewhere the body is the author's and decides, so the list is left as stored (None).
    """
    if not diagram_entities_are_authoritative(verifier, stated_diagram_type(frontmatter)):
        return None

    def targets(bindings: Sequence[dict[str, object]]) -> set[str]:
        return {
            stable_id(str(target["entity_id"]))
            for binding in bindings
            if isinstance(target := binding.get("target"), dict) and target.get("entity_id")
        }

    unbound = targets(before) - targets(after)
    recorded = frontmatter.get("entity-ids-used")
    if not unbound or not isinstance(recorded, list):
        return None
    return [str(item) for item in recorded if stable_id(str(item)) not in unbound]
