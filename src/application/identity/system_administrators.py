"""Who the system administrators are, and the rule that there is always one.

A system administrator is a usable account holding the `system-administrator` role on the deployment, itself
or through a
group it is a current member of. Under `auth.mode: required` a deployment that has one keeps one: a
change that would leave none is not made. The rule is checked on the state the change produced, inside the
transaction that made it, so two changes that each leave the other's administrator in place cannot both commit.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import TypeVar

from src.application.identity.context import IdentityRefused
from src.application.identity.ports import IdentityChange, IdentityView
from src.application.identity.records import DEPLOYMENT, SYSTEM_ADMINISTRATOR, RoleAssignment
from src.domain.identity.principal import PrincipalId

_T = TypeVar("_T")


def owner_assignment(principal_id: PrincipalId, *, expires_at: int | None = None) -> RoleAssignment:
    return RoleAssignment("account", principal_id, SYSTEM_ADMINISTRATOR, DEPLOYMENT, expires_at)


def groups_of(view: IdentityView, principal_id: PrincipalId, now: int) -> frozenset[str]:
    """The groups the account is a current member of."""
    return frozenset(
        membership.group_id
        for membership in view.memberships_of(principal_id)
        if membership.expires_at is None or now < membership.expires_at
    )


def system_administrators(view: IdentityView, now: int) -> frozenset[PrincipalId]:
    owning = [
        assignment for assignment in view.assignments()
        if assignment.role == SYSTEM_ADMINISTRATOR and assignment.resource == DEPLOYMENT and assignment.holds_at(now)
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


def is_system_administrator(view: IdentityView, principal_id: PrincipalId, now: int) -> bool:
    return principal_id in system_administrators(view, now)


def keeping_an_owner(change: IdentityChange, now: int, apply: Callable[[], _T]) -> _T:
    """Run `apply` and refuse its result if it leaves a deployment that had a system administrator without one."""
    had_one = bool(system_administrators(change, now))
    result = apply()
    if had_one and not system_administrators(change, now):
        raise IdentityRefused(
            "last_system_administrator",
            "This would leave the deployment without a system administrator. Make another account one first.",
        )
    return result
