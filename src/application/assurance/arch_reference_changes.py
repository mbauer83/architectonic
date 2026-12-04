"""Removing an architecture reference, and moving references from one element to another.

Registering a reference (`mutations.register_arch_ref`) was the only change a reference could take: one
left the store with its node and in no other way. An element merged into another and then deleted kept
its references for good — the rename follower respells an id whose stem is unchanged
(`arch_ref_identity`), and a merge gives the references a different element altogether.

Removal is the primitive. Re-targeting is removal and registration per node: the reference to the
surviving element is registered before the one to the replaced element is removed, so a node interrupted
between the two holds both and never neither, and running the move again completes it. Where the node
already holds the same kind of reference to the surviving element, only the removal is left to do.

Both are held to the writer's reach as every assurance write is (`write_clearance`): a node the writer
may not see is not there for them, and a reference is changed only from its node's own engagement.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import TYPE_CHECKING

from src.application.assurance import element_identity as identity
from src.application.assurance import write_clearance as clearance
from src.application.assurance.mutations import (
    MutationLocked,
    MutationNotFound,
    MutationOk,
    MutationRejected,
    MutationResult,
)
from src.domain.artifact_id import canonical_entity_key

if TYPE_CHECKING:
    from src.application.assurance.ports import AssuranceArchive, ConfidentialAssuranceStore
    from src.application.modeling.enterprise_reference import EntityLookup

#: A reference that moved to the surviving element, and one the node already held there.
MOVED = "moved"
ALREADY_HELD = "already-held"


def _names(ref: Mapping[str, object], element: str) -> bool:
    """Whether `ref` names `element`, under either spelling of its id."""
    return canonical_entity_key(str(ref.get("arch_artifact_id") or "")) == element


def remove_arch_ref(
    store: ConfidentialAssuranceStore,
    archive: AssuranceArchive,
    *,
    assurance_node_id: str,
    arch_artifact_id: str,
    ref_type: str,
) -> MutationResult:
    """Remove the node's `ref_type` reference to the artifact; a reference it does not hold is not found."""
    if not store.is_unlocked():
        return MutationLocked()
    node = store.get_node(assurance_node_id)
    if node is None or not clearance.within_reach(node):
        return MutationNotFound(assurance_node_id)
    if not clearance.referenced_from_its_engagement(node):
        return clearance.refused_across_engagements("assurance_node_id", assurance_node_id)
    element = canonical_entity_key(arch_artifact_id)
    held = next(
        (
            ref for ref in store.list_arch_refs(assurance_node_id=assurance_node_id)
            if str(ref.get("ref_type")) == ref_type and _names(ref, element)
        ),
        None,
    )
    if held is None:
        return MutationNotFound(arch_artifact_id)
    stored_id = str(held["arch_artifact_id"])
    store.remove_arch_ref(assurance_node_id, stored_id, ref_type)
    archive.append("REMOVE_ARCH_REF", node_id=assurance_node_id, payload={
        "arch_artifact_id": stored_id, "ref_type": ref_type,
    })
    return MutationOk(payload={
        "assurance_node_id": assurance_node_id,
        "arch_artifact_id": stored_id,
        "ref_type": ref_type,
        "status": "removed",
    })


def _target_refusal(to_arch_artifact_id: str, elements: EntityLookup | None) -> MutationRejected | None:
    """Why references cannot be moved to `to_arch_artifact_id`; None where they can."""
    if elements is None:
        return MutationRejected(field="to_arch_artifact_id", value=to_arch_artifact_id, message=(
            "No architecture model is loaded to look the target element up in, so references cannot be "
            "re-targeted here."
        ))
    if elements.get_entity(canonical_entity_key(to_arch_artifact_id)) is None:
        return MutationRejected(field="to_arch_artifact_id", value=to_arch_artifact_id, message=(
            f"{to_arch_artifact_id} is not an element of the architecture model. References are re-targeted "
            "to an element that exists."
        ))
    return None


def _moved(ref: Mapping[str, object], held_at_target: frozenset[tuple[str, str]]) -> dict[str, object]:
    """What becomes of `ref`: it moves, or its node already holds the same kind of reference to the target."""
    node_id, ref_type = str(ref["assurance_node_id"]), str(ref["ref_type"])
    return {
        "assurance_node_id": node_id,
        "ref_type": ref_type,
        "outcome": ALREADY_HELD if (node_id, ref_type) in held_at_target else MOVED,
    }


def _move(
    store: ConfidentialAssuranceStore,
    archive: AssuranceArchive,
    ref: Mapping[str, object],
    *,
    target: str,
    already_held: bool,
) -> None:
    node_id, stored_id, ref_type = str(ref["assurance_node_id"]), str(ref["arch_artifact_id"]), str(ref["ref_type"])
    if not already_held:
        store.register_arch_ref(node_id, target, ref_type)
        archive.append("ADD_ARCH_REF", node_id=node_id, payload={
            "arch_artifact_id": target, "ref_type": ref_type, "retargeted_from": stored_id,
        })
    store.remove_arch_ref(node_id, stored_id, ref_type)
    archive.append("REMOVE_ARCH_REF", node_id=node_id, payload={
        "arch_artifact_id": stored_id, "ref_type": ref_type, "retargeted_to": target,
    })


def retarget_arch_refs(
    store: ConfidentialAssuranceStore,
    archive: AssuranceArchive,
    *,
    from_arch_artifact_id: str,
    to_arch_artifact_id: str,
    dry_run: bool,
    elements: EntityLookup | None,
) -> MutationResult:
    """Move every reference the writer can change from one architecture element to another.

    The element moved from need not exist any more: a merge deletes it, and its references are what is
    left of it here. The element moved to must. A reference whose node lies above the writer's clearance
    stays, and the answer says so with `visibility_limited` and never with a name or a number.
    `dry_run` answers what would move and changes nothing.
    """
    if not store.is_unlocked():
        return MutationLocked()
    refused = _target_refusal(to_arch_artifact_id, elements)
    if refused is not None:
        return refused
    source = canonical_entity_key(from_arch_artifact_id)
    target = identity.element_key(to_arch_artifact_id, elements)
    if source == target:
        return MutationRejected(field="to_arch_artifact_id", value=to_arch_artifact_id, message=(
            "The references already name this element."
        ))
    refs = store.list_arch_refs()
    # A reference is of the engagement its node is recorded under, and names that engagement's
    # repository: one made from another engagement names another element, whatever its id reads.
    here = [
        (ref, node) for ref in refs if _names(ref, source)
        and (node := store.get_node(str(ref["assurance_node_id"]))) is not None
        and clearance.of_a_read_engagement(node) and clearance.referenced_from_its_engagement(node)
    ]
    movable = [ref for ref, node in here if clearance.within_reach(node)]
    held_at_target = frozenset(
        (str(ref["assurance_node_id"]), str(ref["ref_type"])) for ref in refs if _names(ref, target)
    )
    moved = [_moved(ref, held_at_target) for ref in movable]
    if not dry_run:
        for ref, outcome in zip(movable, moved, strict=True):
            _move(store, archive, ref, target=target, already_held=outcome["outcome"] == ALREADY_HELD)
    return MutationOk(payload={
        "from_arch_artifact_id": source,
        "to_arch_artifact_id": target,
        "dry_run": dry_run,
        "moved": moved,
        "moved_count": len(moved),
        "visibility_limited": len(movable) < len(here),
    })

