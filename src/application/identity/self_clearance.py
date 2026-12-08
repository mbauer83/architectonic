"""A principal giving themselves a role that reaches a reserved resource is announced to the system administrators.

The reserved resources are those being a system administrator does not reach (`default_policies`): the
assurance store, reached by a clearance, and the enterprise review, reached by `enterprise-maintainer`. An
administrator may give themselves either (owner, 2026-12-01 for a clearance, 2026-12-08 for the review), and
every other system administrator is told who did it, what it reaches and when, at their next login. There are
three ways to come to hold such a role by one's own act: giving it to one's own account, giving it to a group
one is in, and joining a group that already holds it. Each is announced here, through the one notice kind,
`self-clearance`; the actor, who knows, is not told.
"""

from __future__ import annotations

from datetime import UTC, datetime

from src.application.access.default_policies import CLEARANCE_ROLE_LEVELS, ENTERPRISE_MAINTAINER
from src.application.access.grants import Grant, current_grants
from src.application.identity.ports import IdentityChange
from src.application.identity.system_administrators import groups_of
from src.domain.assurance.classification import TLP_ORDER
from src.domain.identity.principal import PrincipalId

SELF_CLEARANCE = "self-clearance"

#: What holding `enterprise-maintainer` reaches, as the notice names it.
_REVIEW_REACH = (
    f"the role {ENTERPRISE_MAINTAINER}, which accepts and rejects what engagements propose to the enterprise "
    "repository"
)


def reserved_role_given(change: IdentityChange, grant: Grant, actor: PrincipalId, now: int) -> None:
    """Announce `grant` where it reaches a reserved resource and is given to the giver's own account, or to a
    group they are in."""
    reach = _reach_of(grant.role)
    if reach is None:
        return
    if grant.subject_kind == "account" and grant.subject_id == actor:
        _announce(change, actor, reach, "", now)
    elif grant.subject_kind == "group" and grant.subject_id in groups_of(change, actor, now):
        _announce(change, actor, reach, f", through the group {_group_name(change, grant.subject_id)}", now)


def reserved_role_joined(
    change: IdentityChange, group_id: str, member: PrincipalId, actor: PrincipalId, now: int,
) -> None:
    """Announce `actor` adding themselves to `group_id` where the group holds a role that reaches a reserved
    resource: for clearances, the most sensitive level it holds is the one they now read up to through it."""
    if member != actor:
        return
    held = {
        grant.role for grant in current_grants(change, now)
        if grant.subject_kind == "group" and grant.subject_id == group_id
    }
    levels = [CLEARANCE_ROLE_LEVELS[role] for role in held if role in CLEARANCE_ROLE_LEVELS]
    reaches = [
        *([_clearance_reach(max(levels, key=TLP_ORDER.index))] if levels else []),
        *([_REVIEW_REACH] if ENTERPRISE_MAINTAINER in held else []),
    ]
    how = f", by joining the group {_group_name(change, group_id)}"
    for reach in reaches:
        _announce(change, actor, reach, how, now)


def _reach_of(role: str) -> str | None:
    """What `role` reaches of the reserved resources, as the notice names it; None for every other role."""
    level = CLEARANCE_ROLE_LEVELS.get(role)
    if level is not None:
        return _clearance_reach(level)
    return _REVIEW_REACH if role == ENTERPRISE_MAINTAINER else None


def _clearance_reach(level: str) -> str:
    return f"clearance to read the assurance store up to {level}"


def _group_name(change: IdentityChange, group_id: str) -> str:
    group = change.group(group_id)
    return group.name if group is not None else group_id


def _announce(change: IdentityChange, actor: PrincipalId, reach: str, how: str, now: int) -> None:
    who = change.account(actor)
    named: str = actor
    if who is not None:
        both = who.display_name and who.login
        named = f"{who.display_name} ({who.login})" if both else who.display_name or who.login or actor
    when = datetime.fromtimestamp(now, UTC).strftime("%Y-%m-%d %H:%M UTC")
    change.add_notice(
        at=now, kind=SELF_CLEARANCE, detail=f"{named} gave themselves {reach}{how}, on {when}.", seen_by=actor,
    )
