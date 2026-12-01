"""Role assignments: who holds reader, writer or admin on what, and everything one principal holds.

An assignment is data in the identity store, with history, never a file in a repository: whoever can push
to an engagement repository must not thereby be able to grant access to it. Taking one away is journaled
like every other narrowing, and so is giving it back.

An assignment and an account may carry an end. Nothing has to happen for it to take effect: an assignment
past its end is simply not a grant any more.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime

from src.application.access.default_policies import CLEARANCE_ROLE_LEVELS, DEPLOYMENT_ONLY_ROLES, ROLES
from src.application.access.grants import Grant, current_grants
from src.application.identity.accounts import record
from src.application.identity.context import Identity, IdentityRefused
from src.application.identity.ports import IdentityChange, IdentityView
from src.application.identity.records import RoleAssignment, SubjectKind, TokenRecord
from src.application.identity.system_administrators import groups_of, is_system_administrator
from src.domain.identity.grant_scope import DEPLOYMENT_SCOPE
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


def assign_role(
    identity: Identity, grant: Grant, *, actor: str, now: int, roles: Sequence[str] = ROLES,
    rule: Callable[[IdentityView, Grant], None] | None = None,
) -> None:
    """Give the subject the role on the scope, or change when that ends.

    `roles` are the roles there are to give: the shipped ones, and those the deployment's policy text
    defines. Who may give a role where is the caller's to have decided; `rule`, where given, is what else
    the assignment must pass — for a group, that whoever gives it a role outside its own place also
    administers the place it belongs to (`groups.group_role_rule`)."""
    if grant.role not in roles:
        raise IdentityRefused("unknown_role", f"There is no role {grant.role!r}; the roles are {', '.join(roles)}.")
    if grant.role in DEPLOYMENT_ONLY_ROLES and grant.scope != DEPLOYMENT_SCOPE:
        raise IdentityRefused(
            "deployment_only_role",
            f"{grant.role} is given in every engagement at once, never on one engagement or space. Clearance "
            "reads the assurance store, which serves every engagement; which engagements' assurance work its "
            "holder reads comes from their ordinary roles on those engagements.",
        )
    with identity.store.writing() as change:
        if not _known(change, grant.subject_kind, grant.subject_id):
            raise IdentityRefused("unknown_account", "There is no such account or group.")
        if rule is not None:
            rule(change, grant)  # judged on the state the assignment is made to
        change.put_assignment(_assignment(grant), actor=actor, at=now)
        record(identity, change, now, "assignment-added", _subject(grant))
        _announce_self_clearance(change, grant, PrincipalId(actor), now)


def _announce_self_clearance(change: IdentityChange, grant: Grant, actor: PrincipalId, now: int) -> None:
    """A clearance given to the giver's own account, or to a group they are in, is allowed — and every other
    system administrator is told who cleared themselves, to which level and when (owner, 2026-12-01)."""
    level = CLEARANCE_ROLE_LEVELS.get(grant.role)
    if level is None:
        return
    if grant.subject_kind == "account" and grant.subject_id == actor:
        how = ""
    elif grant.subject_kind == "group" and grant.subject_id in groups_of(change, actor, now):
        group = change.group(grant.subject_id)
        how = f", through the group {group.name if group is not None else grant.subject_id}"
    else:
        return
    who = change.account(actor)
    named: str = actor
    if who is not None:
        both = who.display_name and who.login
        named = f"{who.display_name} ({who.login})" if both else who.display_name or who.login or actor
    when = datetime.fromtimestamp(now, UTC).strftime("%Y-%m-%d %H:%M UTC")
    change.add_notice(
        at=now, kind="self-clearance",
        detail=f"{named} gave themselves clearance to read the assurance store up to {level}{how}, on {when}.",
        seen_by=actor,
    )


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

    system_administrator: bool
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
        system_administrator=is_system_administrator(view, principal_id, now),
        direct=tuple(grant for grant in held if grant.subject_kind == "account" and grant.subject_id == principal_id),
        through_groups=tuple(grant for grant in held if grant.subject_kind == "group" and grant.subject_id in groups),
        groups=tuple(sorted(groups)),
        tokens=tuple(token for token in view.tokens_of(principal_id) if token.usable_at(now)),
    )
