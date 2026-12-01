"""Accounts: a user's own password, and — for a system administrator — every account.

No route here sets another account's password: its holder does, through a link (`access_password_links`).
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, Literal

from fastapi import APIRouter, Depends, Query, Request
from pydantic import Field

from src.application.identity.accounts import (
    change_own_password,
    create_account,
    demote_system_administrator,
    disable_account,
    enable_account,
    make_system_administrator,
    set_account_expiry,
)
from src.application.identity.address_conflicts import conflict_of
from src.application.identity.context import Identity, IdentityRefused
from src.application.identity.ports import IdentityView
from src.application.identity.profile import change_profile
from src.application.identity.records import Account
from src.application.identity.sessions import end_sessions_of
from src.application.identity.system_administrators import system_administrators
from src.application.response_shaping import page_body
from src.domain.clock import epoch_seconds
from src.domain.identity.principal import PrincipalId
from src.domain.paging import page_in_order
from src.infrastructure.identity.runtime import AccessRuntime
from src.infrastructure.rest.contracts.access import AccountChangedResponse, AccountListResponse, AccountResponse
from src.infrastructure.rest.contracts.errors import ApiError, FieldError, ValidationErrorDetails
from src.infrastructure.rest.contracts.identity_refusals import identity_refusal
from src.infrastructure.rest.contracts.wire_shape import Stated
from src.infrastructure.rest.dependencies import access_dependency, account_caller
from src.infrastructure.rest.routers._account_listing import ORDERS, AccountsAsked
from src.infrastructure.rest.routers._identity_preview import PREVIEW, previewed
from src.infrastructure.rest.routers._openapi import TAG_ACCESS_ROLES, error_response
from src.infrastructure.rest.routers._paging import PageQuery

router = APIRouter(tags=[TAG_ACCESS_ROLES])

_PASSWORD = Field(min_length=1, max_length=1024)
_LAST_OWNER: dict[int | str, dict[str, Any]] = {
    404: error_response("No such account"),
    409: error_response("The change would leave the deployment without a system administrator"),
}


class NewAccount(Stated):
    login: str = Field(min_length=1, max_length=256)
    #: Omitted: an account without a password, whose holder sets one through a link or logs in through
    #: single sign-on. Stated: accepted only where `auth.initial_password` is `allowed`, and the holder
    #: must replace it at first login.
    password: str | None = Field(default=None, min_length=1, max_length=1024)
    display_name: str | None = Field(default=None, max_length=256)
    email: str | None = Field(default=None, max_length=320)
    system_administrator: bool = False
    expires_at: int | None = None


class AccountChange(Stated):
    """What to change; a field left out is left as it is."""

    #: `disabled` ends every session and revokes every token of the account, at once.
    state: Literal["active", "disabled"] | None = None
    system_administrator: bool | None = None
    #: When the account stops working; null removes the end.
    expires_at: int | None = None
    #: What the account is called; null removes it. Not for an account of the identity provider.
    display_name: str | None = Field(default=None, max_length=200)
    #: Where a link that sets its password is sent; null removes it. Not for an account of the provider.
    email: str | None = Field(default=None, max_length=300)
    #: True logs the account out of every browser now; its tokens keep working. Disabling does this too.
    end_sessions: Literal[True] | None = None


class OwnPasswordChange(Stated):
    current: str = _PASSWORD
    new: str = _PASSWORD


def _account(view: IdentityView, account: Account, administrators: frozenset[PrincipalId], provider: str | None,
             ) -> dict[str, Any]:
    conflict = conflict_of(view, account)
    return {
        "address_conflict": {"kept": conflict.kept, "provider": conflict.provider, "since": conflict.since}
        if conflict is not None else None,
        "origin": "local" if provider is None else "provider", "provider": provider,
        "id": account.id, "login": account.login, "display_name": account.display_name, "email": account.email,
        "state": account.state, "system_administrator": account.id in administrators, "created_at": account.created_at,
        "disabled_at": account.disabled_at, "expires_at": account.expires_at,
    }


def _read(view: IdentityView, account_id: str, now: int) -> dict[str, Any]:
    account = view.account(PrincipalId(account_id))
    if account is None:
        raise ApiError(404, "not_found", "There is no such account.")
    return _account(view, account, system_administrators(view, now), view.provider_of(account.id))


@router.put("/api/access/password", status_code=204, summary="Change the caller's own password",
            responses={422: error_response("The current password is incorrect, or the new one is not acceptable")})
def replace_own_password(
    body: OwnPasswordChange, request: Request, access: AccessRuntime = Depends(access_dependency),
) -> None:
    """Replace the caller's password. Every session of the account ends, this one included."""
    caller = account_caller(request, access)
    try:
        changed = change_own_password(access.accounts, caller.id, current=body.current, new=body.new)
    except IdentityRefused as refused:
        raise identity_refusal(refused) from refused
    if not changed:
        # Not a 401: the caller is known. A 401 says "log in", and the page would leave for the login page.
        message = "The current password is incorrect."
        raise ApiError(
            422, "validation_error", message,
            ValidationErrorDetails(field_errors=[FieldError(field="current", message=message)]),
        )


