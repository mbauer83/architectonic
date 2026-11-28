"""Spaces: named parts of the deployment's content that roles are given on.

A space is deployment data. System administrators make them and say what each holds — content groups of
engagements, or whole engagements — and no repository carries anything about them: an engagement's
content is filed in its groups as before, and which space a group is in is said here.

A content group is in one space at most. Content in no space — a group nobody placed, and whatever is
filed in no group — is reached by a role on the engagement and by nothing narrower.
"""

from __future__ import annotations

import re
import secrets
from collections.abc import Iterable, Mapping

from src.application.access.grants import current_grants
from src.application.identity.context import Identity, IdentityRefused
from src.application.identity.ports import IdentityView
from src.application.identity.records import Space, SpaceMember
from src.application.identity.recovery import record
from src.domain.clock import epoch_seconds

#: What a space may be called: it is named in role assignments, policies and addresses.
_NAME = re.compile(r"[a-z0-9][a-z0-9._-]{0,62}")
#: The kinds of artifact a content group files, as a member names them; relations are filed with entities.
MEMBER_KINDS = ("entity", "diagram", "document")
#: The kinds a member of each kind makes readable.
_KINDS_FILED = {"entity": ("entity", "connection"), "diagram": ("diagram",), "document": ("document",)}
#: A space's content of one kind in one engagement: these groups, or None for every group there is.
Groups = frozenset[str] | None


def _named(name: str) -> str:
    stated = name.strip()
    if not _NAME.fullmatch(stated):
        raise IdentityRefused(
            "space_name", "A space is named in lower-case letters, digits, dots, dashes and underscores.",
        )
    return stated


def _checked(members: Iterable[SpaceMember]) -> tuple[SpaceMember, ...]:
    stated = tuple(sorted(set(members)))
    for member in stated:
        if not member.engagement or (not member.is_the_whole_engagement and member.kind not in MEMBER_KINDS):
            raise IdentityRefused("space_member", "A space holds content groups of an engagement, or an engagement.")
        if bool(member.kind) != bool(member.group):
            raise IdentityRefused("space_member", "A content group is named by its kind and its name together.")
    return stated


def create_space(
    identity: Identity, *, name: str, description: str = "", members: Iterable[SpaceMember] = (), actor: str,
) -> Space:
    """Make a space. Refused where one of that name exists, or a group it would hold is in another."""
    space = Space(f"spc_{secrets.token_hex(8)}", _named(name), description.strip())
    held = _checked(members)
    with identity.store.writing() as change:
        if change.space_by_name(space.name) is not None:
            raise IdentityRefused("space_exists", "There is a space of that name already.")
        _refuse_groups_held_elsewhere(change, space.id, held)
        change.insert_space(space)
        change.replace_space_members(space.id, held)
        record(identity, change, epoch_seconds(), "space-created", {"space": space.name, "by": actor})
    return space


def change_space(
    identity: Identity, space_id: str, *, name: str | None = None, description: str | None = None,
    members: Iterable[SpaceMember] | None = None, actor: str,
) -> Space:
    """Rename a space, describe it, or replace what it holds. A space that role assignments name keeps its
    name: they name it by name, and renaming it would silently move them to nothing."""
    with identity.store.writing() as change:
        space = _existing(change, space_id)
        renamed = _named(name) if name is not None else space.name
        if renamed != space.name:
            if change.space_by_name(renamed) is not None:
                raise IdentityRefused("space_exists", "There is a space of that name already.")
            _refuse_while_roles_name(change, space, "renamed")
        changed = Space(space.id, renamed, space.description if description is None else description.strip())
        change.replace_space(changed)
        if members is not None:
            held = _checked(members)
            _refuse_groups_held_elsewhere(change, space.id, held)
            change.replace_space_members(space.id, held)
        record(identity, change, epoch_seconds(), "space-changed", {"space": changed.name, "by": actor})
    return changed


def delete_space(identity: Identity, space_id: str, *, actor: str) -> None:
    """Remove a space and what it says it holds; the content stays where it is filed. Refused while a role
    is assigned on it."""
    with identity.store.writing() as change:
        space = _existing(change, space_id)
        _refuse_while_roles_name(change, space, "removed")
        change.delete_space(space.id)
        record(identity, change, epoch_seconds(), "space-removed", {"space": space.name, "by": actor})


def _existing(view: IdentityView, space_id: str) -> Space:
    space = view.space(space_id)
    if space is None:
        raise IdentityRefused("unknown_space", "There is no such space.")
    return space


def _refuse_while_roles_name(view: IdentityView, space: Space, what: str) -> None:
    if any(grant.scope.space == space.name for grant in current_grants(view, epoch_seconds())):
        raise IdentityRefused(
            "space_in_use", f"Roles are assigned on this space. Remove them before it is {what}.",
        )


def _refuse_groups_held_elsewhere(view: IdentityView, space_id: str, members: tuple[SpaceMember, ...]) -> None:
    mine = {space.name for space in view.spaces() if space.id == space_id}
    elsewhere = {member for name, member in view.space_content() if name not in mine}
    taken = sorted(member for member in members if not member.is_the_whole_engagement and member in elsewhere)
    if taken:
        named = ", ".join(f"{member.engagement}: {member.kind} group {member.group}" for member in taken)
        raise IdentityRefused("space_member_placed", f"Already in another space: {named}.")


def content_of(view: IdentityView, engagement: str | None) -> Mapping[str, Mapping[str, Groups]]:
    """What each space holds of `engagement`: space name → kind of artifact → its groups, or None for all
    of them where the space holds the engagement whole. Every space is named, holding nothing of this
    engagement where it holds none of it — a role may still be assigned on it."""
    held: dict[str, dict[str, Groups]] = {space.name: {} for space in view.spaces()}
    for name, member in view.space_content():
        if member.engagement != engagement:
            continue
        of_space = held[name]
        if member.is_the_whole_engagement:
            for kinds in _KINDS_FILED.values():
                for kind in kinds:
                    of_space[kind] = None
            continue
        for kind in _KINDS_FILED[member.kind]:
            already = of_space.get(kind, frozenset())
            of_space[kind] = None if already is None else already | {member.group}
    return held
