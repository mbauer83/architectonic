"""A diagram save joins its picture to its elements through the write's own store, and indexes no stage.

Saving a laid-out diagram checks the picture it stores, and draws it: both join each drawn element to the
picture under the alias the element's record states. The records were read from an index of the save's
staging tree, built from scratch on every save by scanning the whole repository — on the self-model 2.2 s
of a 3.8 s save, and more the larger the repository. The stage's own store, the live index with what the
write staged over it, holds the same records, and an element the save created among them.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from src.application.artifacts.repository import ArtifactRepository
from src.application.artifacts.visibility import UNRESTRICTED
from src.application.repo_path_helpers import drawn_from, rendered_path_for, repository_drawn_in
from src.application.verification._verifier_rules_rendered_picture import LAYOUT_NOT_APPLIED_CODE, NO_ROUTE_CODE
from src.domain.diagrams.layout.rendered_picture import RenderedPicture
from src.domain.repository.frontmatter import parse_frontmatter
from src.infrastructure import artifact_index
from src.infrastructure.artifact_index import service, shared_artifact_index
from src.infrastructure.rendering import stated_aliases
from src.infrastructure.rendering.layout.plantuml_svg_reader import read_rendered_picture
from src.infrastructure.rendering.stated_aliases import aliases_stated_at, aliases_stated_for
from src.infrastructure.rest.routers import state as s
from src.infrastructure.rest.routers.diagrams.router import router as diagrams_router
from tests.support.api_app import build_api_app
from tests.support.rendered_pictures import RenderedModel, alias_of, plantuml_available
from tests.support.rest_state import reset_state_for_test

TRANSACTIONS = "/.arch-repo/transactions/"


@pytest.fixture
def model(rendered_model: RenderedModel) -> RenderedModel:
    """A copy of the model built once per worker: each test here writes to its own."""
    return rendered_model


@pytest.fixture
def client(model: RenderedModel) -> Iterator[TestClient]:
    s.init_state(ArtifactRepository(shared_artifact_index([model.repo]), scope=UNRESTRICTED), model.repo, None)
    try:
        with TestClient(build_api_app(diagrams_router)) as served:
            yield served
    finally:
        reset_state_for_test()


@pytest.fixture
def indexes_built(monkeypatch: pytest.MonkeyPatch) -> list[list[str]]:
    """The roots of every artifact index built from here on, one list of mounts per index."""
    built: list[list[str]] = []
    made = service.ArtifactIndex.__init__

    def recorded(self: service.ArtifactIndex, *args: object, **kwargs: object) -> None:
        made(self, *args, **kwargs)  # type: ignore[arg-type]
        built.append([str(mount.root) for mount in self.repo_mounts])

    monkeypatch.setattr(service.ArtifactIndex, "__init__", recorded)
    return built


def _laid_out(model: RenderedModel, client: TestClient) -> tuple[str, Path, list[str]]:
    """The top-to-bottom scene, taken over as a first layout; its id, its file and its element keys."""
    path = Path(model.scenes["top-to-bottom"].path)
    keys = [row["key"] for row in client.get(f"/api/diagrams/{path.stem}/layout/geometry").json()["elements"]]
    taken = client.patch(
        f"/api/diagrams/{path.stem}/layout",
        json={"patch": {"elements": {keys[0]: {"value": {"x": 10, "y": 10}}}}, "dry_run": False},
    )
    assert taken.status_code == 200, taken.text
    return path.stem, path, keys


def _findings(answer: dict[str, object]) -> set[str]:
    verification = answer.get("verification")
    issues = verification.get("issues", []) if isinstance(verification, dict) else []
    return {str(issue.get("code")) for issue in issues if isinstance(issue, dict)}


@pytest.mark.skipif(not plantuml_available(), reason="plantuml.jar not found")
def test_a_save_of_a_laid_out_diagram_builds_no_index_of_its_stage(
    model: RenderedModel, client: TestClient, indexes_built: list[list[str]],
) -> None:
    """Regression: every save built a fresh index of its staging tree to look up each element's alias."""
    artifact_id, path, keys = _laid_out(model, client)
    detail = client.get(f"/api/diagrams/{artifact_id}").json()
    gone = next(id_ for id_ in detail["entity_ids_used"] if id_.startswith(keys[1]))
    indexes_built.clear()

    answer = client.put(f"/api/diagrams/{artifact_id}", json={
        "diagram_type": detail["diagram_type"], "name": detail["name"],
        "entity_ids": [id_ for id_ in detail["entity_ids_used"] if id_ != gone],
        "connection_ids": [id_ for id_ in detail.get("connection_ids_used", []) if gone not in id_],
        "layout_patch": {"elements": {keys[0]: {"value": {"x": 40, "y": 40}, "based_on": {"x": 10, "y": 10}}}},
        "dry_run": False,
    })

    assert answer.status_code == 200, answer.text
    assert answer.json()["wrote"] is True
    assert [roots for roots in indexes_built if any(TRANSACTIONS in root for root in roots)] == []
    assert _findings(answer.json()).isdisjoint({LAYOUT_NOT_APPLIED_CODE, NO_ROUTE_CODE})


