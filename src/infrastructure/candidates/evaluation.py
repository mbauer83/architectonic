"""The test set of a stress analysis, shared by the HTTP and MCP transports.

Reads: the test set and every judged architecture's standing; the residuality a candidate earned in
each analysis that judged it; the perspectives offered to whoever writes stressors. The test set is
read a page of stressors at a time, each with the verdicts on it: stressors and verdicts are rows an
analysis keeps adding, and the standings — the figures the procedure ends on — are of every stressor
and are stated on every page. One write: a
random third of the design stressors held out into the test set, the seed answered so it can be drawn
again. Test stressors and verdicts are otherwise ordinary rows of the analysis document, written as
every row is.
"""
from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Any, TypeAlias

from src.application.artifacts.document_part_edits import RowChange, TableRowEdits
from src.application.artifacts.document_table_edits import row_values
from src.application.change_sets.candidate_architecture import CandidateArchitecture
from src.application.change_sets.integration import SUPERSEDED
from src.application.change_sets.stacking import descendants, stack_of
from src.application.response_shaping import page_body
from src.application.stress_analysis.evaluation import evaluate, held_out, integration_of, seed_for
from src.application.stress_analysis.rows import held_apart, in_test_set, rows_of
from src.domain.artifact_id import canonical_entity_key
from src.domain.paging import PageRequest, page_of_ranking
from src.domain.repository.repo_default_stress_analysis import NAIVE_CANDIDATE, STRESS_ANALYSIS, TEST_SET
from src.infrastructure.candidates.analysis_reads import analysis_tables
from src.infrastructure.candidates.perspectives import repository_perspectives
from src.infrastructure.candidates.repository import CandidateConflict
from src.infrastructure.candidates.service import CandidateService
from src.infrastructure.write.artifact_write.types import WriteResult

#: The value of the adaptations' `integration` column that marks a candidate integrated, and the candidate state.
INTEGRATED = "integrated"

#: A document's table rows written, bound by the transport to its verifier: document id, the edits, dry run.
TableWriter: TypeAlias = Callable[[str, TableRowEdits, bool], WriteResult]


def evaluation(service: CandidateService, ref: str) -> dict[str, Any]:
    """The analysis's test set, its verdicts, the standing of every judged or integrated architecture and of
    the integration, and the stage.

    A candidate is integrated where it is in the model as integrated, or where the analysis's adaptations mark
    it `integrated`. The integration is the stored integration of the analysis's candidates where there is one
    (`stored_integration`), which the word `integration` then names."""
    document, naive, tables = analysis_tables(service, ref)
    candidates = service.store.list()
    stacked = descendants(naive, candidates)
    marked = {
        canonical_entity_key(str(row["candidate_architecture"])) for row in rows_of(tables, "adaptations")
        if row.get("integration") == INTEGRATED and row.get("candidate_architecture")
    }
    integrated = [
        one.id for one in candidates
        if one.id in stacked and not one.integrates
        and (one.state == INTEGRATED or canonical_entity_key(one.id) in marked)
    ]
    design = [row for row in rows_of(tables, "stressors") if not in_test_set(row)]
    stored = stored_integration(candidates, stacked)
    integration = stored.id if stored is not None else integration_of(
        integrated, lambda ref: [one.id for one in stack_of(service.store.require(ref), service.store.find)],
    )
    read = evaluate(tables, integrated=integrated, integration=integration, adapted=bool(stacked),
                    known=[one.id for one in candidates], frameworks=repository_perspectives(service.root))
    # An architecture that is a stored integration says which candidates it holds, so its verdicts are tied
    # to them: a later integration of the same candidates is another architecture, judged apart.
    holds = {canonical_entity_key(one.id): list(one.integrates) for one in candidates if one.integrates}
    held_in = {canonical_entity_key(member): stored.id for member in stored.integrates} if stored else {}
    architectures = [
        line
        | ({"integrates": held} if (held := holds.get(canonical_entity_key(line["architecture"]))) else {})
        | ({"integrated_in": into} if (into := held_in.get(canonical_entity_key(line["architecture"]))) else {})
        for line in read["architectures"]
    ]
    return {
        "document": document, "naive_candidate": naive, "design_stressors": len(design),
        **read, "architectures": architectures,
    }


def stored_integration(
    candidates: Sequence[CandidateArchitecture], stacked: frozenset[str],
) -> CandidateArchitecture | None:
    """The stored integration of an analysis's candidates (*stacked*): the one not superseded that holds the most
    of them, the latest where two hold as many; None where none was stored."""
    standing = [
        one for one in candidates
        if one.id in stacked and one.integrates and one.state != SUPERSEDED and set(one.integrates) <= stacked
    ]
    return max(reversed(standing), key=lambda one: len(one.integrates), default=None)


