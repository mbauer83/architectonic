"""Password links: how an account's holder comes to set their own password.

An administrator asks for a link for an account; the holder may ask for a reset from the login page.
Either way the link reaches the holder by e-mail where the deployment sends mail, and nobody else sees
it. Where it sends none, the administrator who asked is shown the link once, to pass on, and the login
page offers no reset.

The three routes a person without a password uses need no login. The one that asks for a reset answers
the same whatever was typed, and does its work after it has answered, so neither the answer nor how long
it took says whether the name is an account.
"""

from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, BackgroundTasks, Depends, Header, Request
from pydantic import Field

from src.application.identity.address_conflicts import mail_is_held
from src.application.identity.context import IdentityRefused
from src.application.identity.password_link_mail import link_address, link_message
from src.application.identity.password_links import (
    IssuedLink,
    greeting_of,
    issue_link,
    redeem_link,
    request_reset,
)
from src.domain.clock import epoch_seconds
from src.domain.identity.principal import PrincipalId
from src.infrastructure.identity.login_log import log_login
from src.infrastructure.identity.runtime import AccessRuntime
from src.infrastructure.rest.contracts.access import (
    PasswordLinkIssuedResponse,
    PasswordLinkResponse,
    PasswordResetRequestedResponse,
)
from src.infrastructure.rest.contracts.errors import ApiError
from src.infrastructure.rest.contracts.identity_refusals import identity_refusal
from src.infrastructure.rest.contracts.wire_shape import Stated
from src.infrastructure.rest.dependencies import access_dependency, account_caller, client_address_of
from src.infrastructure.rest.routers._openapi import TAG_ACCESS_SIGN_IN, error_response

logger = logging.getLogger(__name__)
router = APIRouter(tags=[TAG_ACCESS_SIGN_IN])

#: The header the page that sets a password names its link in when it asks whose it is. A header, so the
#: secret is in no address a server or a proxy logs.
LINK_HEADER = "X-Password-Link"
_UNUSABLE = "This link cannot be used. Ask for a new one."
_NO_ACCOUNTS = "This backend runs without accounts; there is no password to set."


class LinkRequest(Stated):
    #: End the account's sessions and tokens now and stop its present password working: for a password
    #: somebody else may know. Without it the account goes on as it is until the link is used.
    sign_out: bool = False


class ResetRequest(Stated):
    #: The account's login name, or its e-mail address.
    login: str = Field(min_length=1, max_length=320)


class RedeemedLink(Stated):
    link: str = Field(min_length=1, max_length=256)
    # Bounded here as well as by the body limit: a password is hashed, and hashing megabytes is the cost.
    password: str = Field(min_length=1, max_length=1024)


def _mailed(
    access: AccessRuntime, issued: IssuedLink, *, to: str, login: str, display_name: str | None,
) -> tuple[bool, str | None]:
    with access.accounts.store.reading() as view:
        if mail_is_held(view, issued.link.principal_id):
            return False, "Mail to this account is held: its address at the identity provider is another account's."
    origin = access.settings.public_origin or ""
    message = link_message(
        issued.link.kind, public_origin=origin, secret=issued.secret, login=login, display_name=display_name,
        lasts_seconds=issued.link.expires_at - issued.link.created_at, templates=access.link_templates,
    )
    delivery = access.mailer.send(to, message)
    return delivery.delivered, delivery.reason


