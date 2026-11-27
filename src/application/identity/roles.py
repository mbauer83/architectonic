"""Role assignments: who holds reader, writer or admin on what, and everything one principal holds.

An assignment is data in the identity store, with history, never a file in a repository: whoever can push
to an engagement repository must not thereby be able to grant access to it. Taking one away is journaled
like every other narrowing, and so is giving it back.

An assignment and an account may carry an end. Nothing has to happen for it to take effect: an assignment
past its end is simply not a grant any more.
"""

from __future__ import annotations

from dataclasses import dataclass

from src.application.access.default_policies import ROLES
from src.application.access.grants import Grant, current_grants
from src.application.identity.accounts import record
from src.application.identity.context import Identity, IdentityRefused
from src.application.identity.owners import groups_of, is_system_owner
from src.application.identity.ports import IdentityView
from src.application.identity.records import RoleAssignment, SubjectKind, TokenRecord
from src.domain.identity.principal import PrincipalId


def _assignment(grant: Grant) -> RoleAssignment:
    return RoleAssignment(grant.subject_kind, grant.subject_id, grant.role, grant.scope.text, grant.expires_at)


def _subject(grant: Grant) -> dict[str, str]:
    return {
        "subject_kind": grant.subject_kind, "subject_id": grant.subject_id, "role": grant.role,
        "resource": grant.scope.text,
    }


def _known(view: IdentityView, kind: SubjectKind, subject_id: str) -> bool:
    if kind == "group":
        return view.group(subject_id) is not None
    account = view.account(PrincipalId(subject_id))
    return account is not None and account.state != "purged"


def assign_role(identity: Identity, grant: Grant, *, actor: str, now: int) -> None:
    """Give the subject the role on the scope, or change when that ends."""
    if grant.role not in ROLES:
        raise IdentityRefused("unknown_role", f"There is no role {grant.role!r}; the roles are {', '.join(ROLES)}.")
    with identity.store.writing() as change:
        if not _known(change, grant.subject_kind, grant.subject_id):
            raise IdentityRefused("unknown_account", "There is no such account or group.")
        if grant.subject_kind == "group" and not _grantable(change, grant):
            raise IdentityRefused(
                "group_scope", "A group of one engagement is granted roles only inside that engagement.",
            )
        change.put_assignment(_assignment(grant), actor=actor, at=now)
        record(identity, change, now, "assignment-added", _subject(grant))


def _grantable(view: IdentityView, grant: Grant) -> bool:
    """Whether the group may hold a grant on this scope: an engagement's group, only inside that engagement."""
    group = view.group(grant.subject_id)
    return group is not None and (group.engagement is None or grant.scope.engagement == group.engagement)


def remove_role(identity: Identity, grant: Grant, *, actor: str, now: int) -> bool:
    """Take the role away. False where the subject did not hold it."""
    with identity.store.writing() as change:
        removed = change.remove_assignment(_assignment(grant), actor=actor, at=now)
        if removed:
            record(identity, change, now, "assignment-removed", _subject(grant))
    return removed


@dataclass(frozen=True, slots=True)
class HeldGrants:
    """Everything through which one principal reaches anything, in one answer."""

    system_owner: bool
    #: Roles the account holds itself, and roles it holds through a group, each with the group's id.
    direct: tuple[Grant, ...]
    through_groups: tuple[Grant, ...]
    groups: tuple[str, ...]
    #: The account's tokens that still work, each a way to act as it within the token's own scope.
    tokens: tuple[TokenRecord, ...]


def grants_held_by(view: IdentityView, principal_id: PrincipalId, now: int) -> HeldGrants:
    groups = groups_of(view, principal_id, now)
    held = current_grants(view, now)
    return HeldGrants(
        system_owner=is_system_owner(view, principal_id, now),
        direct=tuple(grant for grant in held if grant.subject_kind == "account" and grant.subject_id == principal_id),
        through_groups=tuple(grant for grant in held if grant.subject_kind == "group" and grant.subject_id in groups),
        groups=tuple(sorted(groups)),
        tokens=tuple(token for token in view.tokens_of(principal_id) if token.usable_at(now)),
    )
