"""A candidate is drawn, compared and saved as a diagram within its reader's scope, over REST and MCP. [B197]

A candidate is read by a role on the whole engagement, so what can still be out of its reader's scope is
what a policy keeps from them inside it: here, every requirement. The candidate service read the model
unrestricted, so a candidate whose scope names requirements drew them for a reader who may not read them —
their names in the picture, the relation between them, and their number in a save's preview — and a
candidate drawn on a stored diagram the reader cannot read served that diagram's picture.

Hidden content is answered as absent (`application.artifacts.scoped_store`): a candidate that names
requirements besides a goal is answered exactly as one that names the goal alone, and one drawn on a
diagram the reader cannot read as one drawn on a diagram that is not stored. Nothing counts what is left out.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pytest

from src.application.change_sets.candidate_recorded_form import to_mapping
from src.infrastructure.app_bootstrap import process_runtime_catalogs
from src.infrastructure.candidates.service import CandidateService
from src.infrastructure.mcp import mcp_artifact_server
from tests.support.access_fixtures import ServedAccounts
from tests.support.scoped_corpus import OPEN_A, OPEN_B, OPEN_VIEW
from tests.support.tool_calls import called_as
from tests.support.withheld_requirements import GOAL, HIDDEN, corpus, restricted_reader, serve

NO_VIEW = "DIA@1000000296.NoSuch.widget-no-view"


@pytest.fixture(scope="module")
def served(tmp_path_factory: pytest.TempPathFactory) -> tuple[ServedAccounts, Path, Any, dict[str, str]]:
    tmp_path = tmp_path_factory.mktemp("withheld")
    reader = restricted_reader(tmp_path, corpus(tmp_path))
    service = CandidateService(reader.root)  # the fixture's own set-up, bound to nobody: it reads everything
    candidates = {
        "requirements": service.create({"name": "Rework", "scope": [GOAL, OPEN_A, OPEN_B]})["record"]["id"],
        "goal": service.create({"name": "Rework", "scope": [GOAL]})["record"]["id"],
    }
    for name, diagram in (("unreadable diagram", OPEN_VIEW), ("missing diagram", NO_VIEW)):
        created = service.create({"name": "Rework", "scope": [GOAL]})
        drawn = to_mapping(service.store.require(created["record"]["id"])) | {"diagram": diagram}
        candidates[name] = service.save(drawn, created["version"], ref=created["record"]["id"])["record"]["id"]
    return reader.accounts, reader.root, reader.wendy, candidates


def _rest(served: tuple[ServedAccounts, Path, Any, dict[str, str]], candidate: str) -> dict[str, str]:
    accounts, root, _wendy, _candidates = served
    serve(root)
    browser = accounts.client()
    assert accounts.log_in(browser, "wendy").status_code == 200
    version = browser.get(f"/api/candidates/{candidate}").json()["version"]
    reads = {
        f"GET {path}": browser.get(f"/api/candidates/{candidate}{path}")
        for path in ("/picture", "/picture/context", "/diff")
    }
    reads["POST /save-as-diagram"] = browser.post(
        f"/api/candidates/{candidate}/save-as-diagram", json={"based_on": version}, headers=accounts.page_headers,
    )
    return {asked: f"{answer.status_code} {answer.text}" for asked, answer in reads.items()}


Served = tuple[ServedAccounts, Path, Any, dict[str, str]]


def _tool(served: Served, mount: Any, tool: str, arguments: dict[str, Any]) -> str:
    accounts, root, wendy, _candidates = served
    serve(root)
    return called_as(accounts, wendy, mount, tool, arguments, root)


def _mcp(served: tuple[ServedAccounts, Path, Any, dict[str, str]], candidate: str) -> dict[str, str]:
    version = json.loads(_tool(served, mcp_artifact_server.mcp_read, "candidate_read", {"artifact_id": candidate}))
    based_on = version["structuredContent"]["version"]
    return {
        "candidate_compare": _tool(
            served, mcp_artifact_server.mcp_read, "candidate_compare", {"artifact_id": candidate},
        ),
        "candidate_save_diagram": _tool(
            served, mcp_artifact_server.mcp_write, "candidate_save_diagram",
            {"artifact_id": candidate, "based_on": based_on, "dry_run": True},
        ),
    }


def _apart_from(answers: dict[str, str], candidate: str, *others: str) -> dict[str, str]:
    """The answers with the candidate's own id, and each of *others*, said as a placeholder."""
    def plain(text: str) -> str:
        for one in (candidate, *others):
            text = text.replace(one, "<named>")
        return re.sub(r'\\?"(version|revision|request_id)\\?": ?\\?"[^"\\]*\\?"', r'"\1": "<v>"', text)

    return {asked: plain(said) for asked, said in answers.items()}


def _told(answers: dict[str, str]) -> list[str]:
    return [f"{asked}: {hidden}" for asked, said in answers.items() for hidden in HIDDEN if hidden in said]


@pytest.mark.parametrize("surface", [_rest, _mcp], ids=["REST", "MCP"])
def test_a_candidate_naming_what_its_reader_cannot_see_is_drawn_as_one_naming_only_what_they_see(
    served: tuple[ServedAccounts, Path, Any, dict[str, str]], surface: Any,
) -> None:
    candidates = served[3]
    naming_more = surface(served, candidates["requirements"])
    naming_the_goal = surface(served, candidates["goal"])

    assert _told(naming_more) == []
    assert _apart_from(naming_more, candidates["requirements"]) == _apart_from(naming_the_goal, candidates["goal"])


@pytest.mark.parametrize("surface", [_rest, _mcp], ids=["REST", "MCP"])
def test_a_candidate_drawn_on_a_diagram_its_reader_cannot_read_is_drawn_as_one_on_a_diagram_not_stored(
    served: tuple[ServedAccounts, Path, Any, dict[str, str]], surface: Any,
) -> None:
    candidates = served[3]
    on_the_unreadable = surface(served, candidates["unreadable diagram"])
    on_the_missing = surface(served, candidates["missing diagram"])

    assert _told(on_the_unreadable) == []
    assert _apart_from(on_the_unreadable, candidates["unreadable diagram"], OPEN_VIEW) == _apart_from(
        on_the_missing, candidates["missing diagram"], NO_VIEW,
    )


def test_a_reader_of_everything_is_drawn_the_requirements(tmp_path: Path) -> None:
    """The same candidate, read by the system: the requirements are there to be withheld."""
    root = corpus(tmp_path)
    ontology = process_runtime_catalogs().ontology
    drawing = CandidateService(root).drawing(None, [GOAL, OPEN_A, OPEN_B], "Rework", ontology)

    assert drawing is not None and "Widget Alpha" in json.dumps(drawing)
