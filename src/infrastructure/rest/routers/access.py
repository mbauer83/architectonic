"""The access surface: logging in and out, and the caller's own access state."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Request, Response
from pydantic import Field

from src.application.access.scope_mask import cell_key
from src.application.identity.context import IdentityRefused
from src.application.identity.login_throttle import FailedSince
from src.application.identity.profile import Profile, change_profile, profile_of
from src.application.identity.records import Notice
from src.application.identity.roles import grants_held_by
from src.application.identity.sessions import LoginRefused, log_in, log_out
from src.application.identity.system_administrators import is_system_administrator
from src.domain.clock import epoch_seconds
from src.domain.identity.password_rule import CONDITIONS, MAXIMUM_LENGTH, MINIMUM_LENGTH
from src.domain.identity.principal import Principal, SessionCredential, TokenCredential
from src.infrastructure.backend._access_startup import readable_engagements
from src.infrastructure.backend.session_cookie import clear_session_cookie, session_id_in, set_session_cookie
from src.infrastructure.identity.login_log import log_login
from src.infrastructure.identity.runtime import AccessRuntime
from src.infrastructure.rest.contracts.access import AccessStateResponse
from src.infrastructure.rest.contracts.errors import ApiError
from src.infrastructure.rest.contracts.identity_refusals import identity_refusal
from src.infrastructure.rest.contracts.wire_shape import Stated
from src.infrastructure.rest.dependencies import access_dependency, account_caller, client_address_of, principal_of
from src.infrastructure.rest.routers import _served
from src.infrastructure.rest.routers._grant_rows import grant_as_shown
from src.infrastructure.rest.routers._openapi import TAG_ACCESS_SIGN_IN, error_response

router = APIRouter(tags=[TAG_ACCESS_SIGN_IN])

_LOGIN_REFUSED = "The e-mail address, name or password is not right, or the account cannot sign in now."


class LoginBody(Stated):
    # Bounded here as well as by the body limit: a password is hashed, and hashing megabytes is the cost.
    #: The account's e-mail address or its login name. An address several accounts share, or one that is
    #: another account's login name, signs in none of them: the account's login name still does.
    login: str = Field(min_length=1, max_length=256)
    password: str = Field(min_length=1, max_length=1024)


def _credential(principal: Principal) -> str:
    match principal.credential:
        case SessionCredential():
            return "session"
        case TokenCredential():
            return "token"
        case _:
            return "implicit"


def _profile(access: AccessRuntime, profile: Profile | None) -> dict[str, Any] | None:
    if profile is None:
        return None
    sso = access.sso
    return {
        "email": profile.email, "origin": "local" if profile.provider is None else "provider",
        "provider": profile.provider,
        "provider_label": sso.label if sso is not None and profile.provider == sso.issuer else None,
        "expires_at": profile.expires_at,
        "groups": [
            {"id": group.id, "name": group.name, "source": group.source, "expires_at": group.expires_at}
            for group in profile.groups
        ],
    }


def _principal(access: AccessRuntime, principal: Principal, now: int) -> dict[str, Any]:
    if access.identity is None:
        local = {"login": None, "display_name": None, "system_administrator": True, "credential": "implicit"}
        return {"id": principal.id, "password_change_required": False, "profile": None, **local}
    with access.identity.store.reading() as view:
        account = view.account(principal.id)
        administers = is_system_administrator(view, principal.id, now)
        profile = profile_of(view, principal.id, now)
    return {
        "profile": _profile(access, profile),
        "id": principal.id,
        "login": account.login if account else None,
        "display_name": account.display_name if account else None,
        "system_administrator": administers,
        "credential": _credential(principal),
        "password_change_required": (
            isinstance(principal.credential, SessionCredential) and principal.credential.password_change_due
        ),
    }


def _state(
    access: AccessRuntime, request: Request, principal: Principal | None, notices: tuple[Notice, ...] = (),
) -> dict[str, Any]:
    readable = readable_engagements(access, principal) if principal is not None else []
    served = _served.current()
    return {
        "mode": access.settings.mode,
        "transport": access.settings.transport,
        "authenticated": principal is not None,
        "principal": _principal(access, principal, epoch_seconds()) if principal is not None else None,
        "client_address": client_address_of(request),
        "notices": [{"at": notice.at, "kind": notice.kind, "detail": notice.detail} for notice in notices],
        "mask": _mask(access, principal) if principal is not None else None,
        "sso": {
            "label": access.sso.label,
            "password_login_for_everyone": access.settings.password_login == "everyone",
        } if access.sso is not None else None,
        "engagements": readable,
        "grants": _own_grants(access, principal),
        # Named only to a reader of it: before sign-in it would tell a stranger which names are served.
        "engagement": served.name if served is not None and served.name in readable else None,
        "password_rule": {
            "minimum_length": MINIMUM_LENGTH, "maximum_length": MAXIMUM_LENGTH, "conditions": list(CONDITIONS),
        },
    }


def _own_grants(access: AccessRuntime, principal: Principal | None) -> dict[str, Any] | None:
    if principal is None or access.identity is None:
        return None

    with access.identity.store.reading() as view:
        held = grants_held_by(view, principal.id, epoch_seconds())
    return {
        "direct": [grant_as_shown(grant) for grant in held.direct],
        "through_groups": [grant_as_shown(grant) for grant in held.through_groups],
    }


def _mask(access: AccessRuntime, principal: Principal) -> dict[str, Any]:
    mask = access.mask_of(principal)
    return {
        "version": mask.key.version,
        "cells": [
            {
                "repository": cell.repository, "space": cell.space, "kind": cell.kind, "type": cell.artifact_type,
                "read": cell in mask.readable, "write": cell in mask.writable,
            }
            for cell in sorted(mask.readable | mask.writable, key=cell_key)
        ],
    }


def _owner_notices(access: AccessRuntime, principal: Principal, now: int) -> tuple[Notice, ...]:
    """What this system administrator has not been told yet; telling them marks it told."""
    with access.accounts.store.writing() as change:
        if not is_system_administrator(change, principal.id, now):
            return ()
        notices = change.notices_unseen_by(principal.id)
        change.mark_notices_seen(principal.id)
    return notices


def _holder_notices(failed: FailedSince | None) -> tuple[Notice, ...]:
    """What an account's holder is told as they sign in: that wrong passwords were tried on it meanwhile."""
    if failed is None:
        return ()
    tries = "1 wrong password was" if failed.count == 1 else f"{failed.count} wrong passwords were"
    detail = (
        f"{tries} tried on your account since you last signed in, the latest from {failed.latest_address}. "
        "If that was not you, change your password and tell an administrator."
    )
    return (Notice(id=0, at=failed.latest_at, kind="wrong-passwords-on-own-account", detail=detail),)


