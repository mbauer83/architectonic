"""Logging in, the server-side session that follows, and logging out.

A login names its account by login name or by e-mail address (`local_account_named`). A failed login says
the same thing whatever went wrong — unknown name or address, an address several accounts share, wrong
password, disabled account, too many attempts — and costs the same, so the answer tells nobody which
accounts or addresses exist.

What went wrong is still known here, and is returned (`LoginRefused`) for the deployment's log; the
answer to the client is the caller's, and says none of it.

After the configured number of consecutive failures an account's logins are refused without the password
being checked, until the lock period has passed since the last failure. A success clears the count.

The session is a row on the server. The browser holds a random id; the row holds only its keyed hash, the
account, and when it was created and last seen. It ends when idle too long, when too old, on logout, and
when the account is disabled.
"""

from __future__ import annotations

import secrets
from dataclasses import dataclass, replace
from typing import Literal

from src.application.identity.accounts import existing_account, local_account_named
from src.application.identity.context import Identity
from src.application.identity.ports import IdentityChange
from src.application.identity.records import Account, SessionRecord
from src.application.identity.tokens import reaches_only_detached
from src.domain.identity.principal import Principal, PrincipalId, SessionCredential, TokenCredential

#: A session's last-seen time is rewritten at most this often, so reads do not each cost a write.
_TOUCH_INTERVAL_SECONDS = 60


@dataclass(frozen=True, slots=True)
class LoggedIn:
    principal: Principal
    #: The value for the session cookie. Never stored; shown to no one but the browser.
    session_id: str


#: Why a password login was refused, for the log: never for the client, which is told the same either way.
LoginRefusalReason = Literal[
    "unknown_account", "no_password", "account_unusable", "password_not_admitted", "locked", "wrong_password",
]


@dataclass(frozen=True, slots=True)
class LoginRefused:
    reason: LoginRefusalReason
    #: The account the login named, where it named one; None for a name or address no account answers to.
    account: PrincipalId | None = None


def _locked(identity: Identity, change: IdentityChange, account: Account, now: int) -> bool:
    failures = change.login_failures(account.id)
    return (
        failures is not None
        and failures.consecutive >= identity.periods.login_failure_limit
        and now - failures.last_failure_at < identity.periods.login_lock_seconds
    )


def _verified(
    identity: Identity, change: IdentityChange, login: str, password: str, now: int,
) -> Account | LoginRefused:
    # A login name or an e-mail address; an account of the identity provider is never what either names.
    checked = _with_a_password(identity, local_account_named(change, login), now)
    if isinstance(checked, LoginRefused):
        identity.hasher.spend_a_verification()
        return checked
    account, stored_hash = checked
    if _locked(identity, change, account, now):
        return LoginRefused("locked", account.id)
    if not identity.hasher.verifies(stored_hash, password):
        change.record_login_failure(account.id, now)
        return LoginRefused("wrong_password", account.id)
    change.clear_login_failures(account.id)
    if identity.hasher.needs_rehash(stored_hash):
        change.replace_account(replace(account, password_hash=identity.hasher.hash(password)))
    return account


def _with_a_password(identity: Identity, account: Account | None, now: int) -> tuple[Account, str] | LoginRefused:
    """The account and the hash a password is checked against, or why it cannot log in with one at all."""
    if account is None:
        return LoginRefused("unknown_account")
    if account.password_hash is None:
        return LoginRefused("no_password", account.id)
    if not account.usable_at(now):
        return LoginRefused("account_unusable", account.id)
    if not identity.admits_a_password_for(account.login or ""):
        return LoginRefused("password_not_admitted", account.id)
    return account, account.password_hash


def log_in(
    identity: Identity, *, login: str, password: str, replacing_session_id: str | None = None, now: int,
) -> LoggedIn | LoginRefused:
    """A new session for the account, or why there is none. A session the browser already held is ended
    either way."""
    with identity.store.writing() as change:
        if replacing_session_id:
            held = change.session_by_hash(identity.keyed_digest(change.meta().epoch, replacing_session_id))
            if held is not None:
                change.delete_session(held.ref)
        account = _verified(identity, change, login, password, now)
        if isinstance(account, LoginRefused):
            return account
        return open_session(identity, change, account.id, now)


