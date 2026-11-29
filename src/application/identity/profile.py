"""What an account is called and where it is written to: its display name and its e-mail address.

Both are the provider's to say for an account that logs in through the identity provider — they are
taken from it again at every login — so neither is changed here for such an account: a change would be
shown and then silently undone.

The address is where a link that sets the account's password is sent. That makes changing it a way to
take the account, and it is an administrator's to change, never the holder's own through this.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Final

from src.application.identity.accounts import existing_account
from src.application.identity.context import Identity, IdentityRefused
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
        if changed != account:
            change.replace_account(changed)
