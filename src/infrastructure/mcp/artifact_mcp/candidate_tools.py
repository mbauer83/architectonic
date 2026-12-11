"""Candidate and stress-analysis operations over the engagement repository.

One tool per operation, as the REST surface has one route per operation (ADR "MCP Surface Topology": no
mode-multiplexed tools). The arguments are the REST bodies' own models (`candidate_wire`), so the two
surfaces cannot come to accept different edits; the descriptions are `candidate_tool_descriptions`.
"""

from collections.abc import Callable
from pathlib import Path
from typing import Annotated, Any

from mcp.server.mcpserver import MCPServer  # type: ignore[import-not-found]
from pydantic import Field

from src.application.artifacts.document_part_edits import TableRowEdits
from src.application.response_contract import Detail
from src.application.response_shaping import project_page
from src.domain.paging import PageRequest
from src.infrastructure.app_bootstrap import process_runtime_catalogs
from src.infrastructure.candidate_wire import CandidateHeader, CandidatePatch, IntegrationResolution, RecordedEdit
from src.infrastructure.candidates import analysis_reads, evaluation
from src.infrastructure.candidates.analysis_start import document_writer, start_analysis
from src.infrastructure.candidates.diagram_save import diagram_writer, save_as_diagram
from src.infrastructure.candidates.integrate import integrate_candidates
from src.infrastructure.candidates.service import CandidateService
from src.infrastructure.candidates.target_state import (
    apply_as_target_state,
    move_target_into_baseline,
    withdraw_target_state,
)
from src.infrastructure.mcp.artifact_mcp import candidate_tool_descriptions as said
from src.infrastructure.mcp.artifact_mcp.candidate_receipts import (
    application_receipt,
    operations_page,
    record_receipt,
)
from src.infrastructure.mcp.artifact_mcp.context import (
    authoritative_callbacks_for,
    registry_cached,
    repo_cached,
    resolve_repo_roots,
    roots_key,
    verifier_for,
)
from src.infrastructure.mcp.artifact_mcp.mutation_registration import register_mutation_tool
from src.infrastructure.mcp.read_tool_responses import page_size
from src.infrastructure.mcp.tool_annotations import DESTRUCTIVE_LOCAL_WRITE, LOCAL_WRITE, READ_ONLY
from src.infrastructure.write.artifact_write.boundary import assert_engagement_write_root
from src.infrastructure.write.artifact_write.document import edit_document
from src.infrastructure.write.artifact_write.types import WriteResult

CandidateId = Annotated[str, Field(description="A candidate architecture's id, in either spelling.")]
AnalysisId = Annotated[str, Field(description="A stress-analysis document's id, in either spelling.")]
BasedOn = Annotated[str, Field(description="The `version` the last read or write of the candidate answered.")]
RepoRoot = Annotated[str | None, Field(description="The engagement repository; the active one when omitted.")]
ReceiptDetail = Annotated[Detail, Field(description="`summary`: what the call changed, and counts; `full`: all of it.")]


def _roots(repo_root: str | None) -> list[Path]:
    return resolve_repo_roots(repo_scope="engagement", repo_root=repo_root, repo_preset=None, enterprise_root=None)


def _service(repo_root: str | None) -> CandidateService:
    return CandidateService(_roots(repo_root)[0])


def _dumped(edits: list[RecordedEdit]) -> list[dict[str, Any]]:
    return [edit.model_dump(exclude_unset=True) for edit in edits]


def _written(
    service: CandidateService, artifact_id: str, detail: Detail, write: Callable[[], dict[str, Any]],
) -> dict[str, Any]:
    """A write of an existing candidate's record, answered at `detail`: read first, so the summary can say
    what the write changed. The write is made over the version its caller states, so a record that moved
    between the two is refused by it and never summarised."""
    before = service.read(artifact_id)["record"] if detail == "summary" else None
    return record_receipt(before, write(), detail)


def candidate_list(
    repo_root: RepoRoot = None, limit: int | None = None, cursor: str | None = None,
    fields: list[str] | None = None,
) -> dict[str, Any]:
    return project_page(_service(repo_root).list_page(PageRequest(page_size("candidate_list", limit), cursor)), fields)


