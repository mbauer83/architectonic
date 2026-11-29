"""`preview=true` on a change of identity: the change answered as what it would do, and not made.

A preview is a mode of the change it previews, not a route beside it: the same address, the same
decision, the same refusals — and the answer says who would gain and who would lose what.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Any

from fastapi import Query
from fastapi.responses import JSONResponse, Response

from src.application.access.activation import MaskChange
from src.application.access.identity_change_preview import preview_of
from src.application.identity.context import Identity
from src.domain.clock import epoch_seconds
from src.infrastructure.identity.runtime import AccessRuntime
from src.infrastructure.rest.contracts.access import IdentityChangePreviewResponse

#: How many gained and lost entries an answer lists; the totals count all of them.
SHOWN = 500

PREVIEW = Query(
    default=False,
    description="Answer what the change would take from and give to whom, and change nothing",
)
#: What a route that answers nothing declares beside its 204: the preview.
PREVIEWED: dict[int | str, dict[str, Any]] = {
    200: {"model": IdentityChangePreviewResponse, "description": "What the change would do; nothing was changed"},
}


def changes_as_shown(changes: Sequence[MaskChange]) -> list[dict[str, Any]]:
    return [
        {
            "subject": change.subject, "repository": change.cell.repository, "space": change.cell.space,
            "kind": change.cell.kind, "type": change.cell.artifact_type, "action": change.action,
        }
        for change in changes[:SHOWN]
    ]


def previewed(access: AccessRuntime, make: Callable[[Identity], object], *, named: str) -> dict[str, Any]:
    """What `make` would change in what each account is permitted, in every engagement served."""
    shown = preview_of(
        access.accounts, make, named=named, engine=access.authorizer, cells=access.grid_everywhere(),
        now=epoch_seconds(),
    )
    return {
        "gained": changes_as_shown(shown.gained), "lost": changes_as_shown(shown.lost),
        "gained_total": len(shown.gained), "lost_total": len(shown.lost), "digest": shown.digest,
    }


def made_or_previewed(
    access: AccessRuntime, make: Callable[[Identity], object], *, preview: bool, named: str,
) -> Response:
    """Make the change and answer nothing, or — asked for a preview — answer what it would do. `make`
    raises what the change would raise in either mode."""
    if preview:
        return JSONResponse(previewed(access, make, named=named))
    make(access.accounts)
    return Response(status_code=204)
