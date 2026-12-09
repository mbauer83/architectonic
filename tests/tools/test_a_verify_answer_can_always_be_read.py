"""`artifact_verify` can be read however much a file has to say: page by page, each inside the budget.

One diagram that records a hundred entities it does not draw is a hundred findings in one file. A page
of files held all of them whatever `limit` asked for, so a page of *one* file was refused as too large
and the tool that says what is wrong could not say it. Held here, on a repository this test writes, as
a client is answered — through a session, where the response budget is applied:

* a whole pass is walked to its end at the default page and one finding at a time, no page refused,
  every finding seen exactly once;
* the one file's own report is walked the same way through `path=`;
* `fields` narrows a finding to the keys named, on both;
* advice follows every error and warning, and never sits among them;
* a message naming a shape quotes a long label — a note's whole text — up to a stated length;
* details that grow with the picture are left to `detail='full'`, and the summary says how large they are.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from src.application.response_contract import Detail
from src.application.verification._verifier_rules_rendered_picture import (
    LABEL_CHARACTERS_QUOTED,
    picture_issues,
)
from src.application.verification.artifact_verifier_types import Issue, Severity, VerificationResult
from src.domain.diagrams.layout.geometry import Extent, Point
from src.domain.diagrams.layout.rendered_picture import DrawnElement, DrawnRelation, MeasuredWord, RenderedPicture
from src.domain.paging import PageRequest
from src.infrastructure.artifact_index import shared_artifact_index
from src.infrastructure.mcp import mcp_artifact_server as mcp
from src.infrastructure.mcp.artifact_mcp.verify_page import DETAILS_BYTES_IN_SUMMARY, file_issues_page
from src.infrastructure.mcp.mcp_artifact_server import mcp_read
from tests.support.mcp_client_session import answer_as_a_client

#: Enough undrawn entities that the one file's findings are several times the budget of one answer.
_UNDRAWN = 120
_DIAGRAM = "ARC@1000000900.ManyFnd.records-more-than-it-draws"


def _entity_file(template: str, made_id: str, number: int) -> tuple[str, str]:
    random_part = f"Und{number:04d}"
    entity_id = f"APP@1000001000.{random_part}.undrawn-component-{number}"
    made_random = made_id.split(".")[1]
    text = template.replace(made_id, entity_id).replace(made_random, random_part)
    return entity_id, text.replace("Template Component", f"Undrawn Component {number}")


@pytest.fixture()
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """An engagement repository whose one diagram records `_UNDRAWN` entities and draws one."""
    root = tmp_path / "engagements" / "ENG-T" / "architecture-repository"
    (root / "model").mkdir(parents=True)
    diagrams = root / "diagram-catalog" / "diagrams"
    diagrams.mkdir(parents=True)
    made = mcp.artifact_create_entity(
        artifact_type="application-component", name="Template Component", dry_run=False, repo_root=str(root),
    )
    assert made["wrote"], made
    made_id = str(made["artifact_id"])
    source = next((root / "model").rglob(f"{made_id}.md"))
    template = source.read_text(encoding="utf-8")
    undrawn = []
    for number in range(_UNDRAWN):
        entity_id, text = _entity_file(template, made_id, number)
        (source.parent / f"{entity_id}.md").write_text(text, encoding="utf-8")
        undrawn.append(entity_id)
    drawn_alias = "APP_" + made_id.split(".")[1]
    recorded = "\n".join(f"- {entity_id}" for entity_id in [made_id, *undrawn])
    (diagrams / f"{_DIAGRAM}.puml").write_text(
        f"""---
artifact-id: {_DIAGRAM}
artifact-type: diagram
name: Records More Than It Draws
version: 0.1.0
status: draft
diagram-type: archimate-application
entity-ids-used:
{recorded}
last-updated: '2026-01-01'
---
@startuml
title Records More Than It Draws
rectangle "Template Component" <<application_component>> as {drawn_alias}
@enduml
""",
        encoding="utf-8",
    )
    shared_artifact_index([root]).refresh()
    enterprise = tmp_path / "enterprise" / "architecture-repository"
    for directory in ("model", "diagram-catalog/diagrams"):
        (enterprise / directory).mkdir(parents=True)
    monkeypatch.setenv("ARCH_MCP_MODEL_REPO_ROOT", str(root))
    monkeypatch.setenv("ARCH_ENTERPRISE_ROOT", str(enterprise))
    monkeypatch.setenv("ARCH_MODEL_VERIFY_STATE_DIR", str(tmp_path / "verify-state"))
    monkeypatch.setenv("ARCH_MODEL_VERIFY_MODE", "full")
    return root


def _verify(**arguments: object) -> dict[str, Any]:
    answer = answer_as_a_client(mcp_read, "artifact_verify", repo_scope="engagement", **arguments)
    assert "error" not in answer, f"a page was refused: {str(answer)[:600]}"
    return answer


def _walk(rows: str, **arguments: object) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Every row of a read followed to its last page, and its first page."""
    first = _verify(**arguments)
    page, seen = first, list(first[rows])
    while page["next_cursor"] is not None:
        page = _verify(**arguments, cursor=page["next_cursor"])
        assert page[rows], "a page before the last held nothing"
        seen.extend(page[rows])
    return seen, first


def _e309(rows: list[dict[str, Any]]) -> list[str]:
    return [json.dumps(row, sort_keys=True) for row in rows if row.get("code") == "E309"]


