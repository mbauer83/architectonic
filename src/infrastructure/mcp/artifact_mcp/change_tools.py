"""MCP tools for the local changes this repository is holding.

Editing an artifact the engagement does not own records a change against it instead of writing. An
agent editing promoted content needs the same two things a person does: to see what it is holding,
and to take one back. Without them a recorded change is something that happens to a session and
never appears again.
"""

from __future__ import annotations

from typing import Any

from mcp.server.mcpserver import MCPServer  # type: ignore[import-not-found]

from src.application.modeling.change_overview import change_row, changes_page
from src.application.modeling.proposed_change import (
    PROPOSED_CHANGE_TYPE,
)
from src.application.response_shaping import page_body, project_page
from src.domain.paging import PageRequest
from src.infrastructure.mcp.artifact_mcp.context import (
    authoritative_callbacks_for,
    registry_cached,
    repo_cached,
    resolve_repo_roots,
    roots_key,
    verifier_for,
)
from src.infrastructure.mcp.artifact_mcp.mutation_registration import register_mutation_tool
from src.infrastructure.mcp.read_tool_responses import FIELDS_HINT, page_size
from src.infrastructure.mcp.tool_annotations import (
    DESTRUCTIVE_LOCAL_WRITE,
    OPEN_WORLD_WRITE,
    READ_ONLY,
)

_LIST_DESCRIPTION = (
    "List the local changes this repository is holding: edits to artifacts promoted to the "
    "enterprise repository, which cannot be written here and are recorded as local changes "
    "instead. Each row names the artifact by name and by the local reference that stands for it — "
    "the enterprise id is what the change is against, not something this repository can open. "
    "\n\nstate: 'draft' has been put to nobody yet; 'submitted' is under review. "
    "\n\ncondition: 'stale' means the enterprise artifact has moved since the change was written; "
    "divergence then carries, per field, what the change asks for and what the artifact says now."
    "\n\nOne page at a time, by the changed artifact's name: limit per answer (default 50, at most "
    "200); total counts every change, and next_cursor, when not null, is passed back as cursor. "
    + FIELDS_HINT
)

_DISCARD_DESCRIPTION = (
    "Take back a local change, naming it by its own artifact_id (from artifact_list_changes) — an "
    "artifact may carry more than one. The record is kept in a terminal state rather than deleted: "
    "a submitted change has been seen by someone, and its disappearance would be indistinguishable "
    "from it never having existed. A change that has already ended is refused, not re-ended."
)


def _repo_for(repo_root: str | None):  # noqa: ANN202 — the repository type is the caller's concern
    roots = resolve_repo_roots(
        repo_scope="engagement", repo_root=repo_root, repo_preset=None, enterprise_root=None
    )
    return roots[0], repo_cached(roots_key(roots))


def artifact_list_changes(
    *, repo_root: str | None = None, limit: int | None = None, cursor: str | None = None,
    fields: list[str] | None = None,
) -> dict[str, Any]:
    _root, repo = _repo_for(repo_root)
    cut = changes_page(repo, PageRequest(page_size("artifact_list_changes", limit), cursor))
    return project_page({**page_body(cut), "items": [change_row(change) for change in cut.items]}, fields)


def artifact_discard_change(*, artifact_id: str, repo_root: str | None = None) -> dict[str, Any]:
    from src.infrastructure.write.artifact_write.proposal_lifecycle import (  # noqa: PLC0415
        discard_change,
    )

    root, repo = _repo_for(repo_root)
    enterprise = repo.enterprise_root
    mutation_context, clear_repo_caches = authoritative_callbacks_for(root)
    path, discarded = discard_change(repo, artifact_id=artifact_id, enterprise_root=enterprise)
    if discarded:
        clear_repo_caches(path)
        mutation_context.finalize()
    return {"artifact_id": artifact_id, "discarded": discarded, "state": "abandoned"}


