"""What a group is, and who may change it or give it a role.

A group is a set of accounts that roles are given to. **It belongs to one place** — the deployment, or one
engagement — and that place's administrators are the ones who say who is in it. Nobody else does, whatever
the group has come to hold.

Putting an account into a group gives it everything the group holds, so the other half of the rule is
about roles: **a group is given a role outside its own place only by someone who administers both** — the
place the role is on, and the place the group belongs to. The administrators of the first thereby accept
that the administrators of the second decide who holds it. Without that, an administrator of one
engagement could give their own group a role elsewhere, or have it given without anyone who answers for
the group agreeing.

One role is not open to that at all: system administrator is held by accounts and by groups of the
deployment, never by a group whose members an engagement's administrators choose.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from src.application.access.grants import Grant
from src.application.identity.accounts import MembershipRule, new_group_id
from src.application.identity.context import Identity, IdentityRefused
from src.application.identity.ports import IdentityView
from src.application.identity.records import SYSTEM_ADMINISTRATOR, Group, GroupScope
from src.domain.identity.grant_scope import DEPLOYMENT_SCOPE, GrantScope
from src.domain.identity.principal import PrincipalId

#: Whether the acting principal administers a scope, judged on the state of the store the caller holds —
#: the same view the change is made in, so the rule and the change are about one state.
Administers = Callable[[IdentityView, GrantScope], bool]


def home_of(group: Group) -> GrantScope:
    """The place a group belongs to: the deployment, or its engagement."""
    in_the_deployment = group.scope == "deployment" or group.engagement is None
    return DEPLOYMENT_SCOPE if in_the_deployment else GrantScope(group.engagement)


def where_it_belongs(scope: GrantScope) -> str:
    return "the deployment" if scope.engagement is None else f"the engagement {scope.engagement}"


def membership_rule(administers: Administers) -> MembershipRule:
    """The rule a change of a group's membership must pass: the caller administers where it belongs."""

    def rule(view: IdentityView, group: Group) -> None:
        home = home_of(group)
        if not administers(view, home):
            raise IdentityRefused(
                "group_authority",
                f"This group belongs to {where_it_belongs(home)}; its administrators say who is in it.",
            )

    return rule


#: Run inside the change that gives a role, before it is made: raises `IdentityRefused` to stop it.
RoleRule = Callable[[IdentityView, Grant], None]


def group_role_rule(administers: Administers) -> RoleRule:
    """The rule giving a role to a group must pass, beyond administering where the role is given."""

    def rule(view: IdentityView, grant: Grant) -> None:
        if grant.subject_kind != "group" or (group := view.group(grant.subject_id)) is None:
            return
        home = home_of(group)
        if grant.role == SYSTEM_ADMINISTRATOR and home != DEPLOYMENT_SCOPE:
            raise IdentityRefused(
                "group_authority",
                "System administrator is given to accounts and to groups of the deployment, not to a group "
                "whose members an engagement's administrators choose.",
            )
        if not grant.scope.within(home) and not administers(view, home):
            raise IdentityRefused(
                "group_authority",
                f"This group belongs to {where_it_belongs(home)}. Giving it a role elsewhere needs someone who "
                "administers both places, because its administrators decide who would then hold the role.",
            )

    return rule


def create_group_as(
    identity: Identity, *, name: str, scope: GroupScope, engagement: str | None, administers: Administers,
) -> Group:
    """Create a deployment group (system administrators) or a group of `engagement` (its admins)."""
    if scope == "engagement" and engagement is None:
        raise IdentityRefused("group_scope", "A group of an engagement names the engagement.")
    home = DEPLOYMENT_SCOPE if scope == "deployment" else GrantScope(engagement)
    group = Group(
        id=new_group_id(), name=name.strip(), scope=scope, engagement=engagement if scope == "engagement" else None,
    )
    with identity.store.writing() as change:
        if not administers(change, home):
            raise IdentityRefused("group_authority", "A deployment group is created by a system administrator.")
        change.insert_group(group)
    return group


@dataclass(frozen=True, slots=True)
class GroupListing:
    group: Group
    #: Current members, each with the end of the membership if it has one.
    members: tuple[tuple[PrincipalId, int | None], ...]
    #: The scopes it holds a role on, as text.
    holds_roles_on: tuple[str, ...]
    #: When the engagement it belongs to was detached, which deactivated it; None while it is active.
    deactivated_since: int | None = None


def groups_listed(view: IdentityView, now: int) -> tuple[GroupListing, ...]:
    """Every group, by name."""
    listings = []
    detached = view.engagements_detached_since()
    for group in sorted(view.groups(), key=lambda group: (group.name, group.id)):
        listings.append(GroupListing(
            group=group,
            deactivated_since=detached.get(group.engagement) if group.engagement is not None else None,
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
