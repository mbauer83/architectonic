"""MCP tool for removing broken global-artifact references: the same operation as
`POST /api/connections/cleanup-broken-refs`, over the same owner (`cleanup_broken_refs`) and with its answer."""

from __future__ import annotations

from mcp.server.mcpserver import MCPServer  # type: ignore[import-not-found]

from src.infrastructure.mcp.artifact_mcp.context import (
    refresh_caches_for_repo,
    resolve_enterprise_repo_root,
    resolve_repo_root,
)
from src.infrastructure.mcp.artifact_mcp.mutation_registration import register_mutation_tool
from src.infrastructure.mcp.execution_failure import failure
from src.infrastructure.mcp.tool_annotations import DESTRUCTIVE_LOCAL_WRITE
from src.infrastructure.write.artifact_write.cleanup_broken_refs import (
    EnterpriseCheckoutBehind,
    cleanup_answer,
    cleanup_broken_refs,
)

_DESCRIPTION = (
    "Find and remove broken global-artifact references in the engagement: references to an enterprise entity, "
    "document or diagram the enterprise no longer holds, read as the verifier reads them. For each broken "
    "reference the relations that name it are removed, then the reference itself. dry_run (the default) answers "
    "the plan and changes nothing; pass dry_run=false to carry it out. The answer: dry_run echoed, broken_grfs, "
    "actions (action 'remove_connection' | 'delete_outgoing' | 'delete_grf', path, detail), executed, errors, "
    "enterprise_behind, and awaiting_take_back — references that stand for a rejected promotion that can still "
    "be taken back (artifact_take_back_promotions), which are kept. Refused (conflict), the dry run too, while "
    "the enterprise checkout is behind its remote: a reference to what only the remote holds reads as broken "
    "there. Update the enterprise copy first."
)


def _engagement_name() -> str | None:
    from src.infrastructure.rest.routers import _served  # noqa: PLC0415 — the process's served engagement

    served = _served.current()
    return served.name if served is not None else None


def artifact_cleanup_broken_references(
    *, dry_run: bool = True, repo_root: str | None = None, enterprise_root: str | None = None,
) -> dict[str, object]:
    # The notices are the review flow's, which is built on the write package: asked for where the tool is put
    # together, as the route and the command do.
    from src.infrastructure.enterprise_review.change_notice_store import awaiting_take_back_in  # noqa: PLC0415

    engagement = resolve_repo_root(repo_root=repo_root, repo_preset=None)
    enterprise = resolve_enterprise_repo_root(enterprise_root=enterprise_root)
    try:
        report = cleanup_broken_refs(
            engagement, enterprise, dry_run=dry_run,
            awaiting_take_back=awaiting_take_back_in(engagement, enterprise, _engagement_name()),
        )
    except EnterpriseCheckoutBehind as refused:
        return failure("conflict", "dry_run", str(refused))
    if report.executed:
        refresh_caches_for_repo(engagement)
    return cleanup_answer(report, dry_run=dry_run)


def register_cleanup_tools(mcp: MCPServer) -> None:
    register_mutation_tool(
        mcp, artifact_cleanup_broken_references, name="artifact_cleanup_broken_references",
        title="Artifact: Clean Up Broken References", description=_DESCRIPTION, annotations=DESTRUCTIVE_LOCAL_WRITE,
    )
