"""A candidate's record answers a reader only what they may see, counts the rest, and keeps it. [B199]

After B197 a candidate is drawn, compared and saved within its reader's scope, but the record itself — the
read (`GET /api/candidates/{id}`, `candidate_read`), the list and every write's answer — gave its scope, its
operations, what it satisfies and the diagram it is drawn on verbatim: hidden ids, whose slugs carry names,
and an operation's base, which carries the hidden entity's fields.

The owner's rule (2026-12-08): the reader is answered what they may see and told how many items are outside
their reach (`outside_reach`); an edit by them keeps those items untouched; an edit that names one is refused
as one naming nothing stored is, so the refusal does not say whether it exists.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Callable

import pytest

from src.application.change_sets.candidate_recorded_form import to_mapping
from src.infrastructure.candidates.service import CandidateService
from src.infrastructure.mcp import mcp_artifact_server as mcp
from tests.support.candidate_reads import whole_record
from tests.support.scoped_corpus import OPEN_A, OPEN_B, OPEN_VIEW
from tests.support.tool_calls import called_as
from tests.support.withheld_requirements import GOAL, HIDDEN, RestrictedReader, corpus, restricted_reader, serve

ABSENT = "REQ@1000000999.NoSuch.widget-nothing"
NO_VIEW = "DIA@1000000296.NoSuch.widget-no-view"
#: Two requirements in its scope, one in what it satisfies, two operations naming them, the diagram drawing them.
OUTSIDE = 6


@pytest.fixture(scope="module")
def reader(tmp_path_factory: pytest.TempPathFactory) -> RestrictedReader:
    tmp_path = tmp_path_factory.mktemp("record")
    return restricted_reader(tmp_path, corpus(tmp_path))


def _mixed(root: Path, *, drawn: bool = True) -> str:
    """A candidate over the goal and both requirements, written by the system, which reads everything."""
    service = CandidateService(root)
    created = service.create(
        {"name": "Rework", "scope": [GOAL, OPEN_A, OPEN_B], "satisfies": [OPEN_A], "answers": [GOAL]},
        [
            {"op": "edit_entity", "artifact_id": GOAL, "field": "name", "value": "Widget Goal Reworked"},
            {"op": "edit_entity", "artifact_id": OPEN_A, "field": "name", "value": "Widget Alpha Reworked"},
            {"op": "add_connection", "source_entity": GOAL, "connection_type": "archimate-association",
             "target_entity": OPEN_B},
        ],
    )
    ref = created["record"]["id"]
    if drawn:
        service.save(to_mapping(service.store.require(ref)) | {"diagram": OPEN_VIEW}, created["version"], ref=ref)
    return str(ref)


def _stored(root: Path, ref: str) -> dict[str, Any]:
    return to_mapping(CandidateService(root).store.require(ref))


# -- the two surfaces, as wendy -----------------------------------------------------------------------------


def _browser(reader: RestrictedReader) -> Any:
    serve(reader.root)
    browser = reader.accounts.client()
    assert reader.accounts.log_in(browser, "wendy").status_code == 200
    return browser


def _rest(reader: RestrictedReader, verb: str, path: str, body: dict[str, Any] | None = None) -> tuple[bool, str]:
    browser = _browser(reader)
    headers = reader.accounts.page_headers if verb != "GET" else None
    answer = browser.request(verb, path, json=body, headers=headers)
    return answer.status_code < 300, answer.text


def _mcp(reader: RestrictedReader, tool: str, arguments: dict[str, Any]) -> tuple[bool, str]:
    serve(reader.root)
    mount = mcp.mcp_read if tool in {"candidate_read", "candidate_list", "candidate_standing"} else mcp.mcp_write
    said = called_as(reader.accounts, reader.wendy, mount, tool, arguments, reader.root)
    return not said.startswith("refused") and not json.loads(said).get("isError"), said


def _answer(said: str) -> dict[str, Any]:
    """A successful answer's body, from either surface."""
    body = json.loads(said)
    return body.get("structuredContent", body)


Surface = Callable[..., tuple[bool, str]]


def _read(reader: RestrictedReader, ref: str, surface: str) -> tuple[bool, str]:
    if surface == "REST":
        return _rest(reader, "GET", f"/api/candidates/{ref}")
    return _mcp(reader, "candidate_read", {"artifact_id": ref})


def _listed(reader: RestrictedReader, surface: str) -> tuple[bool, str]:
    if surface == "REST":
        return _rest(reader, "GET", "/api/candidates?limit=200")
    return _mcp(reader, "candidate_list", {"limit": 200})


def _edit(reader: RestrictedReader, ref: str, based_on: str, patch: dict[str, Any], surface: str) -> tuple[bool, str]:
    if surface == "REST":
        return _rest(reader, "PATCH", f"/api/candidates/{ref}", {"based_on": based_on, "patch": patch})
    return _mcp(reader, "candidate_edit", {"artifact_id": ref, "based_on": based_on, "patch": patch})


def _record(reader: RestrictedReader, ref: str, based_on: str, edit: dict[str, Any], surface: str) -> tuple[bool, str]:
    body = {"based_on": based_on, "operations": [edit]}
    if surface == "REST":
        return _rest(reader, "POST", f"/api/candidates/{ref}/operations", body)
    return _mcp(reader, "candidate_record", {"artifact_id": ref, **body})


