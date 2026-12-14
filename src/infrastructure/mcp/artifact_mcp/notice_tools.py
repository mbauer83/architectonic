"""MCP tools for the notices an engagement is shown of the rejections of its work: the same operations as
`GET /api/change-notices`, `DELETE /api/change-notices/{notice_id}` and
`POST /api/change-notices/{notice_id}/take-back`."""

from __future__ import annotations

from typing import Any

from mcp.server.mcpserver import MCPServer  # type: ignore[import-not-found]

from src.application.modeling.change_notices import notice_position
from src.application.response_shaping import page_body, project_page
from src.domain.paging import PageRequest, page_after
from src.infrastructure.enterprise_review.change_notice_store import (
    NoSuchNotice,
    NothingToTakeBack,
    clear_notice,
    listed_notices,
    take_back_notice,
)
from src.infrastructure.mcp.artifact_mcp.context import repo_cached, resolve_repo_roots, roots_key
from src.infrastructure.mcp.artifact_mcp.mutation_registration import register_mutation_tool
from src.infrastructure.mcp.execution_failure import failure
from src.infrastructure.mcp.read_tool_responses import page_size
from src.infrastructure.mcp.tool_annotations import DESTRUCTIVE_LOCAL_WRITE, IDEMPOTENT_LOCAL_WRITE, READ_ONLY

_LIST_DESCRIPTION = (
    "List the rejections of this engagement's proposed work it is still shown: one notice per rejection a "
    "reviewer of the enterprise repository made, with who decided, when, the reason, and each artifact named "
    "(rejected_as 'change' for a recorded change, 'promotion' for a promoted artifact). A notice goes when "
    "dismissed (artifact_clear_change_notice) or when it expires (expires_at); the rejected changes keep the "
    "reason in their own records. with_take_back_left=true also lists each dismissed or expired notice whose "
    "promotions can still be taken back, with shown false. take_back_left says whether any promotion a notice "
    "names can still be taken back (artifact_take_back_promotions)."
)

_CLEAR_DESCRIPTION = (
    "Dismiss a notice of a rejection for this engagement (not only for the caller), answering it as it was. "
    "The rejected changes keep their state and reason, and its promotions can still be taken back "
    "(artifact_take_back_promotions) under the same notice_id."
)


_TAKE_BACK_DESCRIPTION = (
    "Take the rejected promotions a notice names back into this engagement, all of them in one act; the notice "
    "may be shown, dismissed or expired. Each "
    "artifact (rejected_as 'promotion' in artifact_list_change_notices) is restored from the rejected branch to "
    "where it lay before it was promoted, with the relations it had then: a relation that was stored with "
    "another engagement entity comes home, an association that stood for a downgraded relation is replaced by "
    "the relation itself, a relation left behind returns. Relations that named the reference name the artifact "
    "again, and the reference is removed. dry_run (the default) answers what would happen, verified, and "
    "changes nothing; pass dry_run=false to carry it out. The answer lists taken_back (restored_to, origin "
    "'recorded' | 'history' | 'enterprise_path', relations_restored, stand_ins_removed, not_restored with the "
    "reason for each), skipped with the reason for each, verification_errors, any of which undoes the act, and "
    "notice_dismissed: true where every artifact the notice names is taken back, so the notice goes with the "
    "act (in a dry run: would go) and need not be dismissed. Refused with 'conflict' where the notice names "
    "promotions and none is left to take back (take_back_left false in artifact_list_change_notices): each was "
    "taken back already, or the engagement holds the artifact by a later promotion."
)


def _repo(repo_root: str | None) -> Any:
    roots = resolve_repo_roots(repo_scope="both", repo_root=repo_root, repo_preset=None, enterprise_root=None)
    return repo_cached(roots_key(roots))


def _engagement() -> str | None:
    from src.infrastructure.rest.routers import _served  # noqa: PLC0415 — the process's served engagement

    served = _served.current()
    return served.name if served is not None else None


def artifact_list_change_notices(
    *, with_take_back_left: bool = False, limit: int | None = None, cursor: str | None = None,
    fields: list[str] | None = None, repo_root: str | None = None,
) -> dict[str, Any]:
    request = PageRequest(page_size("artifact_list_change_notices", limit), cursor)
    listed = listed_notices(_repo(repo_root), _engagement(), with_take_back_left=with_take_back_left)
    cut = page_after(listed, key=lambda one: notice_position(one.notice), limit=request.limit, cursor=request.cursor)
    return project_page(
        {**page_body(cut), "items": [one.row() for one in cut.items]}, fields,
    )


def artifact_clear_change_notice(notice_id: str, *, repo_root: str | None = None) -> dict[str, Any]:
    try:
        return clear_notice(_repo(repo_root), _engagement(), notice_id).row()
    except NoSuchNotice as missing:
        return failure("not_found", "notice_id", str(missing))


def artifact_take_back_promotions(
    notice_id: str, *, dry_run: bool = True, repo_root: str | None = None, enterprise_root: str | None = None,
) -> dict[str, Any]:
    del enterprise_root  # read by the mutation manifest, which names both repositories the act writes
    try:
        return take_back_notice(_repo(repo_root), _engagement(), notice_id, dry_run=dry_run).row()
    except NoSuchNotice as missing:
        return failure("not_found", "notice_id", str(missing))
    except NothingToTakeBack as nothing:
        return failure("conflict", "notice_id", str(nothing))
    except ValueError as refused:
        return failure("validation_error", "notice_id", str(refused))


def register_notice_read_tools(mcp: MCPServer) -> None:
    mcp.tool(
        name="artifact_list_change_notices", title="Artifact: List Notices of Rejected Work",
        description=_LIST_DESCRIPTION, annotations=READ_ONLY, structured_output=True,
    )(artifact_list_change_notices)


def register_notice_write_tools(mcp: MCPServer) -> None:
    register_mutation_tool(
        mcp, artifact_clear_change_notice, name="artifact_clear_change_notice",
        title="Artifact: Dismiss a Notice of Rejected Work", description=_CLEAR_DESCRIPTION,
        annotations=IDEMPOTENT_LOCAL_WRITE,
    )
    register_mutation_tool(
        mcp, artifact_take_back_promotions, name="artifact_take_back_promotions",
        title="Artifact: Take Rejected Promotions Back", description=_TAKE_BACK_DESCRIPTION,
        annotations=DESTRUCTIVE_LOCAL_WRITE,
    )
