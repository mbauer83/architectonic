"""A principal widening their own reach into the assurance store is announced to the system administrators.

Clearing oneself is allowed (owner, 2026-12-01), and every other system administrator is told who did it, to
which level and when, at their next login. There are three ways to come to hold a clearance by one's own act:
giving it to one's own account, giving it to a group one is in, and joining a group that already holds it. Each
is announced here, through the one notice kind, `self-clearance`; the actor, who knows, is not told.
"""

from __future__ import annotations

from datetime import UTC, datetime

from src.application.access.default_policies import CLEARANCE_ROLE_LEVELS
from src.application.access.grants import Grant, current_grants
from src.application.identity.ports import IdentityChange
from src.application.identity.system_administrators import groups_of
from src.domain.assurance.classification import TLP_ORDER
from src.domain.identity.principal import PrincipalId

SELF_CLEARANCE = "self-clearance"


def clearance_given(change: IdentityChange, grant: Grant, actor: PrincipalId, now: int) -> None:
    """Announce `grant` where it is a clearance given to the giver's own account, or to a group they are in."""
    level = CLEARANCE_ROLE_LEVELS.get(grant.role)
    if level is None:
        return
    if grant.subject_kind == "account" and grant.subject_id == actor:
        _announce(change, actor, level, "", now)
    elif grant.subject_kind == "group" and grant.subject_id in groups_of(change, actor, now):
        _announce(change, actor, level, f", through the group {_group_name(change, grant.subject_id)}", now)


def clearance_joined(change: IdentityChange, group_id: str, member: PrincipalId, actor: PrincipalId, now: int) -> None:
    """Announce `actor` adding themselves to `group_id` where the group holds a clearance: the most sensitive
    level it holds is the one they now read up to through it."""
    if member != actor:
        return
    levels = {
        CLEARANCE_ROLE_LEVELS[grant.role] for grant in current_grants(change, now)
        if grant.subject_kind == "group" and grant.subject_id == group_id and grant.role in CLEARANCE_ROLE_LEVELS
    }
    if levels:
        level = max(levels, key=TLP_ORDER.index)
        _announce(change, actor, level, f", by joining the group {_group_name(change, group_id)}", now)


def _group_name(change: IdentityChange, group_id: str) -> str:
    group = change.group(group_id)
    return group.name if group is not None else group_id


def _announce(change: IdentityChange, actor: PrincipalId, level: str, how: str, now: int) -> None:
    who = change.account(actor)
    named: str = actor
    if who is not None:
        both = who.display_name and who.login
        named = f"{who.display_name} ({who.login})" if both else who.display_name or who.login or actor
    when = datetime.fromtimestamp(now, UTC).strftime("%Y-%m-%d %H:%M UTC")
    change.add_notice(
        at=now, kind=SELF_CLEARANCE,
        detail=f"{named} gave themselves clearance to read the assurance store up to {level}{how}, on {when}.",
        seen_by=actor,
    )
