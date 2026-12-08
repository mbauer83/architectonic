"""Every canvas command an agent can do through MCP with the result the canvas gets through REST (A-02.41).

`tests/fixtures/canvas_commands.json` lists each command of the canvas editor with the named operation it is
on the diagram page and on a candidate's, and the request that carries it. Each request is sent through
REST to one copy of a model and through MCP to another, and the two repositories must then be the same,
file for file. The request must also state the command's operation as the backend reads it
(`operation_catalog`), which is what a policy is decided on. The GUI's own table is held to the same
fixture by `canvasCommands.test.ts`.
"""

from __future__ import annotations

import difflib
import json
import re
from collections.abc import Iterator, Mapping
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import TypeAdapter

from src.application.artifacts.repository import ArtifactRepository
from src.application.artifacts.visibility import UNRESTRICTED
from src.application.operation_catalog import OPERATION_CATALOG
from src.domain.artifact_id import stable_id
from src.domain.repository.frontmatter import parse_frontmatter
from src.infrastructure.artifact_index import shared_artifact_index
from src.infrastructure.candidate_wire import CandidateHeader, RecordedEdit
from src.infrastructure.diagram_composition import DiagramReplacement
from src.infrastructure.diagram_layout_wire import LayoutPatch
from src.infrastructure.mcp.artifact_mcp import candidate_tools
from src.infrastructure.mcp.artifact_mcp.delete_tools import artifact_delete_diagram
from src.infrastructure.mcp.artifact_mcp.layout_tools import artifact_arrange_diagram, artifact_replace_diagram
from src.infrastructure.mcp.mcp_artifact_server import artifact_create_diagram
from src.infrastructure.rest.routers import candidates
from src.infrastructure.rest.routers import state as s
from src.infrastructure.rest.routers.diagrams.router import router as diagrams_router
from src.infrastructure.stated_operations import arrangement_operations, recorded_operations, replacement_operations
from tests.support.api_app import build_api_app
from tests.support.rendered_pictures import RenderedModel, copy_rendered_model, plantuml_available
from tests.support.rest_state import reset_state_for_test

pytestmark = pytest.mark.skipif(not plantuml_available(), reason="plantuml.jar not found")

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "canvas_commands.json"
COMMANDS: list[dict[str, Any]] = json.loads(FIXTURE.read_text(encoding="utf-8"))["commands"]
SCENE = "groupings"
NEW_ELEMENT = "APP@1790000000.LdgrAbC.ledger"
CANDIDATE = "CAND@1790000000.PrtyAbC.parity"
EDITS = TypeAdapter(list[RecordedEdit])
_TIMESTAMP = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(\.\d+)?(Z|[+-]\d\d:\d\d)?")
#: A box made in the write is given an id of its own on each side.
_MINTED_BOX = re.compile(r"\bg-[A-Za-z0-9]{6}\b")
#: What revision of its model a candidate was recorded against is read from where the model is.
_REVISION = re.compile(r"repository-revision: .*")


def _writing(page: str, *, scened: bool = False) -> list[Any]:
    """The commands that write on *page*: over the model's picture, or (*scened*) over a scene of their own."""
    return [
        pytest.param(one, id=one["command"]) for one in COMMANDS
        if one[page]["operation"] is not None and ("scene" in one) == scened
    ]


class _Names:
    """The fixture's placeholders, as this copy of the model spells them."""

    def __init__(self, ids: Mapping[str, str], groupings: list[dict[str, Any]]) -> None:
        self._ids = ids
        self._groupings = {one["label"]: one["id"] for one in _every_grouping(groupings) if "id" in one}

    def _one(self, text: str) -> str:
        kind, _, name = text.partition(":")
        match kind:
            case "$id":
                return self._ids[name]
            case "$key":
                return stable_id(self._ids[name])
            case "$rel":
                source, connection_type, target = name.split(" ")
                return f"{stable_id(self._ids[source])}---{stable_id(self._ids[target])}@@{connection_type}"
            case "$grouping":
                return self._groupings[name]
            case "$new":
                return NEW_ELEMENT
        return text

    def entity(self, named: str) -> str:
        """An entity a request adds or drops: by nickname, or by a placeholder."""
        return self._one(named if named.startswith("$") else f"$id:{named}")

    def __call__(self, value: Any) -> Any:
        if isinstance(value, str):
            return self._one(value) if value.startswith("$") else value
        if isinstance(value, list):
            return [self(one) for one in value]
        if isinstance(value, dict):
            return {self(key): self(one) for key, one in value.items()}
        return value


