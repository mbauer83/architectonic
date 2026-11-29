"""What the accounts are called, for whoever administers a place: the list a role is given from.

The list of accounts itself says how each logs in, its address, its state and its end, and is the system
administrators'. An engagement's administrators give roles to accounts too, and need to find them by
name — so this answers the id, the login and the display name, and nothing else, to anyone who
administers the place this address serves.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query, Request

from src.application.response_shaping import page_body
from src.domain.paging import page_in_order
from src.infrastructure.identity.runtime import AccessRuntime
from src.infrastructure.rest.contracts.access_reads import AccountNamePageResponse
from src.infrastructure.rest.dependencies import access_dependency, account_caller
from src.infrastructure.rest.routers._account_listing import ORDERS, mentions
from src.infrastructure.rest.routers._openapi import TAG_ACCESS_ROLES
from src.infrastructure.rest.routers._paging import PageQuery

router = APIRouter(tags=[TAG_ACCESS_ROLES])


@router.get("/admin/api/access/account-names", response_model=AccountNamePageResponse,
            summary="What the accounts are called, to give one a role")
def list_account_names(
    request: Request, page: PageQuery,
    q: str | None = Query(default=None, max_length=200, description="Part of a login or a name"),
    access: AccessRuntime = Depends(access_dependency),
) -> dict[str, Any]:
    """Every account that has a login, by login: its id, login and display name. For anyone who
    administers the engagement this address serves, or the deployment. A purged account has no name
    and is not listed."""
    account_caller(request, access)
    with access.accounts.store.reading() as view:
        rows = [
            {"id": account.id, "login": account.login, "display_name": account.display_name}
            for account in view.accounts()
            if account.login is not None and mentions(q, account.login, account.display_name)
        ]
    return page_body(page_in_order(rows, key=ORDERS["login"], request=page))
