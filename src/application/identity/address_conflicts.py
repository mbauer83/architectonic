"""An address the identity provider gives a linked account that another account here already has.

The account keeps the address it had and signs in as before: refusing the sign-in would lock out
somebody whose record at the provider changed. The conflict is made visible instead. It is stored with
the provider's address and since when, read with the account by its administrators, written to the
change history when it opens and when it clears, and mail to the account is held while it is open —
an address that is somebody else's here is not where this account's messages go.

It is open only while the addresses still collide: once the other account has another address, or the
provider gives this one an address of its own again, it is over — on reading at once, and in the store
at the account's next sign-in.
"""

from __future__ import annotations

from dataclasses import dataclass

from src.application.identity.accounts import address_of_another, record
from src.application.identity.context import Identity
from src.application.identity.ports import IdentityChange, IdentityView
from src.application.identity.records import Account
from src.domain.identity.principal import PrincipalId

OPENED = "address-conflict-opened"
CLEARED = "address-conflict-cleared"


@dataclass(frozen=True, slots=True)
class AddressConflict:
    #: The address the account keeps, and is reached at.
    kept: str | None
    #: The address the provider gives it, which another account here has.
    provider: str
    since: int


def conflict_of(view: IdentityView, account: Account) -> AddressConflict | None:
    """The account's conflict, where it is open: stored, and the provider's address still another's."""
    stored = view.address_conflicts().get(account.id)
    if stored is None or not address_of_another(view, stored[0], account.id):
        return None
    return AddressConflict(account.email, stored[0], stored[1])


def mail_is_held(view: IdentityView, principal_id: PrincipalId) -> bool:
    account = view.account(principal_id)
    return account is not None and conflict_of(view, account) is not None


def follow_the_providers_address(
    identity: Identity, change: IdentityChange, account: Account, provider_address: str | None, now: int,
) -> str | None:
    """The address the account has after a sign-in in which the provider gave `provider_address`: that
    one, unless another account has it — then the one it had, with the conflict opened."""
    wanted = provider_address.strip() if provider_address else None
    open_before = account.id in change.address_conflicts()
    if wanted and address_of_another(change, wanted, account.id):
        change.open_address_conflict(account.id, wanted, now)
        if not open_before:
            record(identity, change, now, OPENED, {"account": account.id, "by": account.id})
        return account.email
    if open_before:
        change.close_address_conflict(account.id)
        record(identity, change, now, CLEARED, {"account": account.id, "by": account.id})
    return wanted or account.email
