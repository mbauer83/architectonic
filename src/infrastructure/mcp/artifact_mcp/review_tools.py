"""MCP tools for the review of what engagements propose to the enterprise repository.

The same operations as `GET /api/reviews` and its siblings, under the same role check and with the same
refusals: answered on the deployment that holds authority over the enterprise repository, to an enterprise
maintainer, and refused in band as `not_configured` anywhere else.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from mcp.server.mcpserver import MCPServer  # type: ignore[import-not-found]

from src.application.modeling.review_read import review_detail_row, review_list_row, review_position
from src.application.response_shaping import page_body, project_page
from src.domain.paging import PageRequest, page_after
from src.infrastructure.enterprise_review.authority import NoEnterpriseAuthority, reviewed_repository
from src.infrastructure.enterprise_review.reviews import NoSuchReview, read_review, read_reviews
from src.infrastructure.mcp.execution_failure import failure, not_configured
from src.infrastructure.mcp.read_tool_responses import page_size
from src.infrastructure.mcp.tool_annotations import READ_ONLY

_LIST_REVIEWS_DESCRIPTION = (
    "List the reviews of the enterprise repository with anything left to decide: each working branch an "
    "engagement published, as last fetched, oldest submission first, with who proposed it, how many of its "
    "changes stand where (open, moved_upstream, accepted, rejected, upstream), and per change what main says "
    "beside what the branch would make it say. Answered on the deployment that holds authority over the "
    "enterprise repository, to an enterprise maintainer; anywhere else it is refused."
)

_READ_REVIEW_DESCRIPTION = (
    "Read one review of the enterprise repository by its review_id (the branch name without `arch/work-`). "
    "Each change is named by kind and artifact_id, with its standing, its digest (what an accept or reject "
    "must repeat), its fields, what it needs, what needs it, what it moves together with, and blocked_by: why "
    "it cannot be accepted, or null. Also every decision recorded on the review."
)


def _authority() -> Path | dict[str, object]:
    try:
        return reviewed_repository()
    except NoEnterpriseAuthority as elsewhere:
        return not_configured(elsewhere.capability, elsewhere.remedy, str(elsewhere))


def artifact_list_reviews(
    *, limit: int | None = None, cursor: str | None = None, fields: list[str] | None = None,
    repo_root: str | None = None,
) -> dict[str, Any]:
    """`repo_root` is accepted as on every tool and not read: reviews are read in the enterprise repository the
    deployment holds authority over."""
    del repo_root
    root = _authority()
    if not isinstance(root, Path):
        return root
    request = PageRequest(page_size("artifact_list_reviews", limit), cursor)
    cut = page_after(read_reviews(root), key=review_position, limit=request.limit, cursor=request.cursor)
    return project_page({**page_body(cut), "items": [review_list_row(review) for review in cut.items]}, fields)


def artifact_read_review(review_id: str, *, repo_root: str | None = None) -> dict[str, Any]:
    """`repo_root` is accepted as on every tool and not read."""
    del repo_root
    root = _authority()
    if not isinstance(root, Path):
        return root
    try:
        return review_detail_row(read_review(root, review_id))
    except NoSuchReview as missing:
        return failure("not_found", "review_id", str(missing))


def register_review_read_tools(mcp: MCPServer) -> None:
    mcp.tool(
        name="artifact_list_reviews",
        title="Artifact: List Open Enterprise Reviews",
        description=_LIST_REVIEWS_DESCRIPTION,
        annotations=READ_ONLY,
        structured_output=True,
    )(artifact_list_reviews)
    mcp.tool(
        name="artifact_read_review",
        title="Artifact: Read an Enterprise Review",
        description=_READ_REVIEW_DESCRIPTION,
        annotations=READ_ONLY,
        structured_output=True,
    )(artifact_read_review)
