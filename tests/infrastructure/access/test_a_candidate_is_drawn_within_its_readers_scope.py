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

import asyncio
import json
import re
from pathlib import Path
from typing import Any

import pytest
from mcp.server.context import ServerRequestContext
from mcp.shared.exceptions import MCPError
from mcp.types import CallToolRequestParams
from starlette.requests import Request

from src.application.artifacts.repository import ArtifactRepository
from src.application.artifacts.visibility import UNRESTRICTED
from src.application.change_sets.candidate_recorded_form import to_mapping
from src.application.identity.tokens import mint_token, principal_of_token
from src.domain.artifact_id import connection_id, stable_conn_id
from src.domain.identity.token_scope import TokenScope
from src.infrastructure.app_bootstrap import process_runtime_catalogs
from src.infrastructure.artifact_index import shared_artifact_index
from src.infrastructure.backend.authentication import PRINCIPAL_KEY
from src.infrastructure.candidates.service import CandidateService
from src.infrastructure.mcp import mcp_artifact_server
from src.infrastructure.mcp.operation_server import enforce_tool_access
from src.infrastructure.rendering.generate_static_includes import generate_static_includes
from src.infrastructure.rest.routers import state
from tests.support.access_fixtures import ENGAGEMENT, ServedAccounts, out_of_the_way_of_the_limits, serving_accounts
from tests.support.identity_fixtures import NOW, account
from tests.support.scoped_corpus import INSIDE, OPEN_A, OPEN_B, OPEN_VIEW, diagram_in
from tests.support.search_visibility_fixtures import write_file

GOAL = "GOL@1000000301.Goal.widget-goal"
TOWARDS_A = stable_conn_id(connection_id(GOAL, OPEN_A, "archimate-association"))
NO_VIEW = "DIA@1000000296.NoSuch.widget-no-view"

_NO_REQUIREMENTS = '''
@id("requirements-are-read-by-nobody")
forbid(principal, action in Action::"read", resource)
when { resource is Collection && resource.type == "requirement" };
'''
#: What only the requirements, their relation and the diagram drawing them say.
_HIDDEN = ("Widget Alpha", "Widget Beta", "Widget view 1000000207", OPEN_A, OPEN_B, INSIDE, TOWARDS_A)


def _entity(root: Path, artifact_id: str, artifact_type: str, name: str, *, to: tuple[str, ...] = ()) -> None:
    """An entity in the group `open`, with the display block a picture draws it by, related to *to*."""
    folder = root / "projects" / "open" / "model" / "motivation" / artifact_type
    prefix, random = artifact_id.split("@")[0], artifact_id.split(".")[1]
    write_file(folder / f"{artifact_id}.md", (
        f"---\nartifact-id: {artifact_id}\nartifact-type: {artifact_type}\nname: {name}\nversion: 0.1.0\n"
        f"status: draft\nlast-updated: '2026-01-01'\n---\n\n<!-- \u00a7content -->\n\n## {name}\n\n"
        f"About the {name}.\n\n"
        f"<!-- \u00a7display -->\n\n### archimate\n\n```yaml\nlabel: {name}\nalias: {prefix}_{random}\n```\n"
    ))
    if to:
        write_file(folder / f"{artifact_id}.outgoing.md", (
            f"---\nsource-entity: {artifact_id}\nversion: 0.1.0\nstatus: draft\n---\n\n<!-- \u00a7connections -->\n\n"
            + "".join(f"### archimate-association \u2192 {target}\n\n" for target in to)
        ))


def _corpus(tmp_path: Path) -> Path:
    """A goal related to a requirement, which is related to another; a diagram that draws the two."""
    root = tmp_path / "engagements" / ENGAGEMENT / "architecture-repository"
    _entity(root, GOAL, "goal", "Widget Goal", to=(OPEN_A,))
    _entity(root, OPEN_A, "requirement", "Widget Alpha", to=(OPEN_B,))
    _entity(root, OPEN_B, "requirement", "Widget Beta")
    diagram_in(root, "open", OPEN_VIEW, [OPEN_A, OPEN_B], [INSIDE])
    generate_static_includes(root)
    return root


@pytest.fixture(scope="module")
def served(tmp_path_factory: pytest.TempPathFactory) -> tuple[ServedAccounts, Path, Any, dict[str, str]]:
    tmp_path = tmp_path_factory.mktemp("withheld")
    root = _corpus(tmp_path)
    _serve(root)
    repo = ArtifactRepository(shared_artifact_index(root), scope=UNRESTRICTED)
    accounts = out_of_the_way_of_the_limits(serving_accounts(
        tmp_path / "accounts", deployment_policies=_NO_REQUIREMENTS,
        entity_types=lambda _engagement: {record.artifact_type for record in repo.list_entities()},
    ))
    wendy = account(accounts.identity, "wendy")
    minted = mint_token(
        accounts.identity, wendy.id, name="agent", scope=TokenScope(engagements=frozenset({ENGAGEMENT}), write=True),
        now=NOW,
    )
    service = CandidateService(root)  # the fixture's own set-up, bound to nobody: it reads everything
    candidates = {
        "requirements": service.create({"name": "Rework", "scope": [GOAL, OPEN_A, OPEN_B]})["record"]["id"],
        "goal": service.create({"name": "Rework", "scope": [GOAL]})["record"]["id"],
    }
    for name, diagram in (("unreadable diagram", OPEN_VIEW), ("missing diagram", NO_VIEW)):
        created = service.create({"name": "Rework", "scope": [GOAL]})
        drawn = to_mapping(service.store.require(created["record"]["id"])) | {"diagram": diagram}
        candidates[name] = service.save(drawn, created["version"], ref=created["record"]["id"])["record"]["id"]
    return accounts, root, principal_of_token(accounts.identity, minted.text, source=None, now=NOW), candidates


def _serve(root: Path) -> None:
    state.init_state(ArtifactRepository(shared_artifact_index(root), scope=UNRESTRICTED), root, None)


def _rest(served: tuple[ServedAccounts, Path, Any, dict[str, str]], candidate: str) -> dict[str, str]:
    accounts, root, _wendy, _candidates = served
    _serve(root)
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
    _serve(root)
    request = Request({"type": "http", "app": accounts.app, "state": {PRINCIPAL_KEY: wendy}, "headers": []})
    params = {"name": tool, "arguments": {**arguments, "repo_root": str(root)}}
    context = ServerRequestContext(
        session=None, lifespan_context=None, protocol_version=None,  # type: ignore[arg-type]
        method="tools/call", params=params, request_id=1, request=request,
    )
    entry = mount._lowlevel_server.get_request_handler("tools/call")  # noqa: SLF001

    async def the_tool(ctx: Any) -> Any:
        return await entry.handler(ctx, CallToolRequestParams(name=tool, arguments=params["arguments"]))

    try:
        answer = asyncio.run(enforce_tool_access(context, the_tool))
    except MCPError as refusal:
        return f"refused {refusal} {refusal.data}"
    wire = answer.model_dump(by_alias=True, mode="json") if hasattr(answer, "model_dump") else dict(answer)
    return json.dumps(wire, sort_keys=True)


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
    return [f"{asked}: {hidden}" for asked, said in answers.items() for hidden in _HIDDEN if hidden in said]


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
    root = _corpus(tmp_path)
    ontology = process_runtime_catalogs().ontology
    drawing = CandidateService(root).drawing(None, [GOAL, OPEN_A, OPEN_B], "Rework", ontology)

    assert drawing is not None and "Widget Alpha" in json.dumps(drawing)