def open_session(identity: Identity, change: IdentityChange, principal_id: PrincipalId, now: int) -> LoggedIn:
    """A fresh session for an account whose identity has just been established."""
    session_id = secrets.token_urlsafe(32)
    session = SessionRecord(
        ref=f"ses_{secrets.token_hex(16)}", principal_id=principal_id, created_at=now, last_seen_at=now,
    )
    change.insert_session(session, identity.keyed_digest(change.meta().epoch, session_id))
    credential = SessionCredential(session.ref, password_change_due=change.password_change_due(principal_id))
    return LoggedIn(Principal(principal_id, credential), session_id)


def _alive(identity: Identity, session: SessionRecord, now: int) -> bool:
    return (
        now - session.last_seen_at < identity.periods.session_idle_seconds
        and now - session.created_at < identity.periods.session_absolute_seconds
    )


def principal_of_session(identity: Identity, session_id: str, *, now: int) -> Principal | None:
    """Who the session id belongs to now, or None once it has ended or its account is no longer usable."""
    with identity.store.reading() as view:
        session = view.session_by_hash(identity.keyed_digest(view.meta().epoch, session_id))
        if session is None:
            return None
        account = view.account(session.principal_id)
        current = _alive(identity, session, now) and account is not None and account.usable_at(now)
        due = view.password_change_due(session.principal_id)
    if not current:
        with identity.store.writing() as change:
            change.delete_session(session.ref)
        return None
    if now - session.last_seen_at >= _TOUCH_INTERVAL_SECONDS:
        with identity.store.writing() as change:
            change.touch_session(session.ref, now)
    return Principal(session.principal_id, SessionCredential(session.ref, password_change_due=due))


def still_admitted(identity: Identity, principal: Principal, *, now: int) -> bool:
    """Whether the credential that admitted `principal` would admit it now.

    Asked again for a connection that outlives the request that opened it — an event stream, an MCP
    response stream — before each thing it delivers, so a disable or a revocation reaches it too.
    """
    with identity.store.reading() as view:
        account = view.account(principal.id)
        if account is None or not account.usable_at(now):
            return False
        match principal.credential:
            case SessionCredential(session_ref=ref):
                session = view.session(ref)
                return session is not None and now - session.created_at < identity.periods.session_absolute_seconds
            case TokenCredential(token_id=token_id):
                token = view.token(token_id)
                return token is not None and token.usable_at(now) and not reaches_only_detached(view, token)
            case _:
                return True


def log_out(identity: Identity, session_id: str) -> None:
    with identity.store.writing() as change:
        session = change.session_by_hash(identity.keyed_digest(change.meta().epoch, session_id))
        if session is not None:
            change.delete_session(session.ref)


def sessions_of(identity: Identity, principal_id: PrincipalId, *, now: int) -> tuple[SessionRecord, ...]:
    """The account's sessions that would still admit it: one per browser it is logged in from."""
    with identity.store.reading() as view:
        return tuple(session for session in view.sessions_of(principal_id) if _alive(identity, session, now))


def end_session(identity: Identity, ref: str, *, on_behalf_of: PrincipalId) -> bool:
    """End one of the account's own sessions. False where it has no such session: another account's is
    not found, as one that does not exist is not."""
    with identity.store.writing() as change:
        session = change.session(ref)
        if session is None or session.principal_id != on_behalf_of:
            return False
        change.delete_session(ref)
        return True


def end_other_sessions(identity: Identity, principal_id: PrincipalId, *, keeping: str) -> int:
    """End every session of the account but the one named — the one the request came in on. How many
    were ended."""
    with identity.store.writing() as change:
        others = [session.ref for session in change.sessions_of(principal_id) if session.ref != keeping]
        for ref in others:
            change.delete_session(ref)
        return len(others)


def end_sessions_of(identity: Identity, principal_id: PrincipalId) -> int:
    """End every session of the account — an administrator logging it out everywhere, its tokens left
    alone. How many were ended."""
    with identity.store.writing() as change:
        existing_account(change, principal_id)
        return change.delete_sessions_of(principal_id)
