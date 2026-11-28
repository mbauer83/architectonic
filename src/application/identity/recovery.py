"""Getting a system administrator back when none can log in, from the machine the store is on.

Recovery acts on the store directly, without a session: whoever can run it already has the files. That is
why it leaves a trace nobody can miss. It first takes away again everything the journal says is taken away,
so it never acts on a store that still holds revoked credentials; then it creates or resets the system
administrator; then
it writes a journal entry and a notice naming the operating-system user who ran it, which every system
administrator is shown at their next login.
"""

from __future__ import annotations

from dataclasses import replace

from src.application.identity.accounts import record
from src.application.identity.context import Identity, IdentityRefused
from src.application.identity.records import Account
from src.application.identity.restoration import replay
from src.application.identity.system_administrators import owner_assignment, system_administrators
from src.domain.identity.password_rule import password_refusal
from src.domain.identity.principal import new_principal_id


def _acceptable(password: str, login: str) -> None:
    if refusal := password_refusal(password, account_name=login):
        raise IdentityRefused("password_unacceptable", refusal)


def create_first_owner(identity: Identity, *, login: str, password: str, by: str, now: int) -> Account:
    """The deployment's first system administrator. Refused once one exists: that is what recovery is for."""
    _acceptable(password, login)
    hashed = identity.hasher.hash(password)
    with identity.store.writing() as change:
        if system_administrators(change, now):
            raise IdentityRefused(
                "login_taken",
                "This deployment already has a system administrator. To reset one, use recover-administrator.",
            )
        if change.account_by_login(login) is not None:
            raise IdentityRefused("login_taken", "That login name is not available.")
        account = Account(
            id=new_principal_id(), login=login, display_name=None, email=None, password_hash=hashed,
            state="active", created_at=now,
        )
        change.insert_account(account)
        change.put_assignment(owner_assignment(account.id), actor=f"os:{by}", at=now)
    return account


def recover_administrator(identity: Identity, *, login: str, password: str, by: str, now: int) -> Account:
    """Make `login` a system administrator that can log in with `password`: reset the account, or create it."""
    _acceptable(password, login)
    hashed = identity.hasher.hash(password)
    with identity.store.writing() as change:
        replay(change, identity.journal.entries())
        existing = change.account_by_login(login)
        if existing is None:
            account = Account(
                id=new_principal_id(), login=login, display_name=None, email=None, password_hash=hashed,
                state="active", created_at=now,
            )
            change.insert_account(account)
        else:
            account = replace(existing, password_hash=hashed, state="active", disabled_at=None, expires_at=None)
            change.replace_account(account)
            change.delete_sessions_of(account.id)
            change.clear_login_failures(account.id)
        change.put_assignment(owner_assignment(account.id), actor=f"os:{by}", at=now)
        change.add_notice(
            at=now, kind="administrator-recovered",
            detail=f"A system administrator was created or reset on the server itself by OS user {by}.",
        )
        record(identity, change, now, "administrator-recovered", {"account": account.id, "by": by})
    return account
