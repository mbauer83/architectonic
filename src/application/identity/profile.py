"""What an account is called and where it is written to: its display name and its e-mail address — and
the profile its holder reads: those, where the account comes from, when it ends, and its groups.

The name and the address are the provider's to say for an account that logs in through the identity
provider — they are taken from it again at every login — so neither is changed here for such an account:
a change would be shown and then silently undone.

The address is where a link that sets the account's password is sent. That makes changing it a way to
take the account, and it is an administrator's to change, never the holder's own through this.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Final

from src.application.identity.accounts import existing_account, refuse_an_address_of_another
from src.application.identity.context import Identity, IdentityRefused
from src.application.identity.ports import IdentityView
from src.application.identity.records import MembershipSource
from src.domain.identity.principal import PrincipalId

#: Passed for a field that is to stay as it is.
UNCHANGED: Final = object()

_NAME_LIMIT = 128
_ADDRESS_LIMIT = 254


def _name(stated: object) -> str | None:
    if stated is None:
        return None
    name = " ".join(str(stated).split())
    if not name or len(name) > _NAME_LIMIT:
        raise IdentityRefused("display_name_unacceptable", f"A name has between 1 and {_NAME_LIMIT} characters.")
    return name


def _address(stated: object) -> str | None:
    if stated is None:
        return None
    address = str(stated).strip()
    local, at, domain = address.partition("@")
    plain = address.isprintable() and not any(character.isspace() for character in address)
    if not (at and local and "." in domain and "@" not in domain and plain and len(address) <= _ADDRESS_LIMIT):
        raise IdentityRefused("email_unacceptable", "That is not an e-mail address.")
    return address


def change_profile(
    identity: Identity, principal_id: PrincipalId, *, display_name: object = UNCHANGED, email: object = UNCHANGED,
) -> None:
    """Change the account's display name, its e-mail address, or both; `None` removes one."""
    with identity.store.writing() as change:
        account = existing_account(change, principal_id)
        if account.state == "purged":
            raise IdentityRefused("unknown_account", "There is no such account.")
        if (provider := change.provider_of(principal_id)) is not None:
            raise IdentityRefused(
                "provider_account",
                f"This account logs in through the identity provider ({provider}), which says what it is "
                "called and where it is written to.",
            )
        changed = account
        if display_name is not UNCHANGED:
            changed = replace(changed, display_name=_name(display_name))
        if email is not UNCHANGED:
            changed = replace(changed, email=_address(email))
            refuse_an_address_of_another(change, changed.email, principal_id)
        if changed != account:
            change.replace_account(changed)


@dataclass(frozen=True, slots=True)
class GroupJoined:
    """A group the account is in now, and who put it there."""

    id: str
    name: str
    #: `provider`: the identity provider's groups claim put the account in it at its last login, and the
    #: next login may take it out again. `local`: an administrator of this deployment did.
    source: MembershipSource
    expires_at: int | None


@dataclass(frozen=True, slots=True)
class Profile:
    """What an account's holder is shown about their own account."""

    email: str | None
    #: The issuer of the identity provider the account logs in through; None for a local account.
    provider: str | None
    expires_at: int | None
    groups: tuple[GroupJoined, ...]


def profile_of(view: IdentityView, principal_id: PrincipalId, now: int) -> Profile | None:
    """The account's profile as `view` has it at `now`; None where there is no such account."""
    account = view.account(principal_id)
    if account is None:
        return None
    joined = (
        (membership, group) for membership in view.memberships_of(principal_id)
        if membership.holds_at(now) and (group := view.group(membership.group_id)) is not None
    )
    groups = sorted(
        (GroupJoined(group.id, group.name, membership.source, membership.expires_at) for membership, group in joined),
        key=lambda held: (held.name.casefold(), held.id),
    )
    return Profile(account.email, view.provider_of(principal_id), account.expires_at, tuple(groups))