def _told(said: str) -> list[str]:
    return [hidden for hidden in HIDDEN if hidden in said]


def _plain(said: str, *named: str) -> str:
    """*said* with each of *named* — in either spelling of an id — as a placeholder."""
    for one in named:
        said = said.replace(one, "<named>").replace(one.rsplit(".", 1)[0], "<named>")
    return re.sub(r'\\?"(version|revision|request_id)\\?": ?\\?"[^"\\]*\\?"', r'"\1": "<v>"', said)


SURFACES = ["REST", "MCP"]


# -- reads ------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("surface", SURFACES)
def test_a_read_answers_what_the_reader_may_see_and_counts_the_rest(reader: RestrictedReader, surface: str) -> None:
    ref = _mixed(reader.root)

    ok, said = _read(reader, ref, surface)

    assert ok, said
    assert _told(said) == []
    answer = _answer(said)
    assert answer["outside_reach"] == OUTSIDE
    assert answer["record"]["scope"] == [GOAL.rsplit(".", 1)[0]] or answer["record"]["scope"] == [GOAL]
    assert "Widget Goal Reworked" in said, "what the reader may see is answered"


@pytest.mark.parametrize("surface", SURFACES)
def test_the_list_answers_what_the_reader_may_see_and_counts_the_rest(reader: RestrictedReader, surface: str) -> None:
    ref = _mixed(reader.root)

    ok, said = _listed(reader, surface)

    assert ok, said
    assert _told(said) == []
    row = next(item for item in _answer(said)["items"] if item["id"] == ref)
    assert row["outside_reach"] == OUTSIDE


@pytest.mark.parametrize("surface", SURFACES)
def test_the_standing_answers_only_what_the_reader_may_see(reader: RestrictedReader, surface: str) -> None:
    ref = _mixed(reader.root)

    ok, said = (
        _rest(reader, "GET", f"/api/candidates/{ref}/standing") if surface == "REST"
        else _mcp(reader, "candidate_standing", {"artifact_id": ref})
    )

    assert ok, said
    assert _told(said) == []


# -- edits ------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("surface", SURFACES)
def test_an_edit_by_the_reader_keeps_what_is_outside_their_reach(reader: RestrictedReader, surface: str) -> None:
    ref = _mixed(reader.root)
    before = _stored(reader.root, ref)
    _ok, said = _read(reader, ref, surface)
    read = _answer(said) if surface == "REST" else whole_record([_answer(said)])
    seen = read["record"]

    ok, said = _edit(reader, ref, read["version"], {
        "name": "Renamed", "scope": seen["scope"], "satisfies": seen.get("satisfies", []),
        "answers": seen.get("answers", []), "changes": seen["changes"],
    }, surface)

    assert ok, said
    assert _told(said) == []
    after = _stored(reader.root, ref)
    assert after["name"] == "Renamed"
    assert after | {"name": before["name"]} == before


@pytest.mark.parametrize("surface", SURFACES)
@pytest.mark.parametrize(("field", "hidden", "absent"), [
    ("scope", [GOAL, OPEN_A], [GOAL, ABSENT]),
    ("satisfies", [OPEN_B], [ABSENT]),
    ("diagram", OPEN_VIEW, NO_VIEW),
])
def test_an_edit_naming_what_is_outside_reach_is_refused_as_one_naming_nothing_stored(
    reader: RestrictedReader, surface: str, field: str, hidden: Any, absent: Any,
) -> None:
    answers = []
    for named, missing in ((hidden, OPEN_A), (absent, ABSENT)):
        ref = _mixed(reader.root, drawn=False)
        before = _stored(reader.root, ref)
        version = _answer(_read(reader, ref, surface)[1])["version"]
        ok, said = _edit(reader, ref, version, {field: named}, surface)
        assert not ok, said
        assert _stored(reader.root, ref) == before
        answers.append(_plain(said, ref, missing, OPEN_B, OPEN_VIEW, NO_VIEW))

    assert answers[0] == answers[1]


@pytest.mark.parametrize("surface", SURFACES)
@pytest.mark.parametrize("edit", [
    lambda one: {"op": "edit_entity", "artifact_id": one, "field": "name", "value": "Probe"},
    lambda one: {"op": "remove_entity", "artifact_id": one},
    lambda one: {"op": "add_connection", "source_entity": GOAL, "connection_type": "archimate-association",
                 "target_entity": one},
    lambda one: {"op": "drop", "artifact_id": one},
], ids=["edit_entity", "remove_entity", "add_connection", "drop"])
def test_an_operation_naming_what_is_outside_reach_is_refused_as_one_naming_nothing_stored(
    reader: RestrictedReader, surface: str, edit: Callable[[str], dict[str, Any]],
) -> None:
    answers = []
    for named in (OPEN_A, ABSENT):
        ref = _mixed(reader.root, drawn=False)
        before = _stored(reader.root, ref)
        version = _answer(_read(reader, ref, surface)[1])["version"]
        ok, said = _record(reader, ref, version, edit(named), surface)
        assert not ok, said
        assert _stored(reader.root, ref) == before
        answers.append(_plain(said, ref, named))

    assert answers[0] == answers[1]
