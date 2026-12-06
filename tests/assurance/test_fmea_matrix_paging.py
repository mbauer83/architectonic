"""The failure-mode matrix of a grown analysis fits the transport, a page at a time.

The product's own MCP write walk asked `assurance_fmea_matrix(detail="full")` for one digest and died
with `Server-sent event exceeded the 1048576 byte limit` on a store of fifty matrix rows. Two costs
compounded: each element's drafted occurrence rationale was copied onto every one of its recorded
cells, and the draft itself grows with the element's siblings. So the evidence is stated once per
(element, concern class) and the cells name it, and the rows are paged.

Driven through `call_tool` so the served argument schema is part of what is under test. Sizes are
measured as the transport carries them: one event holds the readable YAML *and* the structured JSON.
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from src.application.assurance.fmea_occurrence_evidence import FACTS_PER_PAGE
from src.infrastructure.mcp.call_tool_normalizer import _dump_yaml_text
from src.infrastructure.mcp.mcp_assurance_server import mcp_assurance_read
from src.infrastructure.mcp.read_tool_responses import FMEA_MATRIX_PAGE_SIZE
from tools.quality.fmea_grown_store import ROWS, grow, sibling_basis

TOOL = "assurance_fmea_matrix"
#: The SSE event limit the walk died at.
EVENT_LIMIT = 1_048_576
#: What one summary row may cost as readable text. Five cells and the row's own figures, with each
#: next-action sentence named by key rather than restated: about 1 KB, where restating them cost 1.4.
SUMMARY_TEXT_PER_ROW = 1_100


@pytest.fixture()
def grown(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Any:
    pytest.importorskip("sqlcipher3", reason="sqlcipher3 not installed")
    from src.infrastructure.assurance._sqlcipher_store import SQLCipherAssuranceStore
    from src.infrastructure.mcp.assurance_mcp import fmea_read_tools
    from src.infrastructure.mcp.assurance_mcp.context import AssuranceContext
    from tests.support.assurance_store_template import provision_store

    db_path = tmp_path / "grown.db"
    provision_store(db_path)
    opened = SQLCipherAssuranceStore(db_path)
    opened.unlock()
    analysis = grow(opened)
    monkeypatch.setattr(AssuranceContext, "_bundle", lambda _self: SimpleNamespace(store=opened))
    monkeypatch.setattr(fmea_read_tools, "current_architecture_basis", sibling_basis)
    yield analysis
    opened.lock()


def _call(**arguments: object) -> dict[str, Any]:
    return asyncio.run(mcp_assurance_read.call_tool(TOOL, arguments)).structured_content


def _event_bytes(answer: dict[str, Any]) -> int:
    """One answer as the transport frames it: the YAML text block beside the structured content."""
    return len(json.dumps({
        "content": [{"type": "text", "text": _dump_yaml_text(answer)}],
        "structuredContent": answer,
    }))


def _element_ids(answer: dict[str, Any]) -> list[str]:
    return [str(row["element_id"]) for row in answer["rows"]]


class TestTheGrownMatrixFitsTheTransport:
    def test_the_full_matrix_fits_one_event(self, grown: Any) -> None:
        answer = _call(analysis_id=grown.analysis_id, detail="full")

        assert _event_bytes(answer) < EVENT_LIMIT

    def test_a_summary_page_costs_a_bounded_amount_per_row(self, grown: Any) -> None:
        answer = _call(analysis_id=grown.analysis_id)

        assert len(_dump_yaml_text(answer)) <= SUMMARY_TEXT_PER_ROW * len(answer["rows"])

    def test_a_next_action_sentence_is_stated_once_per_page(self, grown: Any) -> None:
        answer = _call(analysis_id=grown.analysis_id)
        sentence = "Examine this guideword: record a failure mode, or dismiss it as not credible."

        assert json.dumps(answer).count(sentence) == 1

    def test_the_default_page_is_the_tools_own_page_size_of_however_many(self, grown: Any) -> None:
        """The house default of fifty summary rows was ~50 KB of YAML; the read's row names its own."""
        answer = _call(analysis_id=grown.analysis_id)

        assert len(answer["rows"]) == FMEA_MATRIX_PAGE_SIZE
        assert answer["total"] == ROWS


