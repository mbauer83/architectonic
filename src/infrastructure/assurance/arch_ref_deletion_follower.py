"""Saying which assurance references an architecture entity's deletion leaves dangling.

An assurance node's reference to an architecture element outlives the element: the store keeps it, and
every later verification reports it as dangling. Whoever deletes the element is the one who knows why —
it was merged into another, and the references belong on that one, or it was retired, and they do not
belong anywhere — so the deletion's answer names the nodes holding them and leaves the decision there.
Nothing is removed and the deletion is not refused.

Only the references the deleting principal may see are reported or counted, exactly as the dangling
check counts them (`arch_ref_resolver`): a reference names its node, and counting one on a withheld
node would say the node exists. A locked or absent store reports nothing.
"""

from __future__ import annotations

from src.application.assurance.exposure import Visible, exposure_policy_of
from src.application.deletion_followers import EntityDeletion, register_deletion_follower
from src.domain.artifact_id import canonical_entity_key


def report_assurance_references(deletion: EntityDeletion) -> tuple[str, ...]:
    """The assurance references to the entity, on nodes the current principal may see, as one note."""
    from src.infrastructure.mcp.assurance_mcp.context import AssuranceContext  # noqa: PLC0415

    try:
        ctx = AssuranceContext()
        store = ctx.store
    except Exception:  # noqa: BLE001 - no confidential tier configured for this workspace
        return ()
    if not store.is_unlocked():
        return ()
    element = canonical_entity_key(deletion.artifact_id)
    policy = exposure_policy_of(ctx)
    holders = sorted({
        node_id
        for ref in store.list_arch_refs()
        if canonical_entity_key(str(ref.get("arch_artifact_id") or "")) == element
        and isinstance(policy.apply_node(store.get_node(node_id := str(ref["assurance_node_id"]))), Visible)
    })
    if not holders:
        return ()
    nodes_reference = "node references" if len(holders) == 1 else "nodes reference"
    return (
        f"{len(holders)} assurance {nodes_reference} this entity and will be left pointing at an element "
        f"that no longer exists: {', '.join(holders)}. Re-target the references to the element that "
        "replaces it, or remove them.",
    )


register_deletion_follower(report_assurance_references)