@pytest.mark.skipif(not plantuml_available(), reason="plantuml.jar not found")
def test_an_element_the_save_creates_is_joined_to_the_picture_it_stores(
    model: RenderedModel, client: TestClient,
) -> None:
    """Regression: the element exists only in what the save staged. The index of the stage was built before
    the element was written — the save's uniqueness question asks for it first — so the join did not find
    it, and the picture stored it where PlantUML drew it, not where the layout placed it. A join through
    the live repository alone would not find it either."""
    artifact_id, path, _keys = _laid_out(model, client)
    detail = client.get(f"/api/diagrams/{artifact_id}").json()
    proposed = "ROL@1790000000.StAgEd.dispatcher"

    answer = client.put(f"/api/diagrams/{artifact_id}", json={
        "diagram_type": detail["diagram_type"], "name": detail["name"],
        "entity_ids": [*detail["entity_ids_used"], proposed], "connection_ids": detail["connection_ids_used"],
        "commands": [{"op": "model.element.create", "artifact_id": proposed, "name": "Dispatcher",
                      "group": "uncategorized", "summary": "Coordinates dispatch."}],
        "layout_patch": {"elements": {"ROL@1790000000.StAgEd": {"value": {"x": 600, "y": 40}}}},
        "dry_run": False,
    })

    assert answer.status_code == 200, answer.text
    assert answer.json()["wrote"] is True
    assert _findings(answer.json()).isdisjoint({LAYOUT_NOT_APPLIED_CODE, NO_ROUTE_CODE})
    stored = parse_frontmatter(path.read_text(encoding="utf-8")).get("layout")
    assert isinstance(stored, dict) and stored["elements"]["ROL@1790000000.StAgEd"] == {"x": 600, "y": 40}
    # The stored picture is composed from the layout with the new element joined to it: drawn where the
    # layout places it, beside the element placed at (10, 10) — not where PlantUML happened to put it.
    picture = read_rendered_picture(rendered_path_for(path, model.repo, ".svg").read_text(encoding="utf-8"))
    assert isinstance(picture, RenderedPicture), picture
    created, anchor = picture.extent_of(alias_of(proposed)), picture.extent_of(model.alias("customer"))
    assert created is not None and anchor is not None
    assert (round(created.left - anchor.left), round(created.top - anchor.top)) == (590, 30)


class _Records:
    """A store holding the records of *aliases*, by element id, and nothing else."""

    def __init__(self, aliases: dict[str, str]) -> None:
        self.aliases, self.asked = aliases, 0

    def get_entity(self, artifact_id: str) -> object | None:
        self.asked += 1
        alias = self.aliases.get(artifact_id)
        return None if alias is None else type("Record", (), {"display_alias": alias})()


def _a_tree(root: Path) -> Path:
    (root / "diagram-catalog" / "diagrams").mkdir(parents=True)
    return root / "diagram-catalog" / "diagrams" / "D.puml"


