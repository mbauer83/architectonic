"""Accounts, groups and the system administrator role: creating them, and taking access away.

Everything that takes access away — disabling an account, removing a system administrator or a membership —
is written to
the revocation journal in the same step, before the store commits, and so is its reversal: a restored backup
is brought to the state the journal ends in.

Disabling an account is one action that ends everything it holds: the account cannot log in, its sessions
are deleted and its tokens are revoked, all in one transaction.
"""

from __future__ import annotations

import secrets
from collections.abc import Callable, Mapping
from dataclasses import replace

from src.application.access.acting import NoActingPrincipal, acting_principal
from src.application.identity.context import Identity, IdentityRefused
from src.application.identity.ports import IdentityChange, IdentityView
from src.application.identity.records import Account, Group, GroupScope, Membership
from src.application.identity.self_clearance import reserved_role_joined
from src.application.identity.system_administrators import keeping_an_owner, owner_assignment
from src.domain.identity.password_rule import PasswordContext, password_refusal
from src.domain.identity.principal import PrincipalId, new_principal_id


def record(identity: Identity, change: IdentityChange, at: int, kind: str, subject: Mapping[str, str]) -> None:
    """Append one journal entry for a change this transaction is about to commit.

    The entry names who made the change (`by`): the one the caller states, or else the principal the
    unit of work acts as — the account a request came from, whichever use case writes the entry. Only a
    change no principal makes (a command on the host) is recorded without one.
    """
    authored = subject if "by" in subject or (author := _acting_author()) is None else {**subject, "by": author}
    identity.journal.append(
        at=at, kind=kind, subject=authored, generation=change.generation_after_commit(), epoch=change.meta().epoch,
    )


def _acting_author() -> str | None:
    try:
        return str(acting_principal().id)
    except NoActingPrincipal:
        return None


def existing_account(change: IdentityChange, principal_id: PrincipalId) -> Account:
    account = change.account(principal_id)
    if account is None or account.state == "purged":
        raise IdentityRefused("unknown_account", "There is no such account.")
    return account


def local_account_named(view: IdentityView, typed: str) -> Account | None:
    """The one local account a typed login name or e-mail address names, or None.

    A login name and an address are both read, and an account counts once however it is named. Where the
    text names more than one account — an address several accounts share, or one account's login that is
    another's address — it names none of them: a sign-in or a reset is never given to whichever account a
    lookup order happened to put first. An account that comes through the identity provider is no reading
    of it at all: it has no password here, so a provider account that shares a colleague's address does
    not stop the colleague signing in with it.
    """
    text = typed.strip()
    named = view.account_by_login(text) if text else None
    addressed = view.accounts_by_email(text) if "@" in text else ()
    local = {
        account.id: account for account in (named, *addressed)
        if account is not None and view.provider_of(account.id) is None
    }
    return next(iter(local.values())) if len(local) == 1 else None


def address_of_another(view: IdentityView, email: str | None, account_id: PrincipalId | None = None) -> bool:
    """Whether `email` is the address of an account other than `account_id`, in any case."""
    return bool(email and email.strip()) and any(
        held.id != account_id for held in view.accounts_by_email((email or "").strip())
    )


def refuse_an_address_of_another(view: IdentityView, email: str | None, account_id: PrincipalId | None = None) -> None:
    """An address names one account: it is what that account signs in with and where its password links go."""
    if address_of_another(view, email, account_id):
        raise IdentityRefused("email_taken", "That e-mail address is another account's.")


def acceptable_password(identity: Identity, password: str, *, login: str, display_name: str | None) -> None:
    """Refuse `password` for the account named so, in this deployment, where the password rule does."""
    context = PasswordContext(login=login, display_name=display_name, host=identity.host_name)
    if refusal := password_refusal(password, context):
        raise IdentityRefused(refusal.code, refusal.message)
    if identity.breached_passwords is not None and identity.breached_passwords.contains(password):
        raise IdentityRefused(
            "password_breached", "This password has been exposed in a breach of another service; choose another.",
        )


