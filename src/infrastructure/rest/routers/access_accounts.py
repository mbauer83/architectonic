"""Accounts: a user's own password, and — for a system owner — every account."""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field

from src.application.identity.accounts import (
    change_own_password,
    create_account,
    demote_system_owner,
    disable_account,
    enable_account,
    make_system_owner,
    set_account_expiry,
    set_password,
)
from src.application.identity.context import IdentityRefused
from src.application.identity.owners import system_owners
from src.application.identity.ports import IdentityView
from src.application.identity.records import Account
from src.application.response_shaping import page_body
from src.domain.clock import epoch_seconds
from src.domain.identity.principal import Principal, PrincipalId
from src.domain.paging import page_in_order
from src.infrastructure.identity.runtime import AccessRuntime
from src.infrastructure.rest.contracts.access import AccountListResponse, AccountResponse
from src.infrastructure.rest.contracts.errors import ApiError, NotConfiguredDetails
from src.infrastructure.rest.contracts.identity_refusals import identity_refusal
from src.infrastructure.rest.dependencies import access_dependency, principal_of
from src.infrastructure.rest.routers._openapi import TAG_ACCESS, error_response
from src.infrastructure.rest.routers._paging import PageQuery, row_by_id

router = APIRouter(tags=[TAG_ACCESS])

_PASSWORD = Field(min_length=1, max_length=1024)
_LAST_OWNER: dict[int | str, dict[str, Any]] = {
    404: error_response("No such account"),
    409: error_response("The change would leave the deployment without a system owner"),
}


class NewAccount(BaseModel):
    login: str = Field(min_length=1, max_length=256)
    #: Omitted: an account that cannot log in with a password (it logs in through single sign-on).
    password: str | None = Field(default=None, min_length=1, max_length=1024)
    display_name: str | None = Field(default=None, max_length=256)
    email: str | None = Field(default=None, max_length=320)
    system_owner: bool = False
    expires_at: int | None = None


class AccountChange(BaseModel):
    """What to change; a field left out is left as it is."""

    #: `disabled` ends every session and revokes every token of the account, at once.
    state: Literal["active", "disabled"] | None = None
    system_owner: bool | None = None
    #: When the account stops working; null removes the end.
    expires_at: int | None = None


class NewPassword(BaseModel):
    password: str = _PASSWORD


class OwnPasswordChange(BaseModel):
    current: str = _PASSWORD
    new: str = _PASSWORD


def _caller(request: Request, access: AccessRuntime) -> Principal:
    principal = principal_of(request)
    if access.identity is None or principal is None:
        raise ApiError(
            409, "not_configured", "This backend runs without accounts.",
            NotConfiguredDetails(capability="accounts", remedy="Set auth.mode: required to serve accounts."),
        )
    return principal


def _account(account: Account, owners: frozenset[PrincipalId]) -> dict[str, Any]:
    return {
        "id": account.id, "login": account.login, "display_name": account.display_name, "email": account.email,
        "state": account.state, "system_owner": account.id in owners, "created_at": account.created_at,
        "disabled_at": account.disabled_at, "expires_at": account.expires_at,
    }


def _read(view: IdentityView, account_id: str, now: int) -> dict[str, Any]:
    account = view.account(PrincipalId(account_id))
    if account is None:
        raise ApiError(404, "not_found", "There is no such account.")
    return _account(account, system_owners(view, now))


@router.put("/api/access/password", status_code=204, summary="Change the caller's own password",
            responses={401: error_response("The current password is not right")})
def replace_own_password(
    body: OwnPasswordChange, request: Request, access: AccessRuntime = Depends(access_dependency),
) -> None:
    """Replace the caller's password. Every session of the account ends, this one included."""
    caller = _caller(request, access)
    try:
        changed = change_own_password(access.accounts, caller.id, current=body.current, new=body.new)
    except IdentityRefused as refused:
        raise identity_refusal(refused) from refused
    if not changed:
        raise ApiError(401, "unauthenticated", "The current password is not right.")


@router.get("/admin/api/access/accounts", response_model=AccountListResponse, summary="Every account")
def list_accounts(
    request: Request, page: PageQuery, access: AccessRuntime = Depends(access_dependency),
) -> dict[str, Any]:
    """The deployment's accounts, purged ones included (they keep their id), one page at a time by id.
    For system owners."""
    _caller(request, access)
    now = epoch_seconds()
    with access.accounts.store.reading() as view:
        owners = system_owners(view, now)
        rows = [_account(account, owners) for account in view.accounts()]
    return page_body(page_in_order(rows, key=row_by_id, request=page))


@router.post("/admin/api/access/accounts", response_model=AccountResponse, status_code=201,
             summary="Create an account")
def create_an_account(
    body: NewAccount, request: Request, access: AccessRuntime = Depends(access_dependency),
) -> dict[str, Any]:
    """A new account with an id never used before. For system owners."""
    caller = _caller(request, access)
    now = epoch_seconds()
    try:
        account = create_account(
            access.accounts, login=body.login, password=body.password, display_name=body.display_name,
            email=body.email, system_owner=body.system_owner, expires_at=body.expires_at, actor=caller.id, now=now,
        )
    except IdentityRefused as refused:
        raise identity_refusal(refused) from refused
    with access.accounts.store.reading() as view:
        return _read(view, account.id, now)


@router.patch("/admin/api/access/accounts/{account_id}", response_model=AccountResponse, responses=_LAST_OWNER,
              summary="Disable or enable an account, make or unmake an owner, set its end")
def update_an_account(
    account_id: str, body: AccountChange, request: Request, access: AccessRuntime = Depends(access_dependency),
) -> dict[str, Any]:
    """Change the account. Disabling it ends its sessions and revokes its tokens in the same step.

    Refused with 409 where it would leave the deployment without a system owner. For system owners.
    """
    caller = _caller(request, access)
    identity, target, now = access.accounts, PrincipalId(account_id), epoch_seconds()
    try:
        if "expires_at" in body.model_fields_set:
            set_account_expiry(identity, target, body.expires_at, now=now)
        if body.system_owner is True:
            make_system_owner(identity, target, actor=caller.id, now=now)
        if body.system_owner is False:
            demote_system_owner(identity, target, actor=caller.id, now=now)
        if body.state == "disabled":
            disable_account(identity, target, now=now)
        if body.state == "active":
            enable_account(identity, target, now=now)
    except IdentityRefused as refused:
        raise identity_refusal(refused) from refused
    with identity.store.reading() as view:
        return _read(view, account_id, now)


@router.put("/admin/api/access/accounts/{account_id}/password", status_code=204,
            responses={404: error_response("No such account")}, summary="Set an account's password")
def replace_account_password(
    account_id: str, body: NewPassword, request: Request, access: AccessRuntime = Depends(access_dependency),
) -> None:
    """Give the account a new password. Its sessions end. For system owners."""
    _caller(request, access)
    try:
        set_password(access.accounts, PrincipalId(account_id), body.password)
    except IdentityRefused as refused:
        raise identity_refusal(refused) from refused
