"""Manifest-required registration for MCP mutation tools.

Every mutating MCP tool registers exclusively through ``register_mutation_tool``,
which requires a manifest row (declared intents + a per-call request builder) and
installs the AuthorizedMutationExecutor around the tool body — an unmanifested
mutator cannot register, so policy coverage is structural, not observational.
Tools on the write server that perform no repository mutation are classified
explicitly in ``NON_MUTATING_WRITE_TOOLS``. Dry-run/validation variants of the
mutators route through the executor like live calls (fail-closed serialization,
identical to their previous queue behavior).
"""

from __future__ import annotations

import asyncio
import inspect
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from functools import wraps
from pathlib import Path

from mcp.server.mcpserver import MCPServer  # type: ignore[import-not-found]

from src.application.mutation_authorization import (
    DiscardWrite,
    MutationIntent,
    MutationRequest,
    PromotionWrite,
    ProposalWrite,
    RepositoryWrite,
)
from src.application.operations import CATALOG
from src.infrastructure.mcp.artifact_mcp.context import resolve_enterprise_repo_root, resolve_repo_root
from src.infrastructure.write.mutation_executor_registry import (
    _reset_executor_for_test,  # noqa: F401  (re-export: test harness reset)
    install_mutation_executor,  # noqa: F401  (re-export: composition-root install)
    mutation_executor,
)

ToolArguments = Mapping[str, object]


@dataclass(frozen=True)
class MutationToolManifestRow:
    """Authorization identity of one mutating MCP tool."""

    intents: tuple[MutationIntent, ...]
    build_request: Callable[[ToolArguments], MutationRequest]
    #: Why the tool cannot be answered on this deployment at all, as its in-band refusal; None where it can.
    #: Asked before the write is queued, as a REST route asks before `authorized_write`: a statement about
    #: the deployment is answered as one, never as the write policy's refusal of a request.
    unavailable: Callable[[], dict[str, object] | None] | None = None


def _repo_root_argument(arguments: ToolArguments) -> str | None:
    value = arguments.get("repo_root")
    return value if isinstance(value, str) else None


def _engagement_authoring(arguments: ToolArguments) -> MutationRequest:
    root = resolve_repo_root(repo_root=_repo_root_argument(arguments), repo_preset=None)
    return MutationRequest("engagement_authoring", RepositoryWrite(root))


def _promotion(arguments: ToolArguments) -> MutationRequest:
    enterprise = arguments.get("enterprise_root")
    return MutationRequest(
        "promotion",
        PromotionWrite(
            source_root=resolve_repo_root(repo_root=_repo_root_argument(arguments), repo_preset=None),
            destination_root=resolve_enterprise_repo_root(
                enterprise_root=enterprise if isinstance(enterprise, str) else None
            ),
        ),
    )


def _configured_engagement_root() -> Path:
    from src.infrastructure.rest.routers import state as gui_state  # noqa: PLC0415

    root = gui_state.maybe_engagement_root()
    return root if root is not None else resolve_repo_root(repo_root=None, repo_preset=None)


def _configured_enterprise_root() -> Path:
    from src.infrastructure.rest.routers import state as gui_state  # noqa: PLC0415

    root = gui_state.maybe_enterprise_root()
    return root if root is not None else resolve_enterprise_repo_root(enterprise_root=None)


def _save_changes(arguments: ToolArguments) -> MutationRequest:
    if arguments.get("target") == "enterprise":
        return MutationRequest("enterprise_save", RepositoryWrite(_configured_enterprise_root()))
    return MutationRequest("engagement_authoring", RepositoryWrite(_configured_engagement_root()))


def _enterprise_submit(arguments: ToolArguments) -> MutationRequest:
    return MutationRequest("enterprise_submit", RepositoryWrite(_configured_enterprise_root()))


def _enterprise_discard(arguments: ToolArguments) -> MutationRequest:
    from src.infrastructure.git import enterprise_sync_state  # noqa: PLC0415

    root = _configured_enterprise_root()
    pending_remote = enterprise_sync_state.load(root).is_pending()
    return MutationRequest("enterprise_discard", DiscardWrite(root, pending_remote=pending_remote))