class TestThePagesWalkEveryRowOnce:
    def test_a_limit_is_honoured_and_the_cursor_continues(self, grown: Any) -> None:
        first = _call(analysis_id=grown.analysis_id, limit=7)

        assert len(first["rows"]) == 7
        assert first["next_cursor"]
        assert first["total"] == ROWS

    def test_walking_the_cursor_visits_every_row_exactly_once(self, grown: Any) -> None:
        seen: list[str] = []
        cursor: str | None = None
        while True:
            arguments: dict[str, object] = {"analysis_id": grown.analysis_id, "limit": 7}
            if cursor:
                arguments["cursor"] = cursor
            answer = _call(**arguments)
            seen.extend(_element_ids(answer))
            cursor = answer["next_cursor"]
            if not cursor:
                break

        assert sorted(seen) == sorted(grown.elements)
        assert len(seen) == len(set(seen))

    def test_the_last_page_says_there_is_no_next(self, grown: Any) -> None:
        answer = _call(analysis_id=grown.analysis_id, limit=ROWS)

        assert answer["next_cursor"] is None

    def test_element_id_still_narrows_to_its_row(self, grown: Any) -> None:
        answer = _call(analysis_id=grown.analysis_id, element_id=grown.elements[3], detail="full")

        assert _element_ids(answer) == [grown.elements[3]]
        assert answer["total"] == 1


class TestEvidenceIsStatedOnce:
    def test_evidence_is_stated_once(self, grown: Any) -> None:
        """A cited fact that holds for one element appears once in the answer, however many of that
        element's failure modes are recorded. Counted in the serialised answer, whatever its shape:
        a copy anywhere is a copy."""
        answer = _call(analysis_id=grown.analysis_id, detail="full", element_id=grown.elements[0])
        serialised = json.dumps(answer)
        fact = f"{grown.elements[0]} and {grown.elements[1]} stand in for each other"

        assert serialised.count(fact) == 1

    def test_every_recorded_failure_mode_names_an_entry_of_the_table(self, grown: Any) -> None:
        answer = _call(analysis_id=grown.analysis_id, detail="full", limit=5)
        keys = {
            fm["evidence_key"]
            for row in answer["rows"]
            for cell in row["cells"]
            for fm in cell["failure_modes"]
            if fm["state"] == "recorded"
        }

        assert keys
        assert keys == set(answer["evidence"])
        assert all(answer["evidence"][key]["rationale_draft"] for key in keys)

    def test_a_safety_and_a_security_failure_mode_share_evidence_without_findings(
        self, grown: Any,
    ) -> None:
        """The concern class changes the evidence only where security findings are anchored; with
        none, both concern classes cite one text and it is one entry."""
        answer = _call(analysis_id=grown.analysis_id, detail="full", element_id=grown.elements[0])

        assert len(answer["evidence"]) == 1

    def test_the_summary_carries_no_evidence(self, grown: Any) -> None:
        answer = _call(analysis_id=grown.analysis_id)

        assert "evidence" not in answer
        assert "stand in for each other" not in json.dumps(answer)


#: A page's budget on MCP, over both halves of the tool result (`response_contract.CLASS_BUDGETS`).
PAGE_BUDGET = 32 * 1024


class TestADefaultPageFitsThePageBudget:
    def test_the_default_summary_page_fits_32_kb_over_both_encodings(self, grown: Any) -> None:
        """The stage-1 decision: the FMEA page default (25 rows) fits the page budget on the grown
        fixture, counted as the transport frames it — the YAML text beside the structured content."""
        answer = _call(analysis_id=grown.analysis_id)

        assert len(answer["rows"]) == FMEA_MATRIX_PAGE_SIZE
        assert _event_bytes(answer) <= PAGE_BUDGET


class TestAMatrixPageStatesTheFirstPageOfEachEntry:
    def test_a_hubs_facts_are_a_page_with_their_total_and_a_cursor(self, grown: Any) -> None:
        """Every sibling sharing the provider is a common-cause line; the page states the first facts,
        counts them all, and names where the failure mode's own factor read continues."""
        answer = _call(analysis_id=grown.analysis_id, detail="full", element_id=grown.elements[0])
        (entry,) = answer["evidence"].values()

        assert entry["rationale_draft"].count("\n") + 1 == FACTS_PER_PAGE < entry["total"]
        assert entry["next_cursor"]
        assert "capped_kinds" not in entry
