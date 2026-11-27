"""Who may change a group, and what a group is: the rules that keep membership from being a way around a grant.

A group is a subject of role assignments, so putting an account into a group gives it everything the group
holds. Changing a group's membership is therefore allowed only to someone who administers **every scope the
group holds a role on** — otherwise an admin of one engagement could add themself to a group that reaches
another. Two more rules follow from the same idea:

* a deployment group is managed by system owners, and an engagement's group is created by an admin of that
  engagement and holds roles only inside it (`roles.assign_role` refuses anything else);
* nobody changes their own membership of a deployment group.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from src.application.identity.accounts import MembershipRule, new_group_id
from src.application.identity.context import Identity, IdentityRefused
from src.application.identity.ports import IdentityView
from src.application.identity.records import Group, GroupScope
from src.domain.identity.grant_scope import DEPLOYMENT_SCOPE, GrantScope
from src.domain.identity.principal import PrincipalId

#: Whether the acting principal administers a scope, judged on the state of the store the caller holds —
#: the same view the change is made in, so the rule and the change are about one state.
Administers = Callable[[IdentityView, GrantScope], bool]


def scopes_of(view: IdentityView, group: Group) -> frozenset[GrantScope]:
    """Every scope the group reaches: where it belongs, and wherever it holds a role."""
    in_deployment = group.scope == "deployment" or group.engagement is None
    home = DEPLOYMENT_SCOPE if in_deployment else GrantScope(group.engagement)
    held = {
        GrantScope.from_text(assignment.resource)
        for assignment in view.assignments()
        if assignment.subject_kind == "group" and assignment.subject_id == group.id
    }
    return frozenset({home, *held})


def membership_rule(actor: PrincipalId, target: PrincipalId, administers: Administers) -> MembershipRule:
    """The rule a change of `target`'s membership by `actor` must pass."""

    def rule(view: IdentityView, group: Group) -> None:
        if group.scope == "deployment" and actor == target:
            raise IdentityRefused(
                "own_membership", "Nobody changes their own membership of a deployment group; another owner does.",
            )
        if not all(administers(view, scope) for scope in scopes_of(view, group)):
            raise IdentityRefused(
                "group_authority",
                "Changing who is in this group needs administration of everything the group holds a role on.",
            )

    return rule


def create_group_as(
    identity: Identity, *, name: str, scope: GroupScope, engagement: str | None, administers: Administers,
) -> Group:
    """Create a deployment group (system owners) or a group of `engagement` (its admins)."""
    if scope == "engagement" and engagement is None:
        raise IdentityRefused("group_scope", "A group of an engagement names the engagement.")
    home = DEPLOYMENT_SCOPE if scope == "deployment" else GrantScope(engagement)
    group = Group(
        id=new_group_id(), name=name.strip(), scope=scope, engagement=engagement if scope == "engagement" else None,
    )
    with identity.store.writing() as change:
        if not administers(change, home):
            raise IdentityRefused("group_authority", "A deployment group is created by a system owner.")
        change.insert_group(group)
    return group


@dataclass(frozen=True, slots=True)
class GroupListing:
    group: Group
    #: Current members, each with the end of the membership if it has one.
    members: tuple[tuple[PrincipalId, int | None], ...]
    #: The scopes it holds a role on, as text.
    holds_roles_on: tuple[str, ...]


def groups_visible_in(view: IdentityView, engagement: str | None, now: int) -> tuple[GroupListing, ...]:
    """The deployment's groups and those of `engagement`, by name."""
    listings = []
    for group in sorted(view.groups(), key=lambda group: (group.name, group.id)):
        if group.scope == "engagement" and group.engagement != engagement:
            continue
        listings.append(GroupListing(
            group=group,
            members=tuple(
                (membership.principal_id, membership.expires_at)
                for membership in view.members_of(group.id)
                if membership.expires_at is None or now < membership.expires_at
            ),
            holds_roles_on=tuple(sorted(
                assignment.resource for assignment in view.assignments()
                if assignment.subject_kind == "group" and assignment.subject_id == group.id
                and assignment.holds_at(now)
            )),
        ))
    return tuple(listings)