def test_a_whole_pass_is_read_to_its_end_at_the_default_page(repo: Path) -> None:
    rows, first = _walk("items")

    assert len(_e309(rows)) == _UNDRAWN, "every finding of the one file is on some page"
    assert len(rows) == first["total"] == len({json.dumps(row, sort_keys=True) for row in rows})
    assert first["counts"]["errors"] >= _UNDRAWN
    assert len(first["items"]) < _UNDRAWN, "the page is of findings: one file does not fill it whole"
    assert all(row["path"].endswith(f"{_DIAGRAM}.puml") for row in rows if row.get("code") == "E309")


def test_the_messages_of_a_page_are_the_ones_its_rows_name(repo: Path) -> None:
    page = _verify(limit=5)

    assert len(page["items"]) == 5
    assert set(page["messages"]) == {row["message_key"] for row in page["items"]}


def test_limit_counts_findings_so_any_page_can_be_made_smaller(repo: Path) -> None:
    first = _verify(limit=1)
    second = _verify(limit=1, cursor=first["next_cursor"])

    assert len(first["items"]) == len(second["items"]) == 1
    assert first["items"] != second["items"]
    assert first["total"] > _UNDRAWN


def test_one_files_own_report_is_read_in_pages(repo: Path) -> None:
    path = f"diagram-catalog/diagrams/{_DIAGRAM}.puml"

    issues, first = _walk("issues", path=path)

    assert first["valid"] is False and first["counts"]["errors"] >= _UNDRAWN
    assert len(first["issues"]) < len(issues) == first["total"], "more than one page, and all of it read"
    undrawn = {issue["message"] for issue in issues if issue["code"] == "E309"}
    assert len(undrawn) == _UNDRAWN, "no finding lost or repeated between two pages"


def test_fields_narrows_each_finding_to_the_keys_named(repo: Path) -> None:
    path = f"diagram-catalog/diagrams/{_DIAGRAM}.puml"

    whole = _verify(limit=3, fields=["path", "code", "severity"])
    one_file = _verify(path=path, limit=3, fields=["code", "severity"])

    assert [list(row) for row in whole["items"]] == [["path", "code", "severity"]] * 3
    assert whole["next_cursor"] is not None and whole["total"] > 3, "the page's own keys are kept"
    assert [list(issue) for issue in one_file["issues"]] == [["code", "severity"]] * 3
    assert one_file["valid"] is False and one_file["total"] > 3


def test_advice_follows_everything_that_is_wrong(repo: Path) -> None:
    whole = mcp.artifact_create_entity(
        artifact_type="process", name="Order Handling", status="active", dry_run=False, repo_root=str(repo),
    )
    for step in ("First", "Second"):
        part = mcp.artifact_create_entity(
            artifact_type="process", name=f"Order Handling {step}", dry_run=False, repo_root=str(repo),
        )
        added = mcp.artifact_add_connection(
            source_entity=whole["artifact_id"], connection_type="archimate-composition",
            target_entity=part["artifact_id"], dry_run=False, repo_root=str(repo),
        )
        assert added["wrote"], added

    rows, first = _walk("items")

    severities = [row["severity"] for row in rows if "severity" in row]
    assert first["counts"]["advice"] >= 1 and "advice" in severities
    assert severities == sorted(severities, key=lambda severity: severity == "advice"), (
        "no advice row comes before an error or a warning"
    )


def _note(alias: str, text: str, left: float) -> DrawnElement:
    return DrawnElement(
        alias=alias, extent=Extent(left, 0, left + 100, 40), inside=None,
        words=tuple(MeasuredWord(word, Point(left + 10, 24), 60) for word in text.split()),
    )


def test_a_message_quotes_a_long_label_up_to_a_stated_length() -> None:
    long_text = " ".join(f"word{number}" for number in range(300))
    course = (Point(100, 20), Point(400, 20))
    picture = RenderedPicture(
        canvas=Extent(0, 0, 1000, 1000),
        elements={
            "n_first": _note("n_first", long_text, 0), "n_second": _note("n_second", long_text, 400),
            "n_between": _note("n_between", long_text, 200),
        },
        boxes={},
        relations=(DrawnRelation(ends=("n_first", "n_second"), line_type="dependency", path=course, course=course),),
    )

    through = next(issue for issue in picture_issues(picture, "a-view.puml") if issue.code == "W371")

    assert len(through.message) < 3 * (LABEL_CHARACTERS_QUOTED + 120), through.message
    assert long_text not in through.message
    for alias in ("n_first", "n_second", "n_between"):
        assert f"of the {len(long_text)} characters on the shape {alias}" in through.message
    assert f"the first {LABEL_CHARACTERS_QUOTED} " in through.message


def test_details_that_grow_with_the_picture_are_left_to_the_full_answer(tmp_path: Path) -> None:
    places = [{"shapes": [f"A{number}", f"B{number}"], "described": f"«Shape {number}» and «Other {number}»"}
              for number in range(200)]
    path = tmp_path / "a-view.puml"
    result = VerificationResult(path=path, file_type="diagram", issues=[
        Issue(Severity.WARNING, "W372", "The rendered picture has shapes drawn over each other.", str(path),
              details={"places": places}),
        Issue(Severity.ERROR, "E335", "Claimed twice.", str(path), details={"artifact_id": "APP@1.a"}),
    ])

    def issues(detail: Detail) -> list[dict[str, Any]]:
        return file_issues_page(result, roots=[tmp_path], request=PageRequest(), detail=detail)["issues"]

    grown, small = issues("summary")
    assert "details" not in grown and grown["details_omitted_bytes"] > DETAILS_BYTES_IN_SUMMARY
    assert small["details"] == {"artifact_id": "APP@1.a"}, "details that name a subject are always stated"
    assert issues("full")[0]["details"] == {"places": places}
