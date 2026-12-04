"""Logging in, the server-side session that follows, and logging out.

A login names its account by login name or by e-mail address (`local_account_named`). A failed login says
the same thing whatever went wrong — unknown name or address, an address several accounts share, wrong
password, disabled account, too many attempts — and costs the same, so the answer tells nobody which
accounts or addresses exist.

What went wrong is still known here, and is returned (`LoginRefused`) for the deployment's log; the
answer to the client is the caller's, and says none of it.

Wrong passwords hold back further tries by the address they came from, and slow an account that is
guessed at from many (`login_throttle`). A success clears the counts, and tells the account's holder how
many wrong passwords there were; the system administrators are told as the count grows.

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
from src.application.identity.login_throttle import NO_ADDRESS, FailedSince, Throttle, failed_since
from src.application.identity.ports import IdentityChange, IdentityView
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
    #: The wrong passwords tried on the account since it last signed in, where there were any.
    failed_since: FailedSince | None = None


#: Why a password login was refused, for the log: never for the client, which is told the same either way.
LoginRefusalReason = Literal[
    "unknown_account", "no_password", "account_unusable", "password_not_admitted", "locked", "wrong_password",
]


@dataclass(frozen=True, slots=True)
class LoginRefused:
    reason: LoginRefusalReason
    #: The account the login named, where it named one; None for a name or address no account answers to.
    account: PrincipalId | None = None


def _throttle(identity: Identity) -> Throttle:
    return Throttle(identity.periods.login_failure_limit, identity.periods.login_lock_seconds)


def _held_back(identity: Identity, view: IdentityView, account: Account, address: str, now: int) -> bool:
    return not _throttle(identity).checks(view.login_failures_by_address(account.id), address, now)


def _to_verify(
    identity: Identity, view: IdentityView, login: str, address: str, now: int,
) -> tuple[Account, str] | LoginRefused:
    """The account a login names and the hash its password is checked against, or why it is not checked."""
    # A login name or an e-mail address; an account of the identity provider is never what either names.
    checked = _with_a_password(identity, local_account_named(view, login), now)
    if isinstance(checked, LoginRefused):
        return checked
    return LoginRefused("locked", checked[0].id) if _held_back(identity, view, checked[0], address, now) else checked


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


@dataclass(frozen=True, slots=True)
class _Verification:
    """What checking a password said, worked out while the store was free for everyone else."""

    account: PrincipalId
    stored_hash: str
    matches: bool
    #: The password under today's parameters, where the stored hash was made under older ones.
    rehashed: str | None


def _verification(identity: Identity, account: Account, stored_hash: str, password: str) -> _Verification:
    matches = identity.hasher.verifies(stored_hash, password)
    rehashed = identity.hasher.hash(password) if matches and identity.hasher.needs_rehash(stored_hash) else None
    return _Verification(account.id, stored_hash, matches, rehashed)


def _concluded(
    identity: Identity, change: IdentityChange, verified: _Verification, address: str, now: int,
) -> LoggedIn | LoginRefused:
    """What a checked password comes to, against the account as it is now: it was read before the check,
    and the check takes long enough for it to have been held back, disabled or given another password."""
    account = change.account(verified.account)
    current = _with_a_password(identity, account, now)
    if account is None or isinstance(current, LoginRefused) or current[1] != verified.stored_hash:
        return LoginRefused("account_unusable", verified.account)
    if _held_back(identity, change, account, address, now):
        return LoginRefused("locked", account.id)
    if not verified.matches:
        _count_a_wrong_password(identity, change, account, address, now)
        return LoginRefused("wrong_password", account.id)
    failed = failed_since(change.login_failures(account.id), change.login_failures_by_address(account.id))
    change.clear_login_failures(account.id)
    if verified.rehashed is not None:
        change.replace_account(replace(account, password_hash=verified.rehashed))
    return replace(open_session(identity, change, account.id, now), failed_since=failed)


def _count_a_wrong_password(
    identity: Identity, change: IdentityChange, account: Account, address: str, now: int,
) -> None:
    throttle = _throttle(identity)
    change.record_login_failure(account.id, address, now, lapsing_after=throttle.lock_seconds)
    total = change.login_failures(account.id)
    if total is None or not throttle.worth_telling(total.consecutive):
        return
    slowed = throttle.slowed(change.login_failures_by_address(account.id), now)
    change.add_notice(at=now, kind="wrong-passwords", detail=(
        f"{total.consecutive} wrong passwords for {account.login} since it last signed in, the latest from "
        f"{address}." + (" Each address is now allowed one try per lock period." if slowed else "")
    ))


def log_in(
    identity: Identity, *, login: str, password: str, client: str | None = None,
    replacing_session_id: str | None = None, now: int,
) -> LoggedIn | LoginRefused:
    """A new session for the account, or why there is none. A session the browser already held is ended
    either way. `client` is the address the login came from, as the deployment observed it.

    The password is checked between two visits to the store, never during one. A check is made to be slow,
    and the store is what every request asks who it acts as: checked inside a visit, a few logins at once
    made every signed-in request wait for them.
    """
    address = client or NO_ADDRESS
    if replacing_session_id:
        log_out(identity, replacing_session_id)
    with identity.store.reading() as view:
        candidate = _to_verify(identity, view, login, address, now)
    if isinstance(candidate, LoginRefused):
        if candidate.reason != "locked":
            identity.hasher.spend_a_verification()
        return candidate
    verified = _verification(identity, *candidate, password)
    with identity.store.writing() as change:
        return _concluded(identity, change, verified, address, now)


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