@router.post(
    "/admin/api/access/accounts/{account_id}/password-links", response_model=PasswordLinkIssuedResponse,
    status_code=201, summary="Send an account's holder a link to set their password",
    responses={404: error_response("No such account"),
               409: error_response("The account logs in through the identity provider, has no address to send "
                                   "to, or this deployment keeps passwords for break-glass administrators only")},
)
def create_a_password_link(
    account_id: str, body: LinkRequest, request: Request, access: AccessRuntime = Depends(access_dependency),
) -> dict[str, Any]:
    """Make the one usable link of the account: an invitation where it has no password yet, a reset where
    it has. Any earlier unused link stops working.

    Where the deployment sends mail the link goes to the account's address and is not in the answer.
    Where it sends none, the answer carries the link once. For system administrators, from a browser session.
    """
    caller = account_caller(request, access)
    identity, target, now = access.accounts, PrincipalId(account_id), epoch_seconds()
    with identity.store.reading() as view:
        account = view.account(target)
        provider = view.provider_of(target)
    if account is None or account.login is None:
        raise ApiError(404, "not_found", "There is no such account.")
    if provider is None and access.mailer.sends and not account.email:
        raise ApiError(409, "conflict", "This account has no e-mail address to send the link to.")
    try:
        issued = issue_link(identity, target, by=caller.id, now=now, sign_out=body.sign_out)
    except IdentityRefused as refused:
        raise identity_refusal(refused) from refused
    answer: dict[str, Any] = {"kind": issued.link.kind, "expires_at": issued.link.expires_at}
    if not access.mailer.sends or not account.email:
        shown = link_address(access.settings.public_origin or "", issued.secret)
        return {**answer, "delivery": "shown", "reason": None, "link": shown}
    delivered, reason = _mailed(
        access, issued, to=account.email, login=account.login, display_name=account.display_name,
    )
    return {**answer, "delivery": "sent" if delivered else "not_sent", "reason": reason, "link": None}


def _send_a_reset(access: AccessRuntime, login: str) -> None:
    identity = access.identity
    if identity is None or not access.mailer.sends:
        return
    try:
        requested = request_reset(identity, login, now=epoch_seconds())
        if requested is not None:
            _mailed(
                access, requested.issued, to=requested.email, login=requested.login,
                display_name=requested.display_name,
            )
    except Exception:  # noqa: BLE001 — after the answer: there is nobody to tell but the log.
        logger.exception("A requested password reset could not be sent")


@router.post("/api/access/password-resets", response_model=PasswordResetRequestedResponse,
             summary="Ask for a link to reset a password")
def create_a_password_reset(
    body: ResetRequest, background: BackgroundTasks, access: AccessRuntime = Depends(access_dependency),
) -> dict[str, Any]:
    """Ask that the account with this login name or e-mail address be sent a link to reset its password.
    Needs no login.

    The answer is the same whether or not there is such an account, and nothing is sent to one that was
    sent a link in the last few minutes. What it does say is about the deployment: whether it sends such
    links by mail at all, so the page can tell the reader to ask an administrator where it does not.
    """
    background.add_task(_send_a_reset, access, body.login)
    offered = access.identity is not None and access.identity.password_logins is None and access.mailer.sends
    return {"delivery": "mail" if offered else "none"}


@router.get("/api/access/password-link", response_model=PasswordLinkResponse,
            summary="Whose password a link sets",
            responses={404: error_response("The link is unknown, used or expired; the answer does not say which")})
def read_a_password_link(
    link: str = Header(alias=LINK_HEADER, min_length=1, max_length=256, description="The link's secret"),
    access: AccessRuntime = Depends(access_dependency),
) -> dict[str, Any]:
    """Whether the link is usable, and for which login name, so the page can say whose password it sets.
    Needs no login."""
    greeting = greeting_of(access.identity, link, now=epoch_seconds()) if access.identity is not None else None
    if greeting is None:
        raise ApiError(404, "not_found", _UNUSABLE)
    return {"kind": greeting.kind, "login": greeting.login}


@router.put("/api/access/password-link", status_code=204, summary="Set a password through a link",
            responses={404: error_response("The link is unknown, used or expired; the answer does not say which"),
                       409: error_response("This backend has no password to set that way"),
                       422: error_response("The password is not acceptable; the link stays usable")})
def replace_a_password_by_link(
    body: RedeemedLink, request: Request, access: AccessRuntime = Depends(access_dependency),
) -> None:
    """Set the password of the link's account and use the link up. Every session, token and client grant
    of the account ends. Needs no login, and starts no session: the holder logs in with the new password."""
    if access.identity is None:
        raise ApiError(409, "conflict", _NO_ACCOUNTS)
    client = client_address_of(request)
    try:
        account = redeem_link(access.identity, body.link, password=body.password, now=epoch_seconds())
    except IdentityRefused as refused:
        log_login("password-link", client=client, account=None, refused=refused.code)
        raise identity_refusal(refused) from refused
    log_login("password-link", client=client, account=account)