def test_a_diagram_in_a_tree_stated_with_records_is_joined_through_them(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The delegation: the records a tree states are what its diagrams are joined through, and no index of
    the tree is asked for."""
    stage = tmp_path / "stage"
    diagram = _a_tree(stage)
    records = _Records({"ACT@1.only.staged": "ACT_only"})

    def no_index(_roots: object) -> object:
        raise AssertionError("an index was asked for")

    monkeypatch.setattr(artifact_index, "shared_artifact_index", no_index)
    with drawn_from(stage, stage, records=lambda: records):
        stated = aliases_stated_for(diagram)
        assert stated("ACT@1.only.staged") == "ACT_only"
        assert stated("ACT@2.not.there") is None
        assert aliases_stated_at(stage)("ACT@1.only.staged") == "ACT_only"
        assert repository_drawn_in(diagram) == stage.resolve()
    assert records.asked == 3


def test_a_preview_tree_still_draws_the_repository_it_is_for(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A tree stated without records draws the index of the repository it is drawn in, not its own."""
    preview, repository = tmp_path / "preview", tmp_path / "repository"
    diagram = _a_tree(preview)
    asked: list[object] = []

    def index_of(roots: list[Path]) -> _Records:
        asked.append(roots)
        return _Records({"ACT@1.in.live": "ACT_live"})

    monkeypatch.setattr(artifact_index, "shared_artifact_index", index_of)
    with drawn_from(preview, repository):
        assert aliases_stated_for(diagram)("ACT@1.in.live") == "ACT_live"
        assert repository_drawn_in(diagram) == repository
    assert asked == [[repository]]


def test_a_stage_still_draws_the_enterprise_elements_served_beside_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An engagement's diagram may draw an enterprise element, which no engagement write stages: joined
    through the stage first, and then through the served enterprise repository's index."""
    stage, enterprise = tmp_path / "stage", tmp_path / "enterprise"
    diagram = _a_tree(stage)
    staged = _Records({"ACT@1.staged.here": "ACT_here"})
    asked: list[object] = []

    def index_of(roots: list[Path]) -> _Records:
        asked.append(roots)
        return _Records({"ACT@3.from.enterprise": "ACT_ent"})

    monkeypatch.setattr(artifact_index, "shared_artifact_index", index_of)
    monkeypatch.setattr(stated_aliases, "_served_enterprise_root", lambda: enterprise)
    with drawn_from(stage, stage, records=lambda: staged):
        stated = aliases_stated_for(diagram)
        assert (stated("ACT@1.staged.here"), stated("ACT@3.from.enterprise")) == ("ACT_here", "ACT_ent")
    assert asked == [[enterprise]], "the enterprise repository is indexed, the stage is not"


@pytest.mark.skipif(not plantuml_available(), reason="plantuml.jar not found")
def test_a_save_that_creates_an_element_draws_with_the_options_the_diagram_states(
    model: RenderedModel, client: TestClient,
) -> None:
    """Regression: a save carrying a model command reads the stored diagram through its stage, whose record
    names where the file stands there without bringing it in. The save took the absent file for no stored
    diagram and drew its picture with the defaults, so a diagram stating its type boxes lost them, and a
    later save of it was refused as drawn by hand."""
    path = Path(model.scenes["top-to-bottom"].path)
    detail = client.get(f"/api/diagrams/{path.stem}").json()
    members = {"diagram_type": detail["diagram_type"], "name": detail["name"],
               "entity_ids": detail["entity_ids_used"], "connection_ids": detail["connection_ids_used"]}
    turned = client.put(f"/api/diagrams/{path.stem}", json={
        **members, "rendering_options": {"direction": "left_to_right"}, "dry_run": False})
    assert turned.status_code == 200, turned.text
    assert "left to right direction" in path.read_text(encoding="utf-8")
    proposed = "ROL@1790000000.OpTiOn.dispatcher"

    answer = client.put(f"/api/diagrams/{path.stem}", json={
        **members, "entity_ids": [*members["entity_ids"], proposed],
        "commands": [{"op": "model.element.create", "artifact_id": proposed, "name": "Dispatcher",
                      "group": "uncategorized", "summary": "Coordinates dispatch."}],
        "dry_run": False,
    })

    assert answer.status_code == 200, answer.text
    stored = path.read_text(encoding="utf-8")
    assert parse_frontmatter(stored).get("rendering-options", {}).get("direction") == "left_to_right"
    assert "left to right direction" in stored, "the save drew the diagram with the default options"


def test_the_stored_diagram_is_opened_where_the_store_locates_it(tmp_path: Path) -> None:
    """The delegation: a replacement opens the stored diagram where `find_file_by_id` puts it, not at the
    path its record names, which in a stage is where the file would stand and need not be there yet."""
    from src.infrastructure.diagram_replacement import _stored  # noqa: PLC0415

    located = tmp_path / "D.puml"
    located.write_text("---\nartifact-id: ARC@1.only.here\nname: Here\n---\n@startuml\n@enduml\n", encoding="utf-8")

    class _Stage:
        def get_diagram(self, artifact_id: str) -> object:
            return type("Record", (), {"path": tmp_path / "absent" / "D.puml"})()

        def find_file_by_id(self, artifact_id: str) -> Path:
            return located

    parsed = _stored("ARC@1.only.here", _Stage())
    assert parsed is not None and parsed.frontmatter["name"] == "Here"
