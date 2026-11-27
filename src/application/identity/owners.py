"""Who the system owners are, and the rule that there is always one.

A system owner is a usable account holding the `system-owner` role on the deployment, itself or through a
group it is a current member of. Under `auth.mode: required` a deployment that has an owner keeps one: a
change that would leave none is not made. The rule is checked on the state the change produced, inside the
transaction that made it, so two changes that each leave the other's owner in place cannot both commit.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import TypeVar

from src.application.identity.context import IdentityRefused
from src.application.identity.ports import IdentityChange, IdentityView
from src.application.identity.records import DEPLOYMENT, SYSTEM_OWNER, RoleAssignment
from src.domain.identity.principal import PrincipalId

_T = TypeVar("_T")


def owner_assignment(principal_id: PrincipalId, *, expires_at: int | None = None) -> RoleAssignment:
    return RoleAssignment("account", principal_id, SYSTEM_OWNER, DEPLOYMENT, expires_at)


def groups_of(view: IdentityView, principal_id: PrincipalId, now: int) -> frozenset[str]:
    """The groups the account is a current member of."""
    return frozenset(
        membership.group_id
        for membership in view.memberships_of(principal_id)
        if membership.expires_at is None or now < membership.expires_at
    )


def system_owners(view: IdentityView, now: int) -> frozenset[PrincipalId]:
    owning = [
        assignment for assignment in view.assignments()
        if assignment.role == SYSTEM_OWNER and assignment.resource == DEPLOYMENT and assignment.holds_at(now)
    ]
    direct = {PrincipalId(assignment.subject_id) for assignment in owning if assignment.subject_kind == "account"}
    through_groups = {
        membership.principal_id
        for assignment in owning if assignment.subject_kind == "group"
        for membership in view.members_of(assignment.subject_id)
        if membership.expires_at is None or now < membership.expires_at
    }
    return frozenset(
        principal_id for principal_id in direct | through_groups
        if (account := view.account(principal_id)) is not None and account.usable_at(now)
    )


def is_system_owner(view: IdentityView, principal_id: PrincipalId, now: int) -> bool:
    return principal_id in system_owners(view, now)


def keeping_an_owner(change: IdentityChange, now: int, apply: Callable[[], _T]) -> _T:
    """Run `apply` and refuse its result if it leaves a deployment that had an owner without one."""
    had_one = bool(system_owners(change, now))
    result = apply()
    if had_one and not system_owners(change, now):
        raise IdentityRefused(
            "last_system_owner",
            "This would leave the deployment without a system owner. Make another account an owner first.",
        )
    return result