def candidate_read(
    artifact_id: CandidateId, repo_root: RepoRoot = None, limit: int | None = None, cursor: str | None = None,
    fields: list[str] | None = None,
) -> dict[str, Any]:
    request = PageRequest(page_size("candidate_read", limit), cursor)
    return project_page(operations_page(_service(repo_root).read(artifact_id), request), fields)


def candidate_standing(
    artifact_id: CandidateId, repo_root: RepoRoot = None, limit: int | None = None, cursor: str | None = None,
    fields: list[str] | None = None,
) -> dict[str, Any]:
    request = PageRequest(page_size("candidate_standing", limit), cursor)
    return project_page(_service(repo_root).standing(artifact_id, request), fields)


def candidate_compare(
    artifact_id: CandidateId,
    base: Annotated[str, Field(description="`model`, `naive`, or another candidate's id.")] = "model",
    naive: Annotated[str | None, Field(description="The naive candidate's id, with base `naive`.")] = None,
    diagram: Annotated[
        str | None, Field(description="A stored diagram to draw on, instead of the one the candidate is drawn on."),
    ] = None,
    repo_root: RepoRoot = None,
) -> dict[str, Any]:
    return _service(repo_root).compare(artifact_id, base, naive, diagram, process_runtime_catalogs().ontology)


def analysis_residuality(artifact_id: CandidateId, repo_root: RepoRoot = None) -> dict[str, Any]:
    return evaluation.residuality_by_analysis(_service(repo_root), artifact_id)


def candidate_check(
    candidates: Annotated[list[str], Field(min_length=1, description="Distinct candidate ids, drafts or offered.")],
    repo_root: RepoRoot = None,
) -> dict[str, Any]:
    return _service(repo_root).check(candidates)


def candidate_create(
    record: CandidateHeader,
    operations: Annotated[list[RecordedEdit] | None, Field(description="Edits recorded in the same write.")] = None,
    detail: ReceiptDetail = "summary",
    repo_root: RepoRoot = None,
) -> dict[str, Any]:
    created = _service(repo_root).create(record.model_dump(exclude_unset=True), _dumped(operations or []))
    return record_receipt(None, created, detail)


def candidate_record(
    artifact_id: CandidateId,
    based_on: BasedOn,
    operations: Annotated[list[RecordedEdit], Field(min_length=1, description="Edits, recorded in order.")],
    detail: ReceiptDetail = "summary",
    repo_root: RepoRoot = None,
) -> dict[str, Any]:
    service = _service(repo_root)
    return _written(service, artifact_id, detail, lambda: service.record(artifact_id, based_on, _dumped(operations)))


def candidate_edit(
    artifact_id: CandidateId, based_on: BasedOn, patch: CandidatePatch, detail: ReceiptDetail = "summary",
    repo_root: RepoRoot = None,
) -> dict[str, Any]:
    service = _service(repo_root)
    return _written(service, artifact_id, detail, lambda: service.edit(artifact_id, based_on, patch.stated()))


def candidate_delete(
    artifact_id: CandidateId,
    based_on: Annotated[str | None, Field(description="The version last read; refuses a changed candidate.")] = None,
    dry_run: bool = True,
    repo_root: RepoRoot = None,
) -> dict[str, Any]:
    return _service(repo_root).delete(artifact_id, based_on=based_on, dry_run=dry_run)


def candidate_rebase(
    artifact_id: CandidateId, based_on: BasedOn, detail: ReceiptDetail = "summary", repo_root: RepoRoot = None,
) -> dict[str, Any]:
    service = _service(repo_root)
    return _written(service, artifact_id, detail, lambda: service.rebase(artifact_id, based_on))


def candidate_apply(
    artifact_id: CandidateId, dry_run: bool = True, detail: ReceiptDetail = "summary", repo_root: RepoRoot = None,
) -> dict[str, Any]:
    return application_receipt(_service(repo_root).apply(artifact_id, dry_run=dry_run), detail)