_REBASE_DESCRIPTION = (
    "Bring a local change onto the enterprise artifact as it stands now, naming it by its own "
    "artifact_id (from artifact_list_changes). The enterprise branch moves while changes wait, so a "
    "stale change is the ordinary case rather than an error — this is the remedy for it. "
    "\n\nThe change is re-applied in a throwaway worktree and judged by the real verifier, so "
    "nothing is attempted where it can be seen. Three outcomes: 'clean' — it still applies, and the "
    "change now records the revision it was proven against; 'superseded' — the artifact already says "
    "what it asked, so discard it; 'conflicting' — the verifier's refusal, verbatim, and nothing was "
    "written. Requires both repositories to be mounted; there is nothing to rebase onto otherwise. "
    "\n\nWhere the change has already been submitted, a clean rebase also opens a replacement "
    "review branch on the current head, publishes it and retires the one it replaces — the branch "
    "is what a reviewer reads, and rewriting it would change the commits under them silently."
)


def artifact_rebase_change(
    *, artifact_id: str, repo_root: str | None = None, enterprise_root: str | None = None
) -> dict[str, Any]:
    from src.infrastructure.write.artifact_write.change_rebase_op import (  # noqa: PLC0415
        RebaseUnavailable,
        rebase_changes,
    )

    roots = resolve_repo_roots(
        repo_scope="both", repo_root=repo_root, repo_preset=None, enterprise_root=enterprise_root
    )
    key = roots_key(roots)
    root, enterprise = roots[0], roots[1]
    repo = repo_cached(key)
    proposal = _live_change(repo, artifact_id)
    mutation_context, clear_repo_caches = authoritative_callbacks_for(root)
    try:
        report = rebase_changes(
            (proposal,), enterprise_root=enterprise, repo=repo, registry=registry_cached(key),
            verifier=verifier_for(key, include_registry=True), clear_repo_caches=clear_repo_caches,
        )
    except RebaseUnavailable as refused:
        raise ValueError(str(refused)) from refused
    if report.restamped:
        restamped = repo.get_entity(artifact_id)
        clear_repo_caches(restamped.path if restamped is not None else root)
        mutation_context.finalize()
    return {
        "changes": [
            {
                "artifact_id": classified.proposal_id,
                "target_id": classified.target_id,
                "outcome": classified.outcome,
                "reason": classified.reason,
                "restamped": classified.proposal_id in report.restamped,
            }
            for classified in report.rehearsed.changes
        ],
        "summary": report.summary(),
    }


_SUBMIT_DESCRIPTION = (
    "Submit local changes for review upstream, naming them by their own artifact_ids (from "
    "artifact_list_changes) in the order they are to be replayed. The order is part of the command: "
    "where two changes touch one artifact, whichever replays second decides the result. "
    "\n\nThe recorded edits are re-applied to the enterprise repository, committed on its working "
    "branch and pushed, and the changes are marked submitted only once the remote confirms the "
    "branch. Refused, with nothing submitted, when a change no longer applies — rebase it first — "
    "when two of them write the same field of one artifact, when the enterprise repository has "
    "unsaved work that the commit would publish alongside, and when replaying them alters nothing. "
    "Requires both repositories to be mounted."
)


def artifact_submit_changes(
    *,
    artifact_ids: list[str],
    repo_root: str | None = None,
    enterprise_root: str | None = None,
) -> dict[str, Any]:
    from src.infrastructure.git.credential_refusal import GitCredentialsRequired  # noqa: PLC0415
    from src.infrastructure.mcp.execution_failure import git_credentials_refusal  # noqa: PLC0415
    from src.infrastructure.write.artifact_write.change_submission import (  # noqa: PLC0415
        SubmissionUnavailable,
        submit_changes,
    )

    roots = resolve_repo_roots(
        repo_scope="both", repo_root=repo_root, repo_preset=None, enterprise_root=enterprise_root
    )
    key = roots_key(roots)
    engagement, enterprise = roots[0], roots[1]
    mutation_context, clear_repo_caches = authoritative_callbacks_for(engagement)
    try:
        report = submit_changes(
            artifact_ids,
            repo=repo_cached(key),
            enterprise_root=enterprise,
            registry=registry_cached(key),
            verifier=verifier_for(key, include_registry=True),
            clear_repo_caches=clear_repo_caches,
        )
    except SubmissionUnavailable as refused:
        raise ValueError(str(refused)) from refused
    except GitCredentialsRequired as refused:
        raise ValueError(git_credentials_refusal(refused)) from refused
    mutation_context.finalize()
    return {
        "branch": report.branch,
        "commit": report.commit,
        "submitted": list(report.submitted),
        "pushed_now": report.pushed_now,
        "summary": (
            f"{len(report.submitted)} change"
            f"{'' if len(report.submitted) == 1 else 's'} submitted on '{report.branch}'."
        ),
    }