@router.get("/api/access/me", response_model=AccessStateResponse, summary="How the deployment is reached, and who asks")
def read_access_state(request: Request, access: AccessRuntime = Depends(access_dependency)) -> dict[str, Any]:
    """The mode and transport of this deployment, and the caller if there is one. Needs no login."""
    return _state(access, request, principal_of(request))


class OwnProfile(Stated):
    #: What the caller is called; null removes it.
    display_name: str | None = Field(max_length=200)


@router.patch("/api/access/me", response_model=AccessStateResponse, summary="Change what the caller is called",
              responses={409: error_response("The account is the identity provider's, or there are no accounts"),
                         422: error_response("The name is not acceptable")})
def change_own_profile(
    body: OwnProfile, request: Request, access: AccessRuntime = Depends(access_dependency),
) -> dict[str, Any]:
    """Change the caller's own display name. Their address is an administrator's to change: it is where
    a link that sets their password is sent. Not for an account that logs in through the identity
    provider, which says what it is called."""
    caller = account_caller(request, access)
    try:
        change_profile(access.accounts, caller.id, display_name=body.display_name)
    except IdentityRefused as refused:
        raise identity_refusal(refused) from refused
    return _state(access, request, caller)


@router.post(
    "/api/access/session", response_model=AccessStateResponse, summary="Log in",
    responses={401: error_response("The login was refused; the answer does not say why"),
               409: error_response("This backend runs without accounts")},
)
def log_in_to_a_session(
    body: LoginBody, request: Request, response: Response, access: AccessRuntime = Depends(access_dependency),
) -> dict[str, Any]:
    """Start a browser session, signed in by e-mail address or login name. Any session the browser already
    held is ended, whether this sign-in succeeds or not. A refusal says the same whatever went wrong."""
    if access.identity is None:
        raise ApiError(409, "conflict", "This backend runs without accounts; there is nothing to log in to.")
    transport, now, client = access.settings.transport, epoch_seconds(), client_address_of(request)
    logged_in = log_in(
        access.identity, login=body.login, password=body.password, client=client,
        replacing_session_id=session_id_in(request.headers.get("cookie"), transport), now=now,
    )
    if isinstance(logged_in, LoginRefused):
        log_login("password", client=client, account=logged_in.account, refused=logged_in.reason)
        raise ApiError(401, "unauthenticated", _LOGIN_REFUSED, headers={"Set-Cookie": clear_session_cookie(transport)})
    log_login("password", client=client, account=logged_in.principal.id)
    response.headers["Set-Cookie"] = set_session_cookie(
        transport, logged_in.session_id, max_age_seconds=access.settings.session_absolute_seconds,
    )
    told = (*_holder_notices(logged_in.failed_since), *_owner_notices(access, logged_in.principal, now))
    return _state(access, request, logged_in.principal, told)


@router.delete("/api/access/session", status_code=204, summary="Log out")
def log_out_of_the_session(
    request: Request, response: Response, access: AccessRuntime = Depends(access_dependency),
) -> None:
    """End the session this request carries. A request carrying none has nothing to end and is answered alike."""
    transport = access.settings.transport
    session_id = session_id_in(request.headers.get("cookie"), transport)
    if access.identity is not None and session_id:
        log_out(access.identity, session_id)
    response.headers["Set-Cookie"] = clear_session_cookie(transport)