def _enterprise_proposal(arguments: ToolArguments) -> MutationRequest:
    """Both roots, like promotion: a submission reads the changes held in one and writes the other."""
    enterprise = arguments.get("enterprise_root")
    return MutationRequest(
        "enterprise_proposal",
        ProposalWrite(
            source_root=resolve_repo_root(repo_root=_repo_root_argument(arguments), repo_preset=None),
            destination_root=resolve_enterprise_repo_root(
                enterprise_root=enterprise if isinstance(enterprise, str) else None
            ),
        ),
    )


def _review_decision(arguments: ToolArguments) -> MutationRequest:
    """A decision on a review commits to the enterprise repository's `main`: the review intent, which no deployment
    flag gates. Who may decide is the policy engine's (`enterprise-maintainer`); whether it can be carried out here
    is `authority`'s, asked first (`_without_review_capability`)."""
    return MutationRequest("enterprise_review", RepositoryWrite(_configured_enterprise_root()))


def _without_review_capability() -> dict[str, object] | None:
    """The `not_configured` refusal of a review decision on a deployment that cannot carry one out."""
    from src.infrastructure.enterprise_review.authority import served_review_capability  # noqa: PLC0415
    from src.infrastructure.mcp.execution_failure import not_configured  # noqa: PLC0415

    missing = served_review_capability()
    return None if missing is None else not_configured(missing.capability, missing.remedy, missing.message)


def _maintenance(arguments: ToolArguments) -> MutationRequest:
    root = resolve_repo_root(repo_root=_repo_root_argument(arguments), repo_preset=None)
    return MutationRequest("maintenance", RepositoryWrite(root))


_ENGAGEMENT_ROW = MutationToolManifestRow(intents=("engagement_authoring",), build_request=_engagement_authoring)
_REVIEW_DECISION_ROW = MutationToolManifestRow(
    intents=("enterprise_review",), build_request=_review_decision, unavailable=_without_review_capability,
)

