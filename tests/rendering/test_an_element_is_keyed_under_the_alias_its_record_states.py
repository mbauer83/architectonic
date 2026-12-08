"""An element is drawn and keyed under one alias: the one its own record states.

The renderer declares an element under the alias stated in its entity file's display block (the record's
`display_alias`). The identity table every picture join reads (`alias_by_instance`) derived one from the id
instead, so where the two differ — `AIF@1712870400.KxvY-B.cli-interface` states `AIF_KxvYB` while its id
derives `AIF_KxvY_B` — the canvas found no geometry key for the element: it was drawn and could not be
placed. Old behaviour: the element's row carried no key. Now the table reads the record's stated alias,
and an element the records do not know is not on the table at all.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from src.application.artifacts.repository import ArtifactRepository
from src.application.artifacts.visibility import UNRESTRICTED
from src.application.modeling.diagram_identities import alias_by_instance, entity_by_alias
from src.domain.artifact_id import stable_id
from src.infrastructure.artifact_index import shared_artifact_index
from src.infrastructure.mcp import mcp_artifact_server as mcp
from src.infrastructure.rest.routers import state as s
from src.infrastructure.rest.routers.diagrams.router import router as diagrams_router
from tests.support.api_app import build_api_app
from tests.support.rendered_pictures import RenderedModel, plantuml_available
from tests.support.rest_state import reset_state_for_test

_CLI = "AIF@1712870400.KxvY-B.cli-interface"
_STATED = "AIF_KxvYB"
_STATED_ON_DISK = "Front_Desk_Clerk"


def test_the_table_keys_an_element_under_the_alias_its_record_states() -> None:
    frontmatter = {"entity-ids-used": [_CLI]}

    aliases = alias_by_instance(frontmatter, {stable_id(_CLI): _STATED}.get)

    assert aliases == {stable_id(_CLI): _STATED}
    assert entity_by_alias(frontmatter, {stable_id(_CLI): _STATED}.get) == {_STATED: stable_id(_CLI)}


def test_a_further_drawing_is_numbered_from_the_stated_alias() -> None:
    frontmatter = {
        "entity-ids-used": [_CLI],
        "diagram-entities": {"occurrence": [{"id": "occ-cli-again", "backing_entity_id": _CLI}]},
    }

    aliases = alias_by_instance(frontmatter, {stable_id(_CLI): _STATED}.get)

    assert aliases["occ-cli-again"] == f"{_STATED}__2"


def test_an_element_no_record_states_an_alias_for_is_not_on_the_table() -> None:
    assert alias_by_instance({"entity-ids-used": [_CLI]}, lambda _element: "") == {}


@pytest.fixture
def stated_elsewhere(rendered_model: RenderedModel) -> Iterator[tuple[TestClient, str, str]]:
    """The model with the clerk's display block stating an alias its id does not derive, which the syntax
    permits, and a diagram drawing the clerk created after."""
    clerk = rendered_model.ids["clerk"]
    [entity_file] = [
        path for path in (rendered_model.repo / "model").rglob(f"{stable_id(clerk)}*.md")
        if not path.name.endswith(".outgoing.md")
    ]
    text = entity_file.read_text(encoding="utf-8")
    entity_file.write_text(re.sub(r"(?m)^alias: .*$", f"alias: {_STATED_ON_DISK}", text), encoding="utf-8")
    s.clear_caches(rendered_model.repo)
    created = mcp.artifact_create_diagram(
        diagram_type="archimate-layered", name="Clerk alone", entity_ids=[clerk, rendered_model.ids["process"]],
        dry_run=False, repo_root=str(rendered_model.repo),
    )
    assert created["wrote"], created
    assert f" as {_STATED_ON_DISK}" in (rendered_model.repo / str(created["path"])).read_text(encoding="utf-8")
    s.init_state(
        ArtifactRepository(shared_artifact_index([rendered_model.repo]), scope=UNRESTRICTED), rendered_model.repo,
        None,
    )
    try:
        with TestClient(build_api_app(diagrams_router)) as client:
            yield client, Path(str(created["path"])).stem, clerk
    finally:
        reset_state_for_test()


@pytest.mark.skipif(not plantuml_available(), reason="plantuml.jar not found")
def test_the_canvas_finds_the_key_of_an_element_drawn_under_its_stated_alias(
    stated_elsewhere: tuple[TestClient, str, str],
) -> None:
    client, diagram_id, clerk = stated_elsewhere

    answer = client.get(f"/api/diagrams/{diagram_id}/layout/geometry")

    assert answer.status_code == 200, answer.text
    keys = {row["alias"]: row.get("key") for row in answer.json()["elements"]}
    assert keys.get(_STATED_ON_DISK) == stable_id(clerk), keys
