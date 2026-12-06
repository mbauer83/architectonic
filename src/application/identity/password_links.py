"""Single-use links by which an account's holder sets their own password.

Nobody sets a password for somebody else. A new account is *invited* and an existing one is *reset* by
the same mechanism: a random secret, given once inside a link, that lets whoever holds it choose the
account's password — once, and for a limited time. An administrator can cause a link to exist and never
learns the password; where the deployment sends mail the administrator does not see the link either.

The store keeps a keyed hash of the secret, as it does of a session id and of a token. Redeeming a link
sets the password, uses the link up, and ends every session, token and client grant of the account:
whoever was in before is out. Issuing a link drops the account's earlier unused ones, so there is at most
one way in per account.

Anybody can ask for a reset by typing a login name or an address, so such a request is held back: it is
sent at most once in `reset_request_spacing_seconds` and `RESET_REQUESTS_PER_DAY` times a day, and not
at all while a link an administrator issued is usable — the request would end that link.

A link that is unknown, used or expired is refused in the same words.

An account that comes through the identity provider has no password here and gets no link: its holder
proves who they are to the provider, and a local password would be a second way in that the provider
does not know about and cannot take away.

Links exist only where every account may log in with a password. A deployment that keeps passwords for
its break-glass administrators alone sends everyone else through its identity provider, and resets those
few with `arch-identity` on the host — no mailbox can take over a break-glass account.
"""

from __future__ import annotations

import secrets
from dataclasses import dataclass, replace

from src.application.identity.accounts import (
    acceptable_password,
    end_everything_of,
    existing_account,
    local_account_named,
    record,
)
from src.application.identity.context import Identity, IdentityRefused
from src.application.identity.link_validity import validity_seconds
from src.application.identity.ports import IdentityView
from src.application.identity.records import LinkKind, PasswordLink
from src.domain.identity.principal import PrincipalId

#: What a link's secret begins with, so one found in a log or a paste is recognisable for what it is.
SECRET_PREFIX = "arch_pwl_"
#: Who a link was made for when its holder asked for it themself.
BY_THE_HOLDER = "self"
#: The most resets one account is sent in a day because somebody asked for one.
RESET_REQUESTS_PER_DAY = 5
_DAY = 86400

_UNUSABLE = "This link cannot be used. Ask for a new one."


@dataclass(frozen=True, slots=True)
class IssuedLink:
    """A link just made. `secret` exists here and in the link that carries it, and nowhere else."""

    link: PasswordLink
    secret: str


@dataclass(frozen=True, slots=True)
class LinkGreeting:
    """What the page that sets a password may show before it is set: whose account, and which kind."""

    kind: LinkKind
    login: str
    display_name: str | None


def _refuse_where_links_are_off(identity: Identity) -> None:
    if identity.password_logins is not None:
        raise IdentityRefused(
            "password_links_off",
            "This deployment signs people in through its identity provider. Passwords are kept for its "
            "break-glass administrators only, and are reset on the host.",
        )


def issue_link(
    identity: Identity, principal_id: PrincipalId, *, kind: LinkKind | None = None, by: str, now: int,
    sign_out: bool = False,
) -> IssuedLink:
    """Make the one usable link of the account, replacing any earlier unused one.

    Without a stated `kind` it is an invitation for an account that has no password and a reset for one
    that has.

    With `sign_out` the account's sessions, tokens and client grants end now and its present password
    stops working: for a password that may be known to somebody else. Without it, the account goes on
    as it is until the link is redeemed — a forgotten password locks nobody out twice.
    """
    _refuse_where_links_are_off(identity)
    secret = SECRET_PREFIX + secrets.token_urlsafe(32)
    with identity.store.writing() as change:
        account = existing_account(change, principal_id)
        if not account.usable_at(now):
            raise IdentityRefused("unknown_account", "There is no such account.")
        if (provider := change.provider_of(principal_id)) is not None:
            raise IdentityRefused(
                "provider_account",
                f"This account logs in through the identity provider ({provider}) and has no password here.",
            )
        kind = kind or ("invite" if account.password_hash is None else "reset")
        seconds = validity_seconds(change, identity.periods, kind)
        link = PasswordLink(
            id=f"pwl_{secrets.token_hex(8)}", principal_id=principal_id, kind=kind, created_at=now,
            expires_at=now + seconds, created_by=by,
        )
        change.drop_unused_password_links_of(principal_id)
        change.insert_password_link(link, identity.keyed_digest(change.meta().epoch, secret))
        if sign_out:
            change.replace_account(replace(account, password_hash=None))
            end_everything_of(change, principal_id, now)
        record(identity, change, now, "password-link-issued", {
            "account": principal_id, "kind": kind, "by": by, "signed_out": str(sign_out).lower(),
        })
    return IssuedLink(link, secret)


