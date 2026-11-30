"""What was changed in who may do what, newest first, for whoever administers where it happened.

Undoing one is not a route of its own: the page builds the inverse changes and sends them to the list of
changes (`POST /admin/api/access/changes`), previewed first, so an undoing is decided and recorded as
what it is.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query, Request

from src.application.identity.change_history import ChangeRecord, ChangesAsked, identity_changes
from src.application.response_shaping import page_body
from src.domain.paging import SortKey, page_in_order
from src.infrastructure.identity.runtime import AccessRuntime
from src.infrastructure.rest.contracts.access_reads import IdentityChangeRecordPageResponse
from src.infrastructure.rest.dependencies import access_dependency, account_caller
from src.infrastructure.rest.routers._access_authority import administers
from src.infrastructure.rest.routers._openapi import TAG_ACCESS_ROLES
from src.infrastructure.rest.routers._paging import PageQuery

router = APIRouter(tags=[TAG_ACCESS_ROLES])


def _row(change: ChangeRecord) -> dict[str, Any]:
    role = change.is_a_role
    return {
        "id": change.id, "at": change.at, "kind": change.kind, "by": change.by, "subject": dict(change.subject),
        "engagement": change.place.engagement if role else None, "space": change.place.space if role else None,
        "expires_at": change.expires_at, "batch": change.batch,
    }


def _newest_first(row: dict[str, Any]) -> SortKey:
    """A row's place where the latest change comes first; its id breaks a tie within one second."""
    return (f"{10**12 - int(row['at']):013d}", str(row["id"]))


@router.get("/admin/api/access/changes", response_model=IdentityChangeRecordPageResponse,
            summary="What was changed in who may do what, newest first")
def list_identity_changes(  # noqa: PLR0913 - one parameter for each thing the history is narrowed by
    request: Request, page: PageQuery,
    kind: str | None = Query(default=None, max_length=64, description="Only changes of this kind"),
    subject: str | None = Query(
        default=None, max_length=200, description="Only changes about this account, group, token or grant, by id",
    ),
    since: int | None = Query(default=None, ge=0, alias="from", description="From this POSIX second on"),
    until: int | None = Query(default=None, ge=0, alias="to", description="Before this POSIX second"),
    access: AccessRuntime = Depends(access_dependency),
) -> dict[str, Any]:
    """Roles given and taken, with who did it; memberships; accounts disabled, enabled and purged; tokens
    and client grants ended; password links; restores. Each change is shown to whoever administers the
    place it happened in: a role's scope, a membership's group's engagement, and — for everything about an
    account, a token, a grant or the store — the deployment. `total` counts the changes asked for."""
    caller = account_caller(request, access)
    theirs = administers(access, caller, "access_list_identity_changes")
    changes = identity_changes(access.accounts, ChangesAsked(kind=kind, subject=subject, since=since, until=until))
    with access.accounts.store.reading() as view:
        rows = [_row(change) for change in changes if theirs(view, change.place)]
    return page_body(page_in_order(rows, key=_newest_first, request=page))