def create_account(
    identity: Identity,
    *,
    login: str,
    password: str | None,
    display_name: str | None = None,
    email: str | None = None,
    system_administrator: bool = False,
    expires_at: int | None = None,
    password_is_initial: bool = False,
    account_id: PrincipalId | None = None,
    actor: str,
    now: int,
) -> Account:
    """A new account with a never-used id. `password=None` makes one that cannot log in with a password.

    `password_is_initial` says the password was chosen by whoever creates the account and not by its
    holder: the holder's sessions then do nothing but replace it. `account_id` is a never-used id drawn
    beforehand, where later changes made with this one have to name the account before it exists.
    """
    name = login.strip()
    if password is not None:
        acceptable_password(identity, password, login=name, display_name=display_name)
    account = Account(
        id=account_id or new_principal_id(), login=name, display_name=display_name, email=email,
        password_hash=identity.hasher.hash(password) if password is not None else None,
        state="active", created_at=now, expires_at=expires_at,
    )
    with identity.store.writing() as change:
        if not name or change.account_by_login(name) is not None:
            raise IdentityRefused("login_taken", "That login name is not available.")
        refuse_an_address_of_another(change, email)
        change.insert_account(account)
        if password_is_initial and password is not None:
            change.mark_password_change_due(account.id, now)
        if system_administrator:
            change.put_assignment(owner_assignment(account.id), actor=actor, at=now)
            record(identity, change, now, "assignment-added", _owner_subject(account.id))
    return account


def set_password(identity: Identity, principal_id: PrincipalId, password: str) -> None:
    """Replace the account's password and end its sessions: whoever knew the old one is logged out."""
    with identity.store.writing() as change:
        account = existing_account(change, principal_id)
        acceptable_password(identity, password, login=account.login or "", display_name=account.display_name)
        change.replace_account(replace(account, password_hash=identity.hasher.hash(password)))
        change.delete_sessions_of(principal_id)
        change.clear_login_failures(principal_id)
        change.clear_password_change_due(principal_id)


def change_own_password(identity: Identity, principal_id: PrincipalId, *, current: str, new: str) -> bool:
    """Replace the password where `current` is the account's; False, and nothing changed, where it is not."""
    with identity.store.reading() as view:
        account = view.account(principal_id)
    if account is None or account.password_hash is None or not identity.hasher.verifies(account.password_hash, current):
        return False
    set_password(identity, principal_id, new)
    return True


def set_account_expiry(identity: Identity, principal_id: PrincipalId, expires_at: int | None, *, now: int) -> None:
    """Give the account an end, or take it away. An end in the past stops the account at once."""
    with identity.store.writing() as change:
        account = existing_account(change, principal_id)
        keeping_an_owner(change, now, lambda: change.replace_account(replace(account, expires_at=expires_at)))


def end_everything_of(change: IdentityChange, principal_id: PrincipalId, now: int) -> None:
    """Delete the account's sessions, revoke its tokens, and end what clients were granted for it."""
    change.delete_sessions_of(principal_id)
    for token in change.tokens_of(principal_id):
        change.revoke_token(token.id, now)
    change.end_oauth_grants_of(principal_id, now)


def disable_account(identity: Identity, principal_id: PrincipalId, *, now: int) -> None:
    with identity.store.writing() as change:
        account = existing_account(change, principal_id)

        def apply() -> None:
            change.replace_account(replace(account, state="disabled", disabled_at=now))
            end_everything_of(change, principal_id, now)

        keeping_an_owner(change, now, apply)
        record(identity, change, now, "account-disabled", {"account": principal_id})


def enable_account(identity: Identity, principal_id: PrincipalId, *, now: int) -> None:
    with identity.store.writing() as change:
        account = existing_account(change, principal_id)
        change.replace_account(replace(account, state="active", disabled_at=None))
        record(identity, change, now, "account-enabled", {"account": principal_id})


