"""`assurance_verify` asked with no arguments answers on a store of ordinary size.

A finding names its node, its subject and its witnesses, and is sent twice — as YAML text and as
structured content — so a row costs several hundred bytes of the tool's 32 KB. At the house page of
fifty rows a store with more findings than that answered over the budget, and the call a reader
makes first, with no arguments, was refused. The tool now serves a page of its own size.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from src.application.assurance.fmea_architecture import ArchitectureBasis
from src.application.response_contract import CLASS_BUDGETS
from src.application.verification.assurance_issues import AssuranceIssue, AssuranceVerificationResult
from src.domain.paging import DEFAULT_LIMIT
from src.infrastructure.mcp.mcp_assurance_server import mcp_assurance_read
from tests.support.mcp_client_session import answer_as_a_client, call_as_a_client

pytest.importorskip("sqlcipher3", reason="sqlcipher3 not installed")

#: More findings than the house page holds.
FINDINGS = 2 * DEFAULT_LIMIT


def _finding(number: int) -> AssuranceIssue:
    """A finding about the architecture graph, the size one is: a named subject and what it rests on."""
    element = f"APP@18000{number:05d}.element.order-intake-service-{number}"
    return AssuranceIssue(
        severity="warning",
        code="W502",
        message=f"{element} is relied on by several components and no analysis names it",
        node_id=element,
        witness=(
            f"APP@1800000001.gatewy.public-gateway --archimate-serving(4)--> {element}",
            f"APP@1800000002.worker.settlement-worker --archimate-serving(4)--> {element}",
        ),
        subject_name=f"Order Intake Service {number}",
    )


@pytest.fixture()
def store_with_many_findings(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Any]:
    """An open store whose verification reports `FINDINGS` findings of ordinary size.

    The findings are made here and not provoked from a model: what is under test is how many of them
    one answer may carry, and a finding's size is the one thing the fixture has to control."""
    from src.application.verification import assurance_verification_page
    from src.infrastructure.assurance import architecture_basis
    from src.infrastructure.assurance._sqlcipher_store import SQLCipherAssuranceStore
    from src.infrastructure.mcp.assurance_mcp import read_tools
    from src.infrastructure.mcp.assurance_mcp.context import AssuranceContext
    from tests.support.assurance_store_template import provision_store

    db_path = tmp_path / "findings.db"
    provision_store(db_path)
    opened = SQLCipherAssuranceStore(db_path)
    opened.unlock()
    reported = AssuranceVerificationResult([_finding(number) for number in range(FINDINGS)])

    monkeypatch.setattr(AssuranceContext, "_bundle", lambda _self: SimpleNamespace(store=opened))
    monkeypatch.setattr(read_tools, "current_architecture_basis", ArchitectureBasis)
    monkeypatch.setattr(architecture_basis, "shared_artifact_lookup", lambda: None)
    monkeypatch.setattr(assurance_verification_page, "visible_verification", lambda *_a, **_k: reported)
    yield opened
    opened.lock()


def test_the_house_page_of_this_store_is_over_the_budget(store_with_many_findings: Any) -> None:
    """Otherwise the test below would pass against any page size."""
    refused = answer_as_a_client(mcp_assurance_read, "assurance_verify", limit=DEFAULT_LIMIT)

    assert refused["error"]["code"] == "response_too_large"
    assert refused["error"]["details"]["narrow_by"] == ["limit", "fields"]


def test_asked_with_no_arguments_it_answers_a_page_and_the_way_to_the_next(store_with_many_findings: Any) -> None:
    result = call_as_a_client(mcp_assurance_read, "assurance_verify")

    assert not result.is_error, result.content
    sent = len(result.model_dump_json(by_alias=True, exclude_none=True).encode())
    assert sent <= (CLASS_BUDGETS["page"].mcp or 0)
    answer = dict(result.structured_content or {})
    assert answer["total"] == FINDINGS
    assert 0 < len(answer["items"]) < answer["total"]
    assert answer["next_cursor"]
    # The verdict and the counts are of every finding, whatever the page holds.
    assert answer["error_count"] + answer["warning_count"] + answer["info_count"] == answer["total"]

