"""Single sign-on: the two addresses a browser passes through on its way to and from the identity provider."""

from __future__ import annotations

import html
import logging
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel
from starlette.responses import HTMLResponse, Response

from src.application.identity.context import IdentityRefused
from src.application.identity.single_sign_on import GroupMapping, sign_in
from src.domain.clock import epoch_seconds
from src.infrastructure.backend.session_cookie import set_session_cookie
from src.infrastructure.identity.login_log import log_login
from src.infrastructure.identity.oidc_client import SignOnRefused, SingleSignOn
from src.infrastructure.identity.runtime import AccessRuntime
from src.infrastructure.rest.contracts.access import SingleSignOnStateResponse
from src.infrastructure.rest.contracts.errors import ApiError, NotConfiguredDetails
from src.infrastructure.rest.dependencies import access_dependency, account_caller, client_address_of
from src.infrastructure.rest.routers._openapi import TAG_ACCESS_SIGN_IN, error_response, media_response

logger = logging.getLogger(__name__)
router = APIRouter(tags=[TAG_ACCESS_SIGN_IN])

#: Where a browser lands when the provider's answer was not accepted. The page says it did not work and
#: offers the login again; why is in the server's log, not in the address bar.
REFUSED_PATH = "/login?sso=refused"


class _ProviderResponse(BaseModel):
    """The provider's authorization response, handed to Authlib for protocol validation."""

    code: str | None = None
    state: str | None = None
    error: str | None = None
    error_description: str | None = None
    error_uri: str | None = None
    iss: str | None = None
    session_state: str | None = None


_REFUSALS: dict[int | str, dict[str, Any]] = {
    409: error_response("This deployment has no single sign-on"),
    422: error_response("The request is not one a browser on its way to or from the provider makes"),
    500: error_response("The server failed"),
}


def _provider(access: AccessRuntime) -> SingleSignOn:
    if access.sso is None:
        raise ApiError(
            409, "not_configured", "This deployment has no single sign-on.",
            NotConfiguredDetails(
                capability="single-sign-on", remedy="Sign in with a password, or ask an administrator.",
            ),
        )
    return access.sso


def _onward(path: str, *cookies: str) -> Response:
    """A page that takes the browser to `path` by itself.

    A page, not a redirect: the session cookie is `SameSite=Strict`, and a browser does not send such a
    cookie on a request that a redirect chain from another site leads to. The provider's redirect is
    one, so answering it with a second redirect would arrive at the application logged out. A page
    loaded here and navigating from here starts a same-site request. The way out to the provider uses
    the same page, so both addresses answer the one kind of thing.
    """
    target = html.escape(path, quote=True)
    page = HTMLResponse(
        f'<!doctype html><meta charset="utf-8"><meta http-equiv="refresh" content="0;url={target}">'
        f'<title>Logging in</title><p><a href="{target}">Continue</a></p>',
        headers={"Cache-Control": "no-store"},
    )
    for cookie in cookies:
        page.headers.append("Set-Cookie", cookie)
    return page


@router.get("/api/access/sso/login", response_class=Response,
            responses={**_REFUSALS, **media_response("text/html", "A page that takes the browser to the provider")},
            summary="Send the browser to the identity provider")
async def begin_single_sign_on(
    request: Request,
    next_path: str | None = Query(default=None, alias="next", description="Where to go once logged in"),
    access: AccessRuntime = Depends(access_dependency),
) -> Response:
    """Starts a login attempt and takes the browser to the provider. Needs no login."""
    provider = _provider(access)
    try:
        address, cookie = await provider.begin(request, next_path)
    except SignOnRefused as refused:
        logger.warning("Single sign-on could not start: %s", refused)
        return _onward(REFUSED_PATH)
    return _onward(address, cookie)


@router.get("/api/access/sso/callback", response_class=Response,
            responses={**_REFUSALS, **media_response("text/html", "A page that takes the browser on")},
            summary="Where the identity provider sends the browser back")
async def complete_single_sign_on(
    request: Request, _response: Annotated[_ProviderResponse, Query()],
    access: AccessRuntime = Depends(access_dependency),
) -> Response:
    """Accepts the provider's answer for the attempt this browser started, once, and logs the account in.

    A GET that starts a session, because the protocol returns the browser by a redirect. What makes it
    safe to answer is not the method: the answer is accepted only together with the attempt cookie of
    the browser that started the attempt, for the state value that attempt sent, a single time.
    """
    provider = _provider(access)
    now = epoch_seconds()
    try:
        who, onward = await provider.finish(request)
        logged_in = sign_in(
            access.accounts, who,
            GroupMapping(
                dict(access.settings.oidc_group_mapping), engagement=access.engagement,
                may_grant_system_administration=access.settings.oidc_may_grant_system_administration,
            ),
            now=now,
        )
    except IdentityRefused as refused:
        log_login("single-sign-on", client=client_address_of(request), account=None, refused=refused.code,
                  detail=str(refused))
        return _onward(REFUSED_PATH, provider.forget_cookie())
    except SignOnRefused as refused:
        log_login("single-sign-on", client=client_address_of(request), account=None, refused="provider_answer_refused",
                  detail=str(refused))
        return _onward(REFUSED_PATH, provider.forget_cookie())
    log_login("single-sign-on", client=client_address_of(request), account=logged_in.principal.id)
    return _onward(
        onward,
        provider.forget_cookie(),
        set_session_cookie(
            access.settings.transport, logged_in.session_id, max_age_seconds=access.settings.session_absolute_seconds,
        ),
    )


@router.get("/admin/api/access/sso", response_model=SingleSignOnStateResponse,
            summary="The identity provider in use, and how far this server's clock is from its own")
async def read_single_sign_on(
    request: Request, access: AccessRuntime = Depends(access_dependency),
) -> dict[str, Any]:
    """For system administrators. An ID token is valid for minutes, so a clock that is off refuses every login;
    the offset shown is this server's clock minus the provider's."""
    account_caller(request, access)
    provider = access.sso
    return {
        "configured": provider is not None,
        "issuer": provider.issuer if provider else None,
        "leeway_seconds": access.settings.oidc_leeway_seconds,
        "server_time": epoch_seconds(),
        "clock_offset_seconds": await provider.clock_offset_seconds() if provider else None,
        "password_login": access.settings.password_login,
    }