def _every_grouping(groupings: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [found for one in groupings for found in (one, *_every_grouping(one.get("groups", [])))]


def _ends(connection: str) -> set[str]:
    source, _, rest = connection.partition("---")
    return {stable_id(source), stable_id(rest.partition("@@")[0])}


def _stored(path: Path) -> dict[str, Any]:
    return parse_frontmatter(path.read_text(encoding="utf-8"))


def _names(model: RenderedModel, path: Path) -> _Names:
    return _Names(model.ids, _stored(path).get("authored-groupings") or [])


def _replacement(path: Path, request: Mapping[str, Any], names: _Names) -> dict[str, Any]:
    """The diagram as stored, with what *request* changes in it, as the canvas sends a save."""
    stored = _stored(path)
    dropped = {stable_id(names.entity(one)) for one in request.get("drop_entities", [])}
    unlinked = {stable_id(one) for one in names(request.get("drop_connections", []))}
    added = [names.entity(one) for one in request.get("add_entities", [])]
    return {
        "diagram_type": stored["diagram-type"], "name": stored["name"],
        "entity_ids": [one for one in stored.get("entity-ids-used") or [] if stable_id(one) not in dropped] + added,
        "connection_ids": [
            one for one in stored.get("connection-ids-used") or []
            if not (_ends(one) & dropped) and stable_id(one) not in unlinked
        ] + names(request.get("add_connections", [])),
        "authored_groupings": stored.get("authored-groupings"), "diagram_entities": stored.get("diagram-entities"),
        "dry_run": False, **names(request.get("fields", {})),
    }


def _text(path: Path) -> str:
    text = path.read_bytes().decode("utf-8", errors="replace")
    return _REVISION.sub("repository-revision: <read>", _MINTED_BOX.sub("g-<new>", _TIMESTAMP.sub("<when>", text)))


def _tree(repo: Path) -> dict[str, str]:
    """Every file of the repository, as text, with the moments things were written at and new box ids taken out."""
    return {
        str(path.relative_to(repo)): _text(path)
        for path in sorted(repo.rglob("*"))
        if path.is_file() and not any(part.startswith(".") for part in path.relative_to(repo).parts)
    }


def _assert_same(over_rest: Path, over_mcp: Path) -> None:
    """The two repositories hold the same files with the same text; where not, the lines that differ."""
    rest, mcp = _tree(over_rest), _tree(over_mcp)
    assert rest.keys() == mcp.keys()
    differences = [
        "\n".join(difflib.unified_diff(rest[name].splitlines(), mcp[name].splitlines(), name, name, lineterm=""))
        for name in rest if rest[name] != mcp[name]
    ]
    assert not differences, "\n".join(differences)


@pytest.fixture
def sides(
    rendered_model_original: RenderedModel, tmp_path: Path,
) -> Iterator[tuple[RenderedModel, RenderedModel, TestClient]]:
    """Two copies of the model: one the REST client writes, the other MCP."""
    over_rest = copy_rendered_model(rendered_model_original, tmp_path / "rest")
    over_mcp = copy_rendered_model(rendered_model_original, tmp_path / "mcp")
    for side in (over_rest, over_mcp):
        # The sideways scene was turned by hand, unmarked: a re-sync keeps it as drawn, so a relation it draws
        # is not deleted from the model under it. The commands are about the generated scene.
        sideways = Path(side.scenes["left-to-right"].path).stem
        assert artifact_delete_diagram(artifact_id=sideways, dry_run=False, repo_root=str(side.repo))["wrote"]
    s.init_state(ArtifactRepository(shared_artifact_index([over_rest.repo]), scope=UNRESTRICTED), over_rest.repo, None)
    try:
        with TestClient(build_api_app(diagrams_router, candidates.router)) as client:
            yield over_rest, over_mcp, client
    finally:
        reset_state_for_test()



def _over_rest(
    model: RenderedModel, client: TestClient, request: Mapping[str, Any], scene: Path | None = None,
) -> frozenset[str]:
    path = scene or Path(model.scenes[SCENE].path)
    names = _names(model, path)
    if request["carrier"] == "patch":
        patch = names(request["patch"])
        answer = client.patch(f"/api/diagrams/{path.stem}/layout", json={"patch": patch, "dry_run": False})
        stated = arrangement_operations(LayoutPatch.model_validate(patch), None)
    else:
        body = _replacement(path, request, names)
        answer = client.put(f"/api/diagrams/{path.stem}", json=body)
        stated = replacement_operations(DiagramReplacement.model_validate(body))
    assert answer.status_code == 200 and answer.json()["wrote"] is True, answer.text
    return stated


def _over_mcp(model: RenderedModel, request: Mapping[str, Any], scene: Path | None = None) -> None:
    path = scene or Path(model.scenes[SCENE].path)
    names = _names(model, path)
    if request["carrier"] == "patch":
        answer = artifact_arrange_diagram(
            artifact_id=path.stem, patch=LayoutPatch.model_validate(names(request["patch"])), dry_run=False,
            repo_root=str(model.repo),
        )
    else:
        replacement = DiagramReplacement.model_validate(_replacement(path, request, names))
        answer = artifact_replace_diagram(artifact_id=path.stem, replacement=replacement, repo_root=str(model.repo))
    assert answer["wrote"] is True, answer


_CARRIERS = {"replace": ("diagrams_replace_diagram", "artifact_replace_diagram"),
             "patch": ("diagrams_patch_diagram_layout", "artifact_arrange_diagram")}


@pytest.mark.verifies("REQ@1795678685.0iGUiHR")
@pytest.mark.parametrize("command", _writing("diagram"))
def test_a_diagram_command_writes_the_same_over_mcp_as_over_rest(
    command: dict[str, Any], sides: tuple[RenderedModel, RenderedModel, TestClient],
) -> None:
    over_rest, over_mcp, client = sides
    request, operation = command["diagram"]["request"], command["diagram"]["operation"]
    if "given" in request:  # each side through its own surface, so each reads what it wrote
        given = {"carrier": "patch" if "patch" in request["given"] else "replace", **request["given"]}
        _over_rest(over_rest, client, given)
        _over_mcp(over_mcp, given)

    stated = _over_rest(over_rest, client, request)
    _over_mcp(over_mcp, request)

    assert operation in stated
    assert set(_CARRIERS[request["carrier"]]) <= OPERATION_CATALOG[operation].carriers
    _assert_same(over_rest.repo, over_mcp.repo)


#: The diagrams of a type's own content the part commands are sent over, created alike on each side.
_SCENES: dict[str, dict[str, Any]] = {
    "activity": {
        "diagram_type": "activity", "name": "Ordering", "artifact_id": "ACT@1790000000.OrdrAb.ordering",
        "diagram_entities": {"swimlane": [{"id": "you", "label": "You"}, {"id": "sys", "label": "System"}],
                             "action": [{"id": "a1", "label": "Order"}, {"id": "a2", "label": "Pay"}]},
        "diagram_connections": [
            {"id": "a1-lane", "conn_type": "step-in-lane", "source": "a1", "target": "you"},
            {"id": "a2-lane", "conn_type": "step-in-lane", "source": "a2", "target": "you"},
            {"id": "f1", "conn_type": "step-flow", "source": "a1", "target": "a2"},
        ],
    },
    "datatype": {
        "diagram_type": "datatype", "name": "Orders", "artifact_id": "DTD@1790000000.OrdrAb.orders",
        "diagram_entities": {"classifier": [{
            "id": "CLF@1790000000.OrdrAb.order", "label": "Order", "classifier_kind": "class",
            "attributes": [{"id": "at1", "name": "total"}],
        }]},
    },
}


def _scene(model: RenderedModel, name: str) -> Path:
    stated = _SCENES[name]
    answer = artifact_create_diagram(**stated, dry_run=False, repo_root=str(model.repo))
    assert answer["wrote"] is True, answer
    return next(model.repo.rglob(f"{stated['artifact_id']}.puml"))


@pytest.mark.verifies("REQ@1795678685.0iGUiHR")
@pytest.mark.parametrize("command", _writing("diagram", scened=True))
def test_a_part_command_writes_the_same_over_mcp_as_over_rest(
    command: dict[str, Any], rendered_model_original: RenderedModel, tmp_path: Path,
) -> None:
    over_rest = copy_rendered_model(rendered_model_original, tmp_path / "rest")
    over_mcp = copy_rendered_model(rendered_model_original, tmp_path / "mcp")
    rest_scene, mcp_scene = _scene(over_rest, command["scene"]), _scene(over_mcp, command["scene"])
    request, operation = command["diagram"]["request"], command["diagram"]["operation"]
    s.init_state(ArtifactRepository(shared_artifact_index([over_rest.repo]), scope=UNRESTRICTED), over_rest.repo, None)
    try:
        with TestClient(build_api_app(diagrams_router)) as client:
            if "given" in request:
                given = {"carrier": "replace", **request["given"]}
                _over_rest(over_rest, client, given, rest_scene)
                _over_mcp(over_mcp, given, mcp_scene)
            stated = _over_rest(over_rest, client, request, rest_scene)
            _over_mcp(over_mcp, request, mcp_scene)
    finally:
        reset_state_for_test()

    assert stated == {operation}
    _assert_same(over_rest.repo, over_mcp.repo)


def _candidate(model: RenderedModel) -> str:
    header = CandidateHeader.model_validate({"name": "Parity", "id": CANDIDATE, "scope": list(model.ids.values())})
    return str(candidate_tools.candidate_create(header, repo_root=str(model.repo))["version"])


@pytest.mark.parametrize("command", _writing("candidate"))
def test_a_candidate_command_records_the_same_over_mcp_as_over_rest(
    command: dict[str, Any], sides: tuple[RenderedModel, RenderedModel, TestClient],
) -> None:
    over_rest, over_mcp, client = sides
    edits = _Names(over_rest.ids, [])(command["candidate"]["request"]["edits"])
    operation = command["candidate"]["operation"]

    answer = client.post(f"/api/candidates/{CANDIDATE}/operations",
                         json={"based_on": _candidate(over_rest), "operations": edits})
    candidate_tools.candidate_record(CANDIDATE, _candidate(over_mcp), EDITS.validate_python(edits),
                                      repo_root=str(over_mcp.repo))

    assert answer.status_code == 200, answer.text
    assert operation in recorded_operations(EDITS.validate_python(edits))
    assert {"candidates_record_operation", "candidate_record"} <= OPERATION_CATALOG[operation].carriers
    _assert_same(over_rest.repo, over_mcp.repo)


def test_every_command_of_the_fixture_names_an_operation_of_the_catalog_or_none() -> None:
    named = {one[page]["operation"] for one in COMMANDS for page in ("diagram", "candidate")} - {None}
    assert named <= OPERATION_CATALOG.keys()
    assert len({one["command"] for one in COMMANDS}) == len(COMMANDS)


def test_an_element_created_with_no_group_is_refused_over_both(
    sides: tuple[RenderedModel, RenderedModel, TestClient],
) -> None:
    """A canvas create with an empty project was accepted and filed the element under `projects/model/`,
    where the index reads nothing. It is refused on both surfaces, and neither repository changes."""
    over_rest, over_mcp, client = sides
    before = _tree(over_rest.repo)
    request = {"carrier": "replace", "add_entities": ["$new"], "fields": {"commands": [{
        "op": "model.element.create", "artifact_id": "$new", "artifact_type": "application-component",
        "name": "Ledger", "group": ""}]}}
    path = Path(over_rest.scenes[SCENE].path)

    answer = client.put(f"/api/diagrams/{path.stem}", json=_replacement(path, request, _names(over_rest, path)))
    mcp_path = Path(over_mcp.scenes[SCENE].path)
    replacement = DiagramReplacement.model_validate(_replacement(mcp_path, request, _names(over_mcp, mcp_path)))
    try:
        refused_over_mcp = artifact_replace_diagram(
            artifact_id=mcp_path.stem, replacement=replacement, repo_root=str(over_mcp.repo),
        )["wrote"] is False
    except ValueError as refusal:
        refused_over_mcp = "group" in str(refusal).lower()

    assert answer.status_code != 200 or answer.json()["wrote"] is False, answer.text
    assert "group" in answer.text.lower(), answer.text
    assert refused_over_mcp
    assert _tree(over_rest.repo) == before
    _assert_same(over_rest.repo, over_mcp.repo)