@router.get("/admin/api/access/accounts", response_model=AccountListResponse, summary="Every account")
def list_accounts(  # noqa: PLR0913 - one parameter for each thing the list is narrowed and ordered by
    request: Request, page: PageQuery,
    q: str | None = Query(default=None, max_length=200, description="Part of a login, a name or an address"),
    state: Literal["active", "disabled", "purged"] | None = Query(default=None, description="Only this state"),
    sign_in: Literal["local", "provider"] | None = Query(
        default=None, description="Only accounts that log in with a password, or through the identity provider",
    ),
    ending_within_days: int | None = Query(
        default=None, ge=0, le=3660, description="Only accounts that end by themselves within this many days",
    ),
    sort: Literal["id", "login", "created"] = Query(default="id", description="What the list is ordered by"),
    access: AccessRuntime = Depends(access_dependency),
) -> dict[str, Any]:
    """The deployment's accounts, purged ones included (they keep their id), one page at a time.
    For system administrators. `total` counts the accounts asked for."""
    account_caller(request, access)
    now = epoch_seconds()
    with access.accounts.store.reading() as view:
        administrators = system_administrators(view, now)
        providers = view.providers()
        rows = [_account(view, account, administrators, providers.get(account.id)) for account in view.accounts()]
    asked = AccountsAsked(q=q, state=state, sign_in=sign_in, ending_by=_ending_by(now, ending_within_days))
    return page_body(page_in_order([row for row in rows if asked.admits(row)], key=ORDERS[sort], request=page))


def _ending_by(now: int, days: int | None) -> int | None:
    return None if days is None else now + days * 86400


def creating_an_account(
    access: AccessRuntime, actor: PrincipalId, body: NewAccount, account_id: PrincipalId | None = None,
) -> Callable[[Identity], Account]:
    """The making of the account `body` describes, as its route and a list of changes both make it."""
    if body.password is not None and not access.settings.initial_password_allowed:
        message = (
            "An account is created without a password; its holder sets one through a link. "
            "(auth.initial_password: allowed permits a first password that must be replaced at first login.)"
        )
        raise ApiError(
            422, "validation_error", message,
            ValidationErrorDetails(field_errors=[FieldError(field="password", message=message)]),
        )

    def create(identity: Identity) -> Account:
        try:
            return create_account(
                identity, login=body.login, password=body.password, display_name=body.display_name,
                email=body.email, system_administrator=body.system_administrator, expires_at=body.expires_at,
                password_is_initial=True, account_id=account_id, actor=actor, now=epoch_seconds(),
            )
        except IdentityRefused as refused:
            raise identity_refusal(refused) from refused

    return create


@router.post("/admin/api/access/accounts", response_model=AccountResponse, status_code=201,
             summary="Create an account")
def create_an_account(
    body: NewAccount, request: Request, access: AccessRuntime = Depends(access_dependency),
) -> dict[str, Any]:
    """A new account with an id never used before, and no password: ask for a password link next.
    For system administrators."""
    caller = account_caller(request, access)
    account = creating_an_account(access, caller.id, body)(access.accounts)
    with access.accounts.store.reading() as view:
        return _read(view, account.id, epoch_seconds())


@router.patch("/admin/api/access/accounts/{account_id}", response_model=AccountChangedResponse,
              responses=_LAST_OWNER,
              summary="Disable or enable an account, log it out, make or unmake a system administrator, set its end")
def update_an_account(
    account_id: str, body: AccountChange, request: Request, preview: bool = PREVIEW,
    access: AccessRuntime = Depends(access_dependency),
) -> dict[str, Any]:
    """Change the account. Disabling it ends its sessions and revokes its tokens in the same step.

    Refused with 409 where it would leave the deployment without a system administrator. For system
    administrators. With `preview=true` nothing is changed: the account is answered as it is, with what
    the change would take from and give to whom.
    """
    caller = account_caller(request, access)
    target, now = PrincipalId(account_id), epoch_seconds()

    def change(identity: Identity) -> None:
        try:
            if "expires_at" in body.model_fields_set:
                set_account_expiry(identity, target, body.expires_at, now=now)
            if stated := {"display_name", "email"} & body.model_fields_set:
                change_profile(identity, target, **{field: getattr(body, field) for field in stated})
            if body.system_administrator is True:
                make_system_administrator(identity, target, actor=caller.id, now=now)
            if body.system_administrator is False:
                demote_system_administrator(identity, target, actor=caller.id, now=now)
            if body.end_sessions:
                end_sessions_of(identity, target)
            if body.state == "disabled":
                disable_account(identity, target, now=now)
            if body.state == "active":
                enable_account(identity, target, now=now)
        except IdentityRefused as refused:
            raise identity_refusal(refused) from refused

    would_change = None
    if preview:
        would_change = previewed(access, change, named=f"change {account_id} to {body.model_dump_json()}")
    else:
        change(access.accounts)
    with access.accounts.store.reading() as view:
        return {**_read(view, account_id, now), "would_change": would_change}