@dataclass(frozen=True, slots=True)
class RequestedReset:
    issued: IssuedLink
    #: Where the account's holder reads their mail.
    email: str
    login: str
    display_name: str | None


def request_reset(identity: Identity, login: str, *, now: int) -> RequestedReset | None:
    """The reset somebody asked for by typing a login name or an e-mail address, where there is one to send.

    None — and nothing changed — for what names no account, an account that cannot log in, one that comes
    through the identity provider, one without a password of its own or without an address, and one that
    was sent a link a moment ago. The caller answers the same whatever this returns: who asked is not
    known to be the account's holder.
    """
    if identity.password_logins is not None:
        return None
    with identity.store.reading() as view:
        account = local_account_named(view, login)
        if account is None or not account.usable_at(now) or account.password_hash is None or not account.email:
            return None
        held_back = _held_back(identity, view, account.id, now)
    if held_back:
        return None
    try:
        # Issuing refuses an account that comes through the identity provider, as it does for anyone who asks.
        issued = issue_link(identity, account.id, kind="reset", by=BY_THE_HOLDER, now=now)
    except IdentityRefused:
        return None
    with identity.store.writing() as change:
        change.record_reset_request(account.id, now, forgetting_before=now - _DAY)
    return RequestedReset(issued, account.email, account.login or "", account.display_name)


def _held_back(identity: Identity, view: IdentityView, principal_id: PrincipalId, now: int) -> bool:
    """Whether a reset somebody asked for is not sent now: one was sent a moment ago, the day's are sent, or
    an administrator's link is usable and would be ended by it."""
    links = view.password_links_of(principal_id)
    return (
        any(now - link.created_at < identity.periods.reset_request_spacing_seconds for link in links)
        or any(link.created_by != BY_THE_HOLDER and link.usable_at(now) for link in links)
        or view.reset_requests_since(principal_id, now - _DAY) >= RESET_REQUESTS_PER_DAY
    )


def greeting_of(identity: Identity, secret: str, *, now: int) -> LinkGreeting | None:
    """Whose password the link sets, where it is usable; None for one that is not, whatever the reason."""
    if identity.password_logins is not None or not secret.startswith(SECRET_PREFIX):
        return None
    with identity.store.reading() as view:
        link = view.password_link_by_hash(identity.keyed_digest(view.meta().epoch, secret))
        account = view.account(link.principal_id) if link is not None else None
    if link is None or account is None or not link.usable_at(now) or not account.usable_at(now):
        return None
    return LinkGreeting(link.kind, account.login or "", account.display_name)


def redeem_link(identity: Identity, secret: str, *, password: str, now: int) -> PrincipalId:
    """Set the account's password through its link, and use the link up. Refused, in the same words, for a
    link that is unknown, used or expired; a password that is not acceptable leaves the link usable."""
    _refuse_where_links_are_off(identity)
    if not secret.startswith(SECRET_PREFIX):
        raise IdentityRefused("link_unusable", _UNUSABLE)
    with identity.store.writing() as change:
        link = change.password_link_by_hash(identity.keyed_digest(change.meta().epoch, secret))
        account = change.account(link.principal_id) if link is not None else None
        if link is None or account is None or not link.usable_at(now) or not account.usable_at(now):
            raise IdentityRefused("link_unusable", _UNUSABLE)
        acceptable_password(identity, password, login=account.login or "", display_name=account.display_name)
        change.replace_account(replace(account, password_hash=identity.hasher.hash(password)))
        change.use_password_link(link.id, now)
        change.clear_login_failures(account.id)
        change.clear_password_change_due(account.id)
        end_everything_of(change, account.id, now)
        # Redeemed by whoever held the link — the account's holder, who signs in nowhere to do it.
        redeemed = {"account": account.id, "kind": link.kind, "by": account.id}
        record(identity, change, now, "password-link-redeemed", redeemed)
    return account.id