def _owner_subject(principal_id: PrincipalId) -> dict[str, str]:
    assignment = owner_assignment(principal_id)
    return {
        "subject_kind": assignment.subject_kind, "subject_id": assignment.subject_id,
        "role": assignment.role, "resource": assignment.resource,
    }


def make_system_administrator(identity: Identity, principal_id: PrincipalId, *, actor: str, now: int) -> None:
    with identity.store.writing() as change:
        existing_account(change, principal_id)
        change.put_assignment(owner_assignment(principal_id), actor=actor, at=now)
        record(identity, change, now, "assignment-added", _owner_subject(principal_id))


def demote_system_administrator(identity: Identity, principal_id: PrincipalId, *, actor: str, now: int) -> None:
    with identity.store.writing() as change:
        keeping_an_owner(
            change, now, lambda: change.remove_assignment(owner_assignment(principal_id), actor=actor, at=now)
        )
        record(identity, change, now, "assignment-removed", _owner_subject(principal_id))


def new_group_id() -> str:
    return f"grp_{secrets.token_hex(16)}"


def create_group(identity: Identity, *, name: str, scope: GroupScope, engagement: str | None = None) -> Group:
    group = Group(id=new_group_id(), name=name.strip(), scope=scope, engagement=engagement)
    with identity.store.writing() as change:
        change.insert_group(group)
    return group


#: Run inside the change, before it is made, with the group as stored: raises `IdentityRefused` to stop it.
MembershipRule = Callable[[IdentityView, Group], None]


def _group(change: IdentityChange, group_id: str, rule: MembershipRule | None) -> Group:
    group = change.group(group_id)
    if group is None:
        raise IdentityRefused("unknown_group", "There is no such group.")
    if rule is not None:
        rule(change, group)
    return group


def add_member(
    identity: Identity, group_id: str, principal_id: PrincipalId, *, expires_at: int | None = None, now: int,
    rule: MembershipRule | None = None,
) -> None:
    """Put the account in the group. Joining a group that holds a clearance or `enterprise-maintainer` by one's
    own act is announced as giving oneself that role is (`self_clearance`)."""
    with identity.store.writing() as change:
        existing_account(change, principal_id)
        _group(change, group_id, rule)
        change.put_membership(Membership(group_id, principal_id, expires_at))
        record(identity, change, now, "membership-added", {"group": group_id, "account": principal_id})
        if (actor := _acting_author()) is not None:
            reserved_role_joined(change, group_id, principal_id, PrincipalId(actor), now)


def remove_member(
    identity: Identity, group_id: str, principal_id: PrincipalId, *, now: int, rule: MembershipRule | None = None,
) -> bool:
    """Take the account out of the group. False where it was not in it."""
    with identity.store.writing() as change:
        _group(change, group_id, rule)
        removed = keeping_an_owner(change, now, lambda: change.remove_membership(group_id, principal_id))
        if removed:
            record(identity, change, now, "membership-removed", {"group": group_id, "account": principal_id})
    return removed


def purge(change: IdentityChange, account: Account) -> None:
    """Remove what identifies the person and keep the id, so it is never issued again."""
    change.replace_account(
        replace(account, login=None, display_name=None, email=None, password_hash=None, state="purged")
    )
    change.clear_login_failures(account.id)
    # The provider's subject identifies the person too, and so does an address it gave that conflicted.
    change.unlink_externals_of(account.id)
    change.close_address_conflict(account.id)


def purge_deactivated(identity: Identity, *, now: int) -> tuple[PrincipalId, ...]:
    """Purge every account disabled for longer than the retention period; the journal keeps its entries."""
    horizon = now - identity.periods.deactivated_retention_days * 86400
    with identity.store.writing() as change:
        due = tuple(
            account for account in change.accounts()
            if account.state == "disabled" and account.disabled_at is not None and account.disabled_at <= horizon
        )
        for account in due:
            purge(change, account)
            record(identity, change, now, "account-purged", {"account": account.id})
    return tuple(account.id for account in due)