def candidate_apply_as_target_state(
    artifact_id: CandidateId, dry_run: bool = True, detail: ReceiptDetail = "summary", repo_root: RepoRoot = None,
) -> dict[str, Any]:
    return application_receipt(apply_as_target_state(_service(repo_root), artifact_id, dry_run=dry_run), detail)


def candidate_move_into_baseline(
    artifact_id: CandidateId, dry_run: bool = True, detail: ReceiptDetail = "summary", repo_root: RepoRoot = None,
) -> dict[str, Any]:
    return application_receipt(move_target_into_baseline(_service(repo_root), artifact_id, dry_run=dry_run), detail)


def candidate_withdraw_target_state(
    artifact_id: CandidateId, dry_run: bool = True, detail: ReceiptDetail = "summary", repo_root: RepoRoot = None,
) -> dict[str, Any]:
    return application_receipt(withdraw_target_state(_service(repo_root), artifact_id, dry_run=dry_run), detail)


def candidate_integrate(
    candidates: Annotated[list[str], Field(min_length=2, description="Distinct candidate ids on one parent.")],
    name: Annotated[str, Field(min_length=1, description="The integration's name.")],
    rationale: str = "",
    resolutions: Annotated[
        list[IntegrationResolution] | None, Field(description="How each conflict is settled, in order."),
    ] = None,
    dry_run: bool = True,
    repo_root: RepoRoot = None,
) -> dict[str, Any]:
    return integrate_candidates(
        _service(repo_root), candidates, name=name, rationale=rationale,
        resolutions=[one.model_dump() for one in resolutions or []], dry_run=dry_run,
    )


def candidate_save_diagram(
    artifact_id: CandidateId,
    based_on: BasedOn,
    name: Annotated[str | None, Field(description="The new diagram's name; the candidate's own when omitted.")] = None,
    group: Annotated[str | None, Field(description="The collection it is filed in; uncategorized if omitted.")] = None,
    dry_run: bool = True,
    repo_root: RepoRoot = None,
) -> dict[str, Any]:
    roots = _roots(repo_root)
    key = roots_key(roots)
    mutation_context, clear_repo_caches = authoritative_callbacks_for(roots)
    writer = diagram_writer(repo_cached(key), roots[0], verifier_for(key, include_registry=True), clear_repo_caches)
    saved = save_as_diagram(
        CandidateService(roots[0]), artifact_id, writer, based_on=based_on, name=name, group=group, dry_run=dry_run,
    )
    if not dry_run:
        mutation_context.finalize()
    return saved


def analysis_start(
    title: Annotated[str, Field(min_length=1, description="The analysis document's title.")],
    naive: CandidateHeader,
    context: Annotated[
        str | None, Field(description="The environment, and the decision the evaluation informs; free text."),
    ] = None,
    repo_root: RepoRoot = None,
) -> dict[str, Any]:
    roots = _roots(repo_root)
    mutation_context, clear_repo_caches = authoritative_callbacks_for(roots)
    writer = document_writer(roots[0], verifier_for(roots_key(roots), include_registry=False), clear_repo_caches)
    try:
        return start_analysis(
            CandidateService(roots[0]),
            title, naive.model_dump(exclude_unset=True), writer, context=context,
        )
    finally:
        mutation_context.finalize()


def analysis_progress(artifact_id: AnalysisId, repo_root: RepoRoot = None) -> dict[str, Any]:
    return analysis_reads.progress(_service(repo_root), artifact_id)


def analysis_incidence(artifact_id: AnalysisId, repo_root: RepoRoot = None) -> dict[str, Any]:
    return analysis_reads.incidence(_service(repo_root), artifact_id)


def analysis_test_set(
    artifact_id: AnalysisId,
    repo_root: RepoRoot = None,
    limit: int | None = None,
    cursor: str | None = None,
    fields: list[str] | None = None,
) -> dict[str, Any]:
    request = PageRequest(page_size("analysis_test_set", limit), cursor)
    return project_page(evaluation.test_set_page(_service(repo_root), artifact_id, request), fields)


def analysis_perspectives(repo_root: RepoRoot = None) -> dict[str, Any]:
    return evaluation.perspectives(_service(repo_root))


