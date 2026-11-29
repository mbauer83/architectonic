"""Renaming a group and removing one.

A group is named in two places that do not follow a change of its name. The settings place accounts that
come through the identity provider in a local group **by its name** (`auth.oidc_group_mapping`): renamed,
the group would silently stop being entered, and the next group given the old name would be entered
instead by people nobody chose for it. And its roles are what its members hold: removed with roles on it,
every member would lose them in one step nobody was shown.

So a group the settings map the provider onto is neither renamed nor removed, and no group is renamed
*to* a name the settings map; and a group that holds a role is not removed until the roles are taken
away, each of which is a change of its own that is decided and recorded as one.
"""

from __future__ import annotations

from collections.abc import Collection

from src.application.identity.accounts import record
from src.application.identity.context import Identity, IdentityRefused
from src.application.identity.groups import Administers, home_of, where_it_belongs
from src.application.identity.ports import IdentityChange
from src.application.identity.records import Group
from src.application.identity.system_administrators import keeping_an_owner


def _changeable(change: IdentityChange, group_id: str, administers: Administers, mapped: Collection[str]) -> Group:
    group = change.group(group_id)
    if group is None:
        raise IdentityRefused("unknown_group", "There is no such group.")
    home = home_of(group)
    if not administers(change, home):
        raise IdentityRefused(
            "group_authority", f"This group belongs to {where_it_belongs(home)}; its administrators change it.",
        )
    if group.name in mapped:
        raise IdentityRefused(
            "group_mapped",
            "Accounts that log in through the identity provider are placed in this group by its name "
            "(auth.oidc_group_mapping). Change the setting first.",
        )
    return group


def rename_group_as(
    identity: Identity, group_id: str, name: str, *, administers: Administers, mapped: Collection[str],
) -> Group:
    """Give the group another name. `mapped` holds the names the settings map the identity provider onto."""
    wanted = name.strip()
    with identity.store.writing() as change:
        group = _changeable(change, group_id, administers, mapped)
        if not wanted:
            raise IdentityRefused("group_name", "A group has a name.")
        if wanted in mapped:
            raise IdentityRefused(
                "group_name",
                "Accounts that log in through the identity provider are placed in the group of that name "
                "(auth.oidc_group_mapping): a group is not renamed into it.",
            )
        taken = any(
            other.name == wanted and other.engagement == group.engagement and other.id != group.id
            for other in change.groups()
        )
        if taken:
            there = where_it_belongs(home_of(group))
            raise IdentityRefused("group_name", f"There is already a group {wanted!r} in {there}.")
        change.rename_group(group.id, wanted)
        return Group(group.id, wanted, group.scope, group.engagement)


def remove_group_as(  # noqa: PLR0913 - who asks, by what authority, and what the settings and the caller allow
    identity: Identity, group_id: str, *, administers: Administers, mapped: Collection[str], actor: str, now: int,
    with_its_roles: bool = False,
) -> None:
    """Remove a group and who is in it.

    One that holds a role is removed only `with_its_roles` — which the caller says having been shown what
    its members would lose. Every role and every membership that goes with it is written to the
    revocation journal as the removal it is, so that a store restored from before does not bring them
    back; and the removal is refused where it would leave the deployment without a system administrator.
    """
    with identity.store.writing() as change:
        group = _changeable(change, group_id, administers, mapped)
        of_the_group = [
            assignment for assignment in change.assignments()
            if assignment.subject_kind == "group" and assignment.subject_id == group.id
        ]
        holding = [assignment for assignment in of_the_group if assignment.holds_at(now)]
        if holding and not with_its_roles:
            raise IdentityRefused(
                "group_holds_roles",
                f"The group holds {len(holding)} role(s). Take them away first, or remove it with them having "
                "seen what its members would lose.",
            )

        def remove() -> None:
            for assignment in of_the_group:
                change.remove_assignment(assignment, actor=actor, at=now)
                record(identity, change, now, "assignment-removed", {
                    "subject_kind": "group", "subject_id": group.id, "role": assignment.role,
                    "resource": assignment.resource,
                })
            for membership in change.members_of(group.id):
                gone = {"group": group.id, "account": membership.principal_id}
                record(identity, change, now, "membership-removed", gone)
            change.delete_group(group.id)

        keeping_an_owner(change, now, remove)
