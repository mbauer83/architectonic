"""A layout patch naming what the diagram no longer holds is refused as stale where the caller says what it read.

A session arranges a diagram it read; meanwhile an element is taken off it. The session's layout patch then
names a key the diagram does not hold, and was answered 400, "names what this diagram does not hold" — a
caller's mistake, where the cause is that the diagram changed. A layout patch may now state the `revision`
it read (`base_revision`), by the mechanism a replacement and a patch use: where it names what is not held
and the diagram is no longer at that revision, the refusal is the stale one (409 over REST, the same error
over MCP). Entries still carry their own `based_on`, so a patch that applies to the diagram as it is now is
written whatever changed elsewhere; and without `base_revision`, or at the revision stated, a key the diagram
does not hold stays the caller's mistake.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from src.application.artifacts.repository import ArtifactRepository
from src.application.artifacts.visibility import UNRESTRICTED
from src.infrastructure.artifact_index import shared_artifact_index
from src.infrastructure.diagram_layout_wire import LayoutPatch
from src.infrastructure.mcp import mcp_artifact_server as mcp
from src.infrastructure.mcp.artifact_mcp.layout_tools import artifact_arrange_diagram
from src.infrastructure.mcp.artifact_mcp.patch_tools import artifact_patch_diagram
from src.infrastructure.rest.routers import state as s
from src.infrastructure.rest.routers.diagrams.router import router as diagrams_router
from tests.support.api_app import build_api_app
from tests.support.patched_diagrams import entity, made, repository, stored_text
from tests.support.rendered_pictures import plantuml_available
from tests.support.rest_state import reset_state_for_test

pytestmark = pytest.mark.skipif(not plantuml_available(), reason="plantuml.jar not found")


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    return repository(tmp_path)


@pytest.fixture
def drawn(repo: Path) -> dict[str, str]:
    """Billing, Ledger and Archive on one ArchiMate diagram."""
    ids = {name: entity(repo, "application-component", name) for name in ("Billing", "Ledger", "Archive")}
    ids["diagram"] = made(mcp.artifact_create_diagram(
        diagram_type="archimate-application", name="Books",
        entity_ids=[ids["Billing"], ids["Ledger"], ids["Archive"]], dry_run=False, repo_root=str(repo),
    ))
    return ids


@pytest.fixture
def client(repo: Path, drawn: dict[str, str]) -> Iterator[TestClient]:
    s.init_state(ArtifactRepository(shared_artifact_index([repo]), scope=UNRESTRICTED), repo, None)
    try:
        with TestClient(build_api_app(diagrams_router)) as served:
            yield served
    finally:
        reset_state_for_test()


class _Session:
    """What an arranging session holds of the diagram it read: its revision, and its elements by layout key."""

    def __init__(self, client: TestClient, diagram: str) -> None:
        geometry = client.get(f"/api/diagrams/{diagram}/layout/geometry").json()
        self.revision: str = geometry["revision"]
        self._elements = {one["key"]: one for one in geometry["elements"]}

    def moving(self, entity_id: str) -> dict[str, Any]:
        """A patch moving the drawing of *entity_id*, whose layout key is the element's id in either spelling."""
        key = next(key for key in self._elements if entity_id.startswith(key))
        extent = self._elements[key]["extent"]
        return {"elements": {key: {
            "value": {"x": round(extent["left"]) + 40, "y": round(extent["top"]) + 40}, "based_on": None,
        }}}


def _taken_off(repo: Path, drawn: dict[str, str], name: str) -> None:
    removed = artifact_patch_diagram(
        artifact_id=drawn["diagram"], remove_entity_ids=[drawn[name]], dry_run=False, repo_root=str(repo))
    assert removed["wrote"] is True, removed


def test_a_patch_naming_an_element_removed_since_it_was_read_is_refused_as_stale(
    repo: Path, drawn: dict[str, str], client: TestClient,
) -> None:
    session = _Session(client, drawn["diagram"])
    _taken_off(repo, drawn, "Archive")
    before = stored_text(repo, drawn["diagram"])

    for dry_run in (True, False):
        refused = client.patch(f"/api/diagrams/{drawn['diagram']}/layout", json={
            "patch": session.moving(drawn["Archive"]), "base_revision": session.revision, "dry_run": dry_run,
        })

        assert refused.status_code == 409, refused.text
        message = refused.json()["detail"]["message"]
        assert "changed since it was read" in message
        assert "what it draws" in message
        assert "Read it again" in message
    assert stored_text(repo, drawn["diagram"]) == before


def test_a_patch_that_still_applies_is_written_whatever_changed_elsewhere(
    repo: Path, drawn: dict[str, str], client: TestClient,
) -> None:
    """Entries carry their own `based_on`: the revision explains a refusal, it does not make one."""
    session = _Session(client, drawn["diagram"])
    _taken_off(repo, drawn, "Archive")

    written = client.patch(f"/api/diagrams/{drawn['diagram']}/layout", json={
        "patch": session.moving(drawn["Ledger"]), "base_revision": session.revision, "dry_run": False,
    })

    assert written.status_code == 200, written.text
    assert written.json()["wrote"] is True


def test_a_key_the_diagram_never_held_stays_the_callers_mistake(drawn: dict[str, str], client: TestClient) -> None:
    session = _Session(client, drawn["diagram"])
    unknown = {"elements": {"APP@1700000001.aaaaaa": {"value": {"x": 10, "y": 10}, "based_on": None}}}

    at_the_revision = client.patch(f"/api/diagrams/{drawn['diagram']}/layout", json={
        "patch": unknown, "base_revision": session.revision, "dry_run": False,
    })
    stating_none = client.patch(f"/api/diagrams/{drawn['diagram']}/layout", json={"patch": unknown, "dry_run": False})

    for refused in (at_the_revision, stating_none):
        assert refused.status_code == 400, refused.text
        assert "does not hold" in refused.json()["detail"]["message"]


def test_a_stale_patch_stating_no_revision_is_answered_as_before(
    repo: Path, drawn: dict[str, str], client: TestClient,
) -> None:
    session = _Session(client, drawn["diagram"])
    _taken_off(repo, drawn, "Archive")

    refused = client.patch(
        f"/api/diagrams/{drawn['diagram']}/layout", json={"patch": session.moving(drawn["Archive"]), "dry_run": False})

    assert refused.status_code == 400, refused.text


def test_an_mcp_layout_patch_is_refused_as_stale_too(repo: Path, drawn: dict[str, str], client: TestClient) -> None:
    session = _Session(client, drawn["diagram"])
    _taken_off(repo, drawn, "Archive")

    with pytest.raises(ValueError, match="changed since it was read"):
        artifact_arrange_diagram(
            artifact_id=drawn["diagram"], patch=LayoutPatch.model_validate(session.moving(drawn["Archive"])),
            base_revision=session.revision, dry_run=False, repo_root=str(repo),
        )


def test_a_revision_is_stated_with_a_patch_not_with_intents(repo: Path, drawn: dict[str, str]) -> None:
    with pytest.raises(ValueError, match="base_revision"):
        artifact_arrange_diagram(
            artifact_id=drawn["diagram"], intents=[], base_revision="a-b-c", dry_run=True, repo_root=str(repo))
