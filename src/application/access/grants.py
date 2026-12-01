"""A grant as the policy engine needs it: who holds which role on what, read from the identity store.

The identity store holds role assignments as rows; this is the same fact with its scope read. An assignment
whose end has passed is not a grant.
"""

from __future__ import annotations

from dataclasses import dataclass

from src.application.identity.ports import IdentityView
from src.application.identity.records import SYSTEM_ADMINISTRATOR, SubjectKind
from src.domain.identity.grant_scope import GrantScope


@dataclass(frozen=True, slots=True)
class Grant:
    subject_kind: SubjectKind
    subject_id: str
    role: str
    scope: GrantScope
    expires_at: int | None = None

    @property
    def link_id(self) -> str:
        """The id of the policy this grant links, as a decision names it."""
        return f"grant:{self.subject_kind}:{self.subject_id}:{self.role}:{self.scope.text}"


def assigned_grants(view: IdentityView, now: int) -> tuple[Grant, ...]:
    """Every role assignment that holds at `now`, those a detached engagement deactivated included. The
    system administrator role is not a template role: it is a group."""
    return tuple(
        Grant(row.subject_kind, row.subject_id, row.role, GrantScope.from_text(row.resource), row.expires_at)
        for row in view.assignments()
        if row.role != SYSTEM_ADMINISTRATOR and row.holds_at(now)
    )


def current_grants(view: IdentityView, now: int) -> tuple[Grant, ...]:
    """The role assignments that grant at `now`: a role on a detached engagement, or on a space of it, is
    deactivated until the engagement is attached again."""
    detached = view.detached_engagements()
    return tuple(grant for grant in assigned_grants(view, now) if grant.scope.engagement not in detached)
