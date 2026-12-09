"""MCP tools for the notices an engagement is shown of the rejections of its work: the same operations as
`GET /api/change-notices` and `DELETE /api/change-notices/{notice_id}`."""

from __future__ import annotations

from typing import Any

from mcp.server.mcpserver import MCPServer  # type: ignore[import-not-found]

from src.application.modeling.change_notices import notice_position, notice_row
from src.application.response_shaping import page_body, project_page
from src.domain.paging import PageRequest, page_after
from src.infrastructure.enterprise_review.change_notice_store import NoSuchNotice, clear_notice, shown_notices
from src.infrastructure.mcp.artifact_mcp.context import repo_cached, resolve_repo_roots, roots_key
from src.infrastructure.mcp.artifact_mcp.mutation_registration import register_mutation_tool
from src.infrastructure.mcp.execution_failure import failure
from src.infrastructure.mcp.read_tool_responses import page_size
from src.infrastructure.mcp.tool_annotations import IDEMPOTENT_LOCAL_WRITE, READ_ONLY

_LIST_DESCRIPTION = (
    "List the rejections of this engagement's proposed work it is still shown: one notice per rejection a "
    "reviewer of the enterprise repository made, with who decided, when, the reason, and each artifact named "
    "(rejected_as 'change' for a recorded change, 'promotion' for a promoted artifact). A notice goes when "
    "dismissed (artifact_clear_change_notice) or when it expires (expires_at); the rejected changes keep the "
    "reason in their own records."
)

_CLEAR_DESCRIPTION = (
    "Dismiss a notice of a rejection for this engagement (not only for the caller), answering it as it was. "
    "The rejected changes keep their state and reason."
)


def _repo(repo_root: str | None) -> Any:
    roots = resolve_repo_roots(repo_scope="both", repo_root=repo_root, repo_preset=None, enterprise_root=None)
    return repo_cached(roots_key(roots))


def _engagement() -> str | None:
    from src.infrastructure.rest.routers import _served  # noqa: PLC0415 — the process's served engagement

    served = _served.current()
    return served.name if served is not None else None


def artifact_list_change_notices(
    *, limit: int | None = None, cursor: str | None = None, fields: list[str] | None = None,
    repo_root: str | None = None,
) -> dict[str, Any]:
    request = PageRequest(page_size("artifact_list_change_notices", limit), cursor)
    cut = page_after(shown_notices(_repo(repo_root), _engagement()), key=notice_position, limit=request.limit,
                     cursor=request.cursor)
    return project_page({**page_body(cut), "items": [notice_row(notice) for notice in cut.items]}, fields)


def artifact_clear_change_notice(notice_id: str, *, repo_root: str | None = None) -> dict[str, Any]:
    try:
        return notice_row(clear_notice(_repo(repo_root), _engagement(), notice_id))
    except NoSuchNotice as missing:
        return failure("not_found", "notice_id", str(missing))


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
