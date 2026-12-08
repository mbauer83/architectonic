"""A principal's facts, read from the identity store in one snapshot.

Ownership, memberships, the role assignments held directly and through groups, and the store's epoch and
generation all come from the one view the caller holds, so a decision — and a scope mask computed from it —
is about one state of the store and names which.
"""

from __future__ import annotations

from src.application.access.authorization import PrincipalFacts
from src.application.access.default_policies import (
    ASSURANCE_WRITER,
    CLEARANCE_LEVELS,
    ENTERPRISE_MAINTAINER,
    clearance_role,
)
from src.application.access.grants import Grant, current_grants
from src.application.identity.ports import IdentityView
from src.application.identity.records import SYSTEM_ADMINISTRATOR
from src.application.identity.system_administrators import is_system_administrator
from src.domain.identity.grant_scope import GrantScope
from src.domain.identity.principal import PrincipalId


def implicit_facts(principal_id: PrincipalId) -> PrincipalFacts:
    """The facts of a principal that carries no credential — the local user of a single-user installation,
    the server's own work. It administers the deployment, and it holds the roles that reach the reserved
    resources, which no system administrator reaches without a grant: the top clearance, writing the assurance
    store, and reviewing what engagements propose to the enterprise repository. That is what such an
    installation has always done — its one user is the only one who could review — and the server's own work
    reads what it maintains."""
    held = (clearance_role(CLEARANCE_LEVELS[-1]), ASSURANCE_WRITER, ENTERPRISE_MAINTAINER)
    return PrincipalFacts(
        system_administrator=True,
        grants=tuple(Grant("account", str(principal_id), role, GrantScope()) for role in held),
    )


def facts_at(view: IdentityView, principal_id: PrincipalId, now: int) -> PrincipalFacts:
    """What `view` says about the principal at `now`, and until when that stays true without a write."""
    meta = view.meta()
    account = view.account(principal_id)
    memberships = [
        membership for membership in view.memberships_of(principal_id)
        if membership.expires_at is None or now < membership.expires_at
    ]
    groups = frozenset(membership.group_id for membership in memberships)
    held_by = {("account", str(principal_id)), *(("group", group) for group in groups)}
    grants = tuple(
        grant for grant in current_grants(view, now) if (grant.subject_kind, grant.subject_id) in held_by
    )
    owning = [
        assignment for assignment in view.assignments()
        if assignment.role == SYSTEM_ADMINISTRATOR and assignment.holds_at(now)
        and (assignment.subject_kind, assignment.subject_id) in held_by
    ]
    ends = [
        end for end in (
            account.expires_at if account is not None else None,
            *(membership.expires_at for membership in memberships),
            *(grant.expires_at for grant in grants),
            *(assignment.expires_at for assignment in owning),
        )
        if end is not None
    ]
    return PrincipalFacts(
        system_administrator=is_system_administrator(view, principal_id, now),
        groups=groups,
        grants=grants,
        epoch=meta.epoch,
        generation=meta.generation,
        valid_until=min(ends, default=None),
    )