MUTATION_TOOL_MANIFEST: dict[str, MutationToolManifestRow] = {
    "artifact_create_entity": _ENGAGEMENT_ROW,
    "artifact_add_connection": _ENGAGEMENT_ROW,
    "artifact_create_diagram": _ENGAGEMENT_ROW,
    "artifact_create_matrix": _ENGAGEMENT_ROW,
    "artifact_create_document": _ENGAGEMENT_ROW,
    "artifact_edit_document": _ENGAGEMENT_ROW,
    "artifact_edit_document_table": _ENGAGEMENT_ROW,
    "artifact_delete_document": _ENGAGEMENT_ROW,
    "artifact_create_icon": _ENGAGEMENT_ROW,
    "artifact_delete_icon": _ENGAGEMENT_ROW,
    "artifact_edit_icon": _ENGAGEMENT_ROW,
    "artifact_replace_icon": _ENGAGEMENT_ROW,
    "artifact_share_icon": _ENGAGEMENT_ROW,
    "artifact_edit_entity": _ENGAGEMENT_ROW,
    "artifact_edit_connection": _ENGAGEMENT_ROW,
    "artifact_arrange_diagram": _ENGAGEMENT_ROW,
    "artifact_replace_diagram": _ENGAGEMENT_ROW,
    "artifact_patch_diagram": _ENGAGEMENT_ROW,
    "artifact_edit_diagram": _ENGAGEMENT_ROW,
    "artifact_edit_connection_associations": _ENGAGEMENT_ROW,
    "artifact_delete_entity": _ENGAGEMENT_ROW,
    "artifact_discard_change": _ENGAGEMENT_ROW,
    "artifact_clear_change_notice": _ENGAGEMENT_ROW,
    "artifact_cleanup_broken_references": _ENGAGEMENT_ROW,
    "artifact_delete_diagram": _ENGAGEMENT_ROW,
    "artifact_group": _ENGAGEMENT_ROW,
    "artifact_viewpoint": _ENGAGEMENT_ROW,
    "artifact_bulk_write": _ENGAGEMENT_ROW,
    "artifact_bulk_delete": _ENGAGEMENT_ROW,
    "artifact_promote_to_enterprise": MutationToolManifestRow(intents=("promotion",), build_request=_promotion),
    "artifact_take_back_promotions": MutationToolManifestRow(intents=("promotion",), build_request=_promotion),
    "artifact_save_changes": MutationToolManifestRow(
        intents=("engagement_authoring", "enterprise_save"), build_request=_save_changes
    ),
    "artifact_submit_for_review": MutationToolManifestRow(
        intents=("enterprise_submit",), build_request=_enterprise_submit
    ),
    "artifact_rebase_change": MutationToolManifestRow(
        intents=("enterprise_proposal",), build_request=_enterprise_proposal
    ),
    "artifact_submit_changes": MutationToolManifestRow(
        intents=("enterprise_proposal",), build_request=_enterprise_proposal
    ),
    "artifact_withdraw_changes": MutationToolManifestRow(
        intents=("enterprise_discard",), build_request=_enterprise_discard
    ),
    "artifact_admin_reindex": MutationToolManifestRow(intents=("maintenance",), build_request=_maintenance),
    "artifact_accept_changes": _REVIEW_DECISION_ROW,
    "artifact_reject_changes": _REVIEW_DECISION_ROW,
    "candidate_create": _ENGAGEMENT_ROW,
    "candidate_record": _ENGAGEMENT_ROW,
    "candidate_edit": _ENGAGEMENT_ROW,
    "candidate_rebase": _ENGAGEMENT_ROW,
    "candidate_apply": _ENGAGEMENT_ROW,
    "candidate_apply_as_target_state": _ENGAGEMENT_ROW,
    "candidate_move_into_baseline": _ENGAGEMENT_ROW,
    "candidate_withdraw_target_state": _ENGAGEMENT_ROW,
    "candidate_save_diagram": _ENGAGEMENT_ROW,
    "candidate_integrate": _ENGAGEMENT_ROW,
    "candidate_delete": _ENGAGEMENT_ROW,
    "analysis_start": _ENGAGEMENT_ROW,
    "analysis_hold_out_test_set": _ENGAGEMENT_ROW,
    "scratchpad_create": _ENGAGEMENT_ROW,
    "scratchpad_replace": _ENGAGEMENT_ROW,
    "scratchpad_edit": _ENGAGEMENT_ROW,
    "scratchpad_delete": _ENGAGEMENT_ROW,
    "scratchpad_lift": _ENGAGEMENT_ROW,
}

# Write-server tools that perform no architecture-repository mutation.
NON_MUTATING_WRITE_TOOLS: frozenset[str] = frozenset(
    {"artifact_help", "artifact_authoring_guidance", "artifact_get_operation"}
)



def register_mutation_tool(
    mcp: MCPServer,
    fn: Callable[..., object],
    *,
    name: str,
    title: str,
    description: str,
    annotations: object,
    structured_output: bool = True,
) -> None:
    """Register *fn* as a mutating tool. Refuses registration without a manifest row."""
    row = MUTATION_TOOL_MANIFEST.get(name)
    if row is None:
        raise LookupError(
            f"No mutation manifest row for tool {name!r} — every mutating MCP tool must "
            "declare its intent and target extraction in MUTATION_TOOL_MANIFEST before it can register."
        )
    operation = CATALOG.by_tool[name]
    if operation.action == "read":
        raise ValueError(f"Mutation tool {name!r} references a read operation")
    signature = inspect.signature(fn)

    @wraps(fn)
    async def executed(*args: object, **kwargs: object) -> object:
        if row.unavailable is not None and (refusal := row.unavailable()) is not None:
            return refusal
        bound = signature.bind(*args, **kwargs)
        bound.apply_defaults()
        request = row.build_request(bound.arguments)
        if request.intent not in row.intents:
            raise RuntimeError(f"Tool {name!r} built undeclared intent {request.intent!r}.")
        future = mutation_executor().submit(
            request, lambda: fn(*args, **kwargs), operation_name=name, operation_id=operation.operation_id,
        )
        return await asyncio.wrap_future(future)

    executed.__mutation_manifest_name__ = name  # type: ignore[attr-defined]
    mcp.tool(
        name=name,
        title=title,
        description=description,
        annotations=annotations,  # type: ignore[arg-type]
        structured_output=structured_output,
    )(executed)
