"""What refers to a candidate is said to its reader only as far as they may read it. [B199, from B197]

A candidate is not deleted while a stress analysis names it, and the refusal named the analysis — read from
the whole index, so an analysis its deleter may not read was named to them, id and slug. The analysis reads
(progress, incidence, the test set) and a candidate's residuality read the analysis from the whole index too.
Over REST and MCP a reader of no document is refused those by the decision; one whose scope admits some
documents and not the analysis is not, so the reads themselves narrow.

Now an analysis outside the reader's reach still refuses the deletion, and is counted in the refusal, never
named; the analysis reads answer one they may not read as one that is not stored, and the residuality leaves
it out.
"""

from __future__ import annotations

import json
from typing import Any

import pytest

from src.application.artifacts.visibility import Readable, VisibilityScope, reading_with
from src.domain.repository.repo_default_stress_analysis import STRESS_ANALYSIS_SCHEMA
from src.infrastructure.candidate_wire import CandidateHeader
from src.infrastructure.candidates import analysis_reads, evaluation
from src.infrastructure.candidates.repository import NotStored
from src.infrastructure.candidates.service import CandidateService
from src.infrastructure.mcp import mcp_artifact_server as mcp
from src.infrastructure.mcp.artifact_mcp.candidate_tools import analysis_start
from tests.support.tool_calls import called_as
from tests.support.withheld_requirements import (
    GOAL,
    NO_REQUIREMENTS,
    RestrictedReader,
    corpus,
    restricted_reader,
    serve,
)

_NO_DOCUMENTS = NO_REQUIREMENTS + '''
@id("documents-are-read-by-nobody")
forbid(principal, action in Action::"read", resource)
when { resource is Collection && resource.kind == ArtifactKind::"document" };
'''
#: Every kind the model holds, but documents: a reader whose scope leaves the analyses out.
_WITHOUT_DOCUMENTS = VisibilityScope.of(
    Readable("engagement", kind) for kind in ("entity", "connection", "diagram", "icon", "scratchpad")
)
_TITLE = "Widget Secret Analysis"
ABSENT = "STA@1000000999.NoSuch.widget-nothing"


@pytest.fixture(scope="module")
def analysed(tmp_path_factory: pytest.TempPathFactory) -> tuple[RestrictedReader, str, str]:
    tmp_path = tmp_path_factory.mktemp("analysed")
    root = corpus(tmp_path)
    (root / ".arch-repo" / "documents").mkdir(parents=True, exist_ok=True)
    (root / ".arch-repo" / "documents" / "stress-analysis.json").write_text(json.dumps(STRESS_ANALYSIS_SCHEMA))
    started = analysis_start(_TITLE, CandidateHeader(name="Naive", scope=[GOAL]), repo_root=str(root))
    reader = restricted_reader(tmp_path, root, _NO_DOCUMENTS)
    return reader, str(started["document"]), str(started["naive_candidate"]["record"]["id"])


def _told(said: str, document: str) -> list[str]:
    return [word for word in (_TITLE, document, document.rsplit(".", 1)[0]) if word in said]


def _browser(reader: RestrictedReader) -> Any:
    serve(reader.root)
    browser = reader.accounts.client()
    assert reader.accounts.log_in(browser, "wendy").status_code == 200
    return browser


def _tool(reader: RestrictedReader, mount: Any, tool: str, arguments: dict[str, Any]) -> str:
    serve(reader.root)
    return called_as(reader.accounts, reader.wendy, mount, tool, arguments, reader.root)


def test_a_deletion_is_refused_by_an_analysis_outside_reach_and_counts_it(
    analysed: tuple[RestrictedReader, str, str],
) -> None:
    reader, document, naive = analysed

    rest = _browser(reader).delete(f"/api/candidates/{naive}", headers=reader.accounts.page_headers)
    tool = _tool(reader, mcp.mcp_write, "candidate_delete", {"artifact_id": naive})

    assert rest.status_code == 409, rest.text
    assert json.loads(tool)["isError"] is True, tool
    assert _told(rest.text + tool, document) == []
    assert "1 analysis outside your reach" in rest.text and "1 analysis outside your reach" in tool


@pytest.mark.parametrize("read", [analysis_reads.progress, analysis_reads.incidence, evaluation.evaluation])
def test_an_analysis_outside_reach_is_read_as_one_not_stored(
    analysed: tuple[RestrictedReader, str, str], read: Any,
) -> None:
    """Over either surface the decision refuses a reader of no document before the read; a reader whose scope
    leaves out some documents is the one the read itself must narrow for, asked here of the service."""
    reader, document, _naive = analysed
    with reading_with(lambda: _WITHOUT_DOCUMENTS):
        service = CandidateService(reader.root)
        with pytest.raises(NotStored) as hidden:
            read(service, document)
        with pytest.raises(NotStored) as absent:
            read(service, ABSENT)

    assert str(hidden.value).replace(document, "<named>") == str(absent.value).replace(ABSENT, "<named>")


def test_a_residuality_leaves_out_an_analysis_outside_reach(analysed: tuple[RestrictedReader, str, str]) -> None:
    reader, document, naive = analysed
    with reading_with(lambda: _WITHOUT_DOCUMENTS):
        said = json.dumps(evaluation.residuality_by_analysis(CandidateService(reader.root), naive))

    assert _told(said, document) == []