def _live_change(repo: Any, artifact_id: str):  # noqa: ANN202 — the proposal type is the caller's concern
    """The change this operation is about, through the one decoder of a change record."""
    from src.application.modeling.proposal_standing import pending_proposals  # noqa: PLC0415

    for proposals in pending_proposals(repo.list_entities(artifact_type=PROPOSED_CHANGE_TYPE)).values():
        for proposal in proposals:
            if proposal.proposal_id == artifact_id:
                return proposal
    raise ValueError(f"There is no live change '{artifact_id}' in this repository.")


def register_change_read_tools(mcp: MCPServer) -> None:
    mcp.tool(
        name="artifact_list_changes",
        title="Artifact: List Local Changes",
        description=_LIST_DESCRIPTION,
        annotations=READ_ONLY,
        structured_output=True,
    )(artifact_list_changes)


def register_change_write_tools(mcp: MCPServer) -> None:
    register_mutation_tool(
        mcp,
        artifact_discard_change,
        name="artifact_discard_change",
        title="Artifact: Discard a Local Change",
        description=_DISCARD_DESCRIPTION,
        annotations=DESTRUCTIVE_LOCAL_WRITE,
    )
    register_mutation_tool(
        mcp,
        artifact_rebase_change,
        name="artifact_rebase_change",
        title="Artifact: Rebase a Local Change",
        description=_REBASE_DESCRIPTION,
        # Open-world: rebasing a change already under review publishes its replacement branch.
        annotations=OPEN_WORLD_WRITE,
    )
    register_mutation_tool(
        mcp,
        artifact_submit_changes,
        name="artifact_submit_changes",
        title="Artifact: Submit Local Changes for Review",
        description=_SUBMIT_DESCRIPTION,
        # Open-world: it pushes to a shared remote, which is not this machine's to undo. The other
        # change tools are local — a rebase's replay happens in a worktree that goes with the block.
        annotations=OPEN_WORLD_WRITE,
    )


_LIST_REVIEWS_DESCRIPTION = (
    "List the open reviews of the enterprise repository: each review branch an engagement published, as last "
    "fetched, and per artifact it adds, changes or removes what upstream says beside what the branch would make "
    "it say. Answered on the deployment that holds authority over the enterprise repository, to an enterprise "
    "maintainer; anywhere else it is refused."
)


def artifact_list_reviews(
    *, limit: int | None = None, cursor: str | None = None, fields: list[str] | None = None,
    repo_root: str | None = None,
) -> dict[str, Any]:
    """`repo_root` is accepted as on every tool and not read: reviews are read in the enterprise repository the
    deployment holds authority over."""
    del repo_root
    from src.application.modeling.enterprise_review import review_position, review_row  # noqa: PLC0415
    from src.domain.paging import page_after  # noqa: PLC0415
    from src.infrastructure.enterprise_review.authority import (  # noqa: PLC0415
        NoEnterpriseAuthority,
        reviewed_repository,
    )
    from src.infrastructure.enterprise_review.open_reviews import open_reviews  # noqa: PLC0415
    from src.infrastructure.mcp.execution_failure import not_configured  # noqa: PLC0415

    try:
        root = reviewed_repository()
    except NoEnterpriseAuthority as elsewhere:
        return not_configured(elsewhere.capability, elsewhere.remedy, str(elsewhere))
    request = PageRequest(page_size("artifact_list_reviews", limit), cursor)
    cut = page_after(open_reviews(root), key=review_position, limit=request.limit, cursor=request.cursor)
    return project_page({**page_body(cut), "items": [review_row(review) for review in cut.items]}, fields)


def register_review_read_tools(mcp: MCPServer) -> None:
    mcp.tool(
        name="artifact_list_reviews",
        title="Artifact: List Open Enterprise Reviews",
        description=_LIST_REVIEWS_DESCRIPTION,
        annotations=READ_ONLY,
        structured_output=True,
    )(artifact_list_reviews)
