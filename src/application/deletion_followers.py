"""What another tier holds on an architecture entity that is about to be deleted.

The deletion refuses what would leave the *repository* inconsistent — relations into the entity, the
diagrams that draw it — and warns about what sits beside the model and names it one-way, as documents
do. Another tier may name it one-way too, and the write path must not reach into it, for the reasons
`rename_followers` gives: the confidential assurance store is separately keyed, gated on being unlocked,
and references architecture by design (ADR@1783406789).

So a follower registers itself and the deletion asks. A follower answers in words the author sees, and
changes nothing: what to do about a reference to an element that is going away is the author's decision
— move it to the element that replaces this one, or let it go with a retired element — and a tier that
removed its references silently would have made it for them. One that cannot answer — a locked store,
an absent capability — says nothing and the deletion proceeds. Registration is process-local and
idempotent, as for renames.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass

#: A follower answers with notes for the author: what it holds on the entity, or nothing.
DeletionFollower = Callable[["EntityDeletion"], tuple[str, ...]]

_FOLLOWERS: list[DeletionFollower] = []


@dataclass(frozen=True)
class EntityDeletion:
    """An architecture entity a deletion is about to remove, or under a dry run would."""

    artifact_id: str


def register_deletion_follower(follower: DeletionFollower) -> None:
    """Register *follower*, once. Called by the composition root that owns the following tier."""
    if follower not in _FOLLOWERS:
        _FOLLOWERS.append(follower)


def registered_deletion_followers() -> tuple[DeletionFollower, ...]:
    return tuple(_FOLLOWERS)


def collect_follower_notes(
    followers: Iterable[DeletionFollower], deletion: EntityDeletion
) -> tuple[str, ...]:
    """Ask each of *followers*, and collect their notes.

    A follower that raises does not fail the deletion: what another tier holds is a report, and a tier
    that could not give one is no reason to refuse a legitimate write. The note says the report is
    missing rather than the failure being silent.
    """
    notes: list[str] = []
    for follower in followers:
        try:
            notes.extend(follower(deletion))
        except Exception as exc:  # noqa: BLE001 - a report that could not be made; say so, never re-raise
            notes.append(f"A deletion follower failed, so what it holds on this entity is not reported: {exc}")
    return tuple(notes)


def announce_deletion(deletion: EntityDeletion) -> tuple[str, ...]:
    """Ask every registered follower about *deletion*, and collect their notes."""
    return collect_follower_notes(registered_deletion_followers(), deletion)
