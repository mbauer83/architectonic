"""MCP tools for the review of what engagements propose to the enterprise repository.

The same operations as `GET /api/reviews` and its siblings, under the same role check and with the same
refusals: answered to an enterprise maintainer on a deployment that can carry a review out, and refused in band as
`not_configured`, naming what is missing, on one that cannot (`authority`).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from mcp.server.mcpserver import MCPServer  # type: ignore[import-not-found]

from src.application.modeling.review_read import review_detail_row, review_list_row, review_position
from src.application.modeling.review_refusal import ReviewRefused
from src.application.response_shaping import page_body, project_page
from src.domain.paging import PageRequest, page_after
from src.infrastructure.enterprise_review.authority import ReviewNotPossibleHere, reviewed_repository
from src.infrastructure.enterprise_review.decision_rows import accept_row, chosen_changes, reject_row
from src.infrastructure.enterprise_review.review_accept import accept_changes
from src.infrastructure.enterprise_review.review_reject import reject_changes
from src.infrastructure.enterprise_review.reviews import NoSuchReview, read_review, read_reviews
from src.infrastructure.mcp.artifact_mcp.mutation_registration import register_mutation_tool
from src.infrastructure.mcp.execution_failure import failure, not_configured
from src.infrastructure.mcp.read_tool_responses import page_size
from src.infrastructure.mcp.refusal_details import ReviewConcernDetail, ReviewRefusalDetails
from src.infrastructure.mcp.tool_annotations import OPEN_WORLD_WRITE, READ_ONLY

_LIST_REVIEWS_DESCRIPTION = (
    "List the reviews of the enterprise repository with anything left to decide: each working branch an "
    "engagement published, as last fetched, oldest submission first, with who proposed it, how many of its "
    "changes stand where (open, moved_upstream, accepted, rejected, upstream), and per change what main says "
    "beside what the branch would make it say. Answered to an enterprise maintainer (the enterprise-maintainer "
    "role; on an installation without accounts, its one user) on a deployment whose enterprise repository is a "
    "clone with an origin remote; elsewhere refused as not_configured, naming the missing capability and remedy."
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
    except ReviewNotPossibleHere as missing:
        return not_configured(missing.capability, missing.remedy, str(missing))


def artifact_list_reviews(
    *, limit: int | None = None, cursor: str | None = None, fields: list[str] | None = None,
    repo_root: str | None = None,
) -> dict[str, Any]:
    """`repo_root` is accepted as on every tool and not read: reviews are read in the deployment's enterprise
    repository."""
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


_ACCEPT_DESCRIPTION = (
    "Accept changes of an enterprise review into the enterprise repository's main: one new commit, verified as "
    "every enterprise save is, pushed without force, and recorded as a decision. changes: the changes chosen, "
    "each {kind, artifact_id, digest} as artifact_read_review answered them; a change whose digest moved since "
    "is refused (review_moved). include_needed (default false): also take what the chosen changes need; "
    "without it a selection missing a need is refused naming it (needs_missing). note: said in the commit. "
    "dry_run: build and verify, push and record nothing. An entity is decided with the relations it owns: "
    "accepting it while one of its open relations is left out is refused naming the relation (relation_split); "
    "accept the relation too, leave both for the rejection, or name it in drop_relations ({kind, artifact_id, "
    "digest}) to reject it in the same act — the answer and the proposer's notice name it. Refusals: not_open, "
    "needs_rejected, relation_split, not_droppable, does_not_verify, main_moved."
)

_REJECT_DESCRIPTION = (
    "Reject everything left open on an enterprise review, with a reason the proposing engagement is shown. "
    "remainder: every open change as artifact_read_review answered it ({kind, artifact_id, digest}); anything "
    "else is refused (remainder_mismatch). reason: required (reason_required). The branch, with nothing left "
    "open, is deleted."
)


def _refused(refused: ReviewRefused) -> dict[str, object]:
    concerns = [
        ReviewConcernDetail(
            kind=one.key.kind if one.key else None, artifact_id=one.key.artifact_id if one.key else None,
            said=one.said,
        )
        for one in refused.concerns
    ]
    return failure(refused.code, "changes", refused.message, ReviewRefusalDetails(concerns=concerns))


def artifact_accept_changes(
    review_id: str, changes: list[dict[str, str]], *, include_needed: bool = False, note: str = "",
    dry_run: bool = False, drop_relations: list[dict[str, str]] | None = None, repo_root: str | None = None,
) -> dict[str, Any]:
    """`repo_root` is accepted as on every tool and not read."""
    del repo_root
    root = _authority()
    if not isinstance(root, Path):
        return root
    try:
        return accept_row(accept_changes(
            root, review_id, chosen_changes(changes), include_needed=include_needed, note=note, dry_run=dry_run,
            drop=chosen_changes(drop_relations or ()),
        ))
    except ReviewRefused as refused:
        return _refused(refused)
    except NoSuchReview as missing:
        return failure("not_found", "review_id", str(missing))


def artifact_reject_changes(
    review_id: str, remainder: list[dict[str, str]], reason: str, *, repo_root: str | None = None,
) -> dict[str, Any]:
    """`repo_root` is accepted as on every tool and not read."""
    del repo_root
    root = _authority()
    if not isinstance(root, Path):
        return root
    try:
        return reject_row(reject_changes(root, review_id, chosen_changes(remainder), reason=reason))
    except ReviewRefused as refused:
        return _refused(refused)
    except NoSuchReview as missing:
        return failure("not_found", "review_id", str(missing))


def register_review_write_tools(mcp: MCPServer) -> None:
    register_mutation_tool(
        mcp, artifact_accept_changes, name="artifact_accept_changes",
        title="Artifact: Accept Changes of an Enterprise Review", description=_ACCEPT_DESCRIPTION,
        # Open-world: it pushes to the enterprise remote's main, which is not this machine's to undo.
        annotations=OPEN_WORLD_WRITE,
    )
    register_mutation_tool(
        mcp, artifact_reject_changes, name="artifact_reject_changes",
        title="Artifact: Reject What Is Left Open on an Enterprise Review", description=_REJECT_DESCRIPTION,
        annotations=OPEN_WORLD_WRITE,
    )