def analysis_hold_out_test_set(
    artifact_id: AnalysisId,
    seed: Annotated[int | None, Field(description="The draw's seed; the analysis's own when omitted.")] = None,
    dry_run: bool = True,
    repo_root: RepoRoot = None,
) -> dict[str, Any]:
    roots = _roots(repo_root)
    mutation_context, clear_repo_caches = authoritative_callbacks_for(roots)

    def write(document: str, edits: TableRowEdits, dry: bool) -> WriteResult:
        return edit_document(
            assert_write_root=assert_engagement_write_root, repo_root=roots[0],
            verifier=verifier_for(roots_key(roots), include_registry=False), clear_repo_caches=clear_repo_caches,
            artifact_id=document, registry=registry_cached(roots_key(roots)), repo=repo_cached(roots_key(roots)),
            part=edits, title=None, body=None, keywords=None, extra_frontmatter=None, status=None, version=None,
            last_updated=None, dry_run=dry,
        )

    held = evaluation.hold_out(CandidateService(roots[0]), artifact_id, write, seed=seed, dry_run=dry_run)
    if held["wrote"] and not dry_run:
        mutation_context.finalize()
    return held


_READ_TOOLS = (
    (candidate_list, said.CANDIDATE_LIST),
    (candidate_read, said.CANDIDATE_READ),
    (candidate_standing, said.CANDIDATE_STANDING),
    (candidate_compare, said.CANDIDATE_COMPARE),
    (candidate_check, said.CANDIDATE_CHECK),
    (analysis_progress, said.ANALYSIS_PROGRESS),
    (analysis_incidence, said.ANALYSIS_INCIDENCE),
    (analysis_test_set, said.ANALYSIS_TEST_SET),
    (analysis_residuality, said.ANALYSIS_RESIDUALITY),
    (analysis_perspectives, said.ANALYSIS_PERSPECTIVES),
)

#: Each write tool, what it says, and whether it only adds (a create) or may replace or remove.
_WRITE_TOOLS = (
    (candidate_create, said.CANDIDATE_CREATE, LOCAL_WRITE),
    (candidate_record, said.CANDIDATE_RECORD, DESTRUCTIVE_LOCAL_WRITE),
    (candidate_edit, said.CANDIDATE_EDIT, DESTRUCTIVE_LOCAL_WRITE),
    (candidate_rebase, said.CANDIDATE_REBASE, DESTRUCTIVE_LOCAL_WRITE),
    (candidate_apply, said.CANDIDATE_APPLY, DESTRUCTIVE_LOCAL_WRITE),
    (candidate_apply_as_target_state, said.CANDIDATE_APPLY_AS_TARGET_STATE, LOCAL_WRITE),
    (candidate_move_into_baseline, said.CANDIDATE_MOVE_INTO_BASELINE, DESTRUCTIVE_LOCAL_WRITE),
    (candidate_withdraw_target_state, said.CANDIDATE_WITHDRAW_TARGET_STATE, DESTRUCTIVE_LOCAL_WRITE),
    (candidate_save_diagram, said.CANDIDATE_SAVE_DIAGRAM, LOCAL_WRITE),
    (candidate_integrate, said.CANDIDATE_INTEGRATE, LOCAL_WRITE),
    (candidate_delete, said.CANDIDATE_DELETE, DESTRUCTIVE_LOCAL_WRITE),
    (analysis_start, said.ANALYSIS_START, LOCAL_WRITE),
    (analysis_hold_out_test_set, said.ANALYSIS_HOLD_OUT, DESTRUCTIVE_LOCAL_WRITE),
)


def _title(name: str) -> str:
    return name.replace("_", " ").title()


def register_candidate_read_tools(mcp: MCPServer) -> None:
    for tool, description in _READ_TOOLS:
        mcp.tool(
            name=tool.__name__, title=_title(tool.__name__), description=description, annotations=READ_ONLY,
            structured_output=True,
        )(tool)


def register_candidate_write_tools(mcp: MCPServer) -> None:
    for tool, description, annotations in _WRITE_TOOLS:
        register_mutation_tool(
            mcp, tool, name=tool.__name__, title=_title(tool.__name__), description=description,
            annotations=annotations,
        )