def test_set_page(service: CandidateService, ref: str, request: PageRequest) -> dict[str, Any]:
    """The page `request` asks for of the analysis's test set: its stressors in the document's order,
    each with the verdicts on it, beside what `evaluation` says of the whole set."""
    read = evaluation(service, ref)
    verdicts: dict[str, list[dict[str, Any]]] = {}
    for verdict in read["verdicts"]:
        judged = {key: value for key, value in verdict.items() if key != "stressor"}
        verdicts.setdefault(str(verdict["stressor"]), []).append(judged)
    rows = [{**stressor, "verdicts": verdicts.get(str(stressor["id"]), [])} for stressor in read["stressors"]]
    whole = {key: value for key, value in read.items() if key not in {"stressors", "verdicts"}}
    return {**whole, **page_body(page_of_ranking(rows, limit=request.limit, cursor=request.cursor))}


def hold_out(
    service: CandidateService, ref: str, write: TableWriter, *, seed: int | None, dry_run: bool,
) -> dict[str, Any]:
    """Move a random third of the design stressors into the test set, in one row edit of the stressors table."""
    document, _naive, tables = analysis_tables(service, ref)
    stressors, held = tables.table("stressors"), held_apart(tables)
    every = list(stressors.rows) if stressors else []
    rows = [row for row in every if row.row_id not in held]
    # Drawn over every stressor the analysis holds, in the document's order: before a hold-out that is
    # the design set, and after one it is the same set, so a retry draws again what it drew the first time.
    drawn_from = [row.row_id for row in every]
    drawn_with = seed_for(document, drawn_from) if seed is None else seed
    if held:
        return _held_already(document, drawn_from, held, drawn_with, dry_run)
    chosen = set(held_out(drawn_from, drawn_with))
    edits = TableRowEdits("stressors", tuple(
        RowChange(row.row_id, row_values(row), {"set": TEST_SET}) for row in rows if row.row_id in chosen
    ))
    written = write(document, edits, dry_run)
    if written.error_messages or (not dry_run and not written.wrote):
        raise ValueError(f"The hold-out cannot be written: {' '.join(written.error_messages) or 'it was refused'}")
    return {
        "document": document, "seed": drawn_with, "dry_run": dry_run, "wrote": bool(written.wrote),
        "design_stressors": len(rows), "held_out": [row.row_id for row in rows if row.row_id in chosen],
    }


def _held_already(
    document: str, drawn_from: list[str], held: frozenset[str], seed: int, dry_run: bool,
) -> dict[str, Any]:
    """A hold-out asked of an analysis that already has a test set: the same draw again is answered as
    done, writing nothing; anything else is refused, since a second third would shrink the design set."""
    if set(held_out(drawn_from, seed)) == held:
        return {
            "document": document, "seed": seed, "dry_run": dry_run, "wrote": False,
            "design_stressors": len(drawn_from), "held_out": [ref for ref in drawn_from if ref in held],
        }
    raise CandidateConflict(
        f"{document} already holds a test set ({', '.join(ref for ref in drawn_from if ref in held)}), and this "
        "hold-out would draw another. Add test stressors as rows of the stressors table with set = test, "
        "or move a stressor back to the design set first."
    )


def residuality_by_analysis(service: CandidateService, candidate: str) -> dict[str, Any]:
    """The candidate's standing in every analysis that judged it, or integrated it, against its test set: every
    analysis its reader may read (`service.model`)."""
    candidate = service.resolved(candidate)
    standings = []
    for doc in service.model.list_documents(doc_type=STRESS_ANALYSIS):
        if not doc.extra.get(NAIVE_CANDIDATE):
            continue
        read = evaluation(service, doc.artifact_id)
        standing = next((
            one for one in read["architectures"]
            if canonical_entity_key(str(one["architecture"])) == canonical_entity_key(candidate)
        ), None)
        if standing is not None:
            standings.append({"document": doc.artifact_id, "title": doc.title, **standing})
    return {"candidate": candidate, "analyses": standings}


def perspectives(service: CandidateService) -> dict[str, Any]:
    """The frameworks the repository offers whoever writes stressors, each perspective with its guiding question:
    the shipped ones, with the repository's own laid over them (`repository_perspectives`)."""
    return {"frameworks": [
        {"id": framework.id, "name": framework.name, "perspectives": [
            {"id": one.id, "name": one.name, "kind": one.kind, "question": one.question}
            for one in framework.perspectives
        ]}
        for framework in repository_perspectives(service.root)
    ]}
