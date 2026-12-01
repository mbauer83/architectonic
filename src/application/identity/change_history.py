"""What was changed in who may do what, read back: the assignment history and the revocation journal as one.

Two records already exist and each knows something the other does not. The assignment history keeps every
role given or taken, with who did it, for ever. The revocation journal keeps everything else that gave or
took access — memberships, accounts disabled and enabled, tokens and client grants ended, password links,
restores — named by opaque ids only. It records roles too, without who; for those the history is read
instead, so each change appears once.

Each change has a place: a role's is the scope it was given on; a membership's is where its group belongs;
everything about an account, a token, a grant or the store as a whole is the deployment's. Who reads a
change is decided by that place (`ChangeRecord.place`), by the caller of this module.

Undoing a change is not done here: it is the inverse change, made — and authorized and recorded — as any
other change is.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from src.application.identity.context import Identity
from src.application.identity.groups import home_of
from src.application.identity.ports import IdentityView, JournalEntry
from src.application.identity.records import AssignmentChange
from src.domain.identity.grant_scope import DEPLOYMENT_SCOPE, GrantScope, GrantScopeInvalid

ROLE_GIVEN = "assignment-added"
ROLE_TAKEN = "assignment-removed"
_MEMBERSHIP_KINDS = frozenset({"membership-added", "membership-removed"})


@dataclass(frozen=True, slots=True)
class ChangeRecord:
    """One change, in the journal's vocabulary: `kind` is a journal kind, `subject` names what it is about."""

    id: str
    at: int
    kind: str
    #: Who made it, where that is recorded: an account id, or what did it (`system`, an OS user).
    by: str | None
    subject: Mapping[str, str]
    #: Where it happened, which decides who may read it; for a role, the scope it was given on.
    place: GrantScope
    #: The end a role was given with.
    expires_at: int | None = None
    #: The batch it was made in, shared by every change of one list made as one; None for one made alone.
    batch: str | None = None

    @property
    def is_a_role(self) -> bool:
        return self.kind in (ROLE_GIVEN, ROLE_TAKEN)


@dataclass(frozen=True, slots=True)
class ChangesAsked:
    """What narrows the history; nothing stated is all of it."""

    kind: str | None = None
    #: An id the change is about: an account, a group, a token or a grant.
    subject: str | None = None
    since: int | None = None
    until: int | None = None

    def admits(self, change: ChangeRecord) -> bool:
        return (
            (self.kind is None or change.kind == self.kind)
            and (self.subject is None or self.subject in change.subject.values())
            and (self.since is None or change.at >= self.since)
            and (self.until is None or change.at < self.until)
        )


def _scope(text: str) -> GrantScope:
    try:
        return GrantScope.from_text(text)
    except GrantScopeInvalid:
        return DEPLOYMENT_SCOPE


def _role_change(row: AssignmentChange, batches: Mapping[int, str]) -> ChangeRecord:
    assignment = row.assignment
    return ChangeRecord(
        id=f"assignment:{row.sequence}", at=row.at, kind=ROLE_GIVEN if row.change == "assigned" else ROLE_TAKEN,
        by=row.actor,
        subject={"subject_kind": assignment.subject_kind, "subject_id": assignment.subject_id, "role": assignment.role},
        place=_scope(assignment.resource), expires_at=assignment.expires_at if row.change == "assigned" else None,
        batch=batches.get(row.sequence),
    )


def _place_of(view: IdentityView, entry: JournalEntry) -> GrantScope:
    group = view.group(entry.subject.get("group", "")) if entry.kind in _MEMBERSHIP_KINDS else None
    return home_of(group) if group is not None else DEPLOYMENT_SCOPE


def _journalled(view: IdentityView, entry: JournalEntry) -> ChangeRecord:
    return ChangeRecord(
        id=f"journal:{entry.sequence}", at=entry.at, kind=entry.kind, by=entry.subject.get("by"),
        subject={key: value for key, value in entry.subject.items() if key not in ("batch", "by")},
        place=_place_of(view, entry),
        batch=entry.subject.get("batch"),
    )


def identity_changes(identity: Identity, asked: ChangesAsked) -> tuple[ChangeRecord, ...]:
    """Every change asked for, oldest first."""
    entries = identity.journal.entries()
    with identity.store.reading() as view:
        batches = view.assignment_batches()
        roles = [_role_change(row, batches) for row in view.assignment_history()]
        others = [_journalled(view, entry) for entry in entries if entry.kind not in (ROLE_GIVEN, ROLE_TAKEN)]
    return tuple(sorted(
        (change for change in (*roles, *others) if asked.admits(change)), key=lambda change: change.at,
    ))
