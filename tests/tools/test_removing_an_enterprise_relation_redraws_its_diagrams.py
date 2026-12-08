"""Removing an enterprise relation takes it out of the enterprise diagrams that draw it, in the same write; and
is refused, naming them, while an engagement diagram draws it. [B201, owner option (a), 2026-12-09]

The engagement's relation deletion already reconciles every diagram that draws it
(`delete_connection_from_the_model`). The admin path removed the enterprise relation in place and redrew
nothing, so every enterprise diagram drawing it recorded a relation the model no longer held (E302/E317), and
the GUI could only warn that those references "will become dangling". It now takes the same path: the
enterprise diagrams are reconciled and answered (a dry run names them), and an engagement diagram drawing the
relation — which a write to the enterprise repository cannot redraw — refuses the removal by name, as deleting
an entity refuses while any diagram draws it. Old behaviour: 204 with nothing redrawn, the enterprise diagram
still recording the relation, and the engagement diagram left dangling.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from starlette.testclient import TestClient

from src.application.artifacts.query import ArtifactRepository
from src.application.artifacts.visibility import UNRESTRICTED
from src.domain.repository.frontmatter import parse_frontmatter
from src.infrastructure.artifact_index import shared_artifact_index
from src.infrastructure.rendering.generate_static_includes import generate_static_includes
from src.infrastructure.rest.routers import admin as admin_router
from src.infrastructure.rest.routers import state as gui_state
from src.infrastructure.rest.routers.diagrams.router import router as diagrams_router
from src.infrastructure.workspace.engagement_repo_template import ensure_arch_repo_defaults
from tests.support.api_app import build_api_app


class _Deployment:
    def __init__(self, api: TestClient, engagement: Path, enterprise: Path) -> None:
        self.api, self.engagement, self.enterprise = api, engagement, enterprise

    def wrote(self, response: Any) -> str:
        assert response.status_code in (200, 201), response.text
        payload = response.json()
        assert payload.get("wrote") is True, payload
        return str(payload["artifact_id"])

    def relation_drawn_by_an_enterprise_diagram(self) -> tuple[str, str]:
        first, second = (
            self.wrote(self.api.post("/admin/api/entities", json={
                "artifact_type": "application-component", "name": name, "dry_run": False,
            }))
            for name in ("Ledger", "Portal")
        )
        relation = self.wrote(self.api.post("/admin/api/connections", json={
            "source_entity": first, "connection_type": "archimate-serving", "target_entity": second,
            "dry_run": False,
        }))
        diagram = self.wrote(self.api.post("/admin/api/diagrams", json={
            "diagram_type": "archimate-application", "name": "Enterprise View", "entity_ids": [first, second],
            "connection_ids": [relation], "dry_run": False,
        }))
        return relation, diagram

    def recorded(self, diagram: str, root: Path) -> list[str]:
        [path] = list((root / "diagram-catalog" / "diagrams").rglob(f"{diagram}*.puml"))
        frontmatter = parse_frontmatter(path.read_text(encoding="utf-8"))
        return [str(one) for one in frontmatter.get("connection-ids-used") or []]

    def removal(self, relation: str, *, dry_run: bool) -> Any:
        return self.api.delete(f"/admin/api/connections/{relation}?dry_run={str(dry_run).lower()}")


@pytest.fixture
def deployment(tmp_path: Path) -> Iterator[_Deployment]:
    engagement = tmp_path / "engagements" / "ENG-ADMIN" / "architecture-repository"
    enterprise = tmp_path / "enterprise-repository"
    for path in (engagement, enterprise):
        (path / "model").mkdir(parents=True)
        ensure_arch_repo_defaults(path)
    generate_static_includes(engagement)
    with shared_artifact_index([engagement, enterprise]) as index:
        gui_state.init_state(ArtifactRepository(index, scope=UNRESTRICTED), engagement, enterprise, admin_mode=True)
        api = TestClient(build_api_app(admin_router.router, diagrams_router))
        yield _Deployment(api, engagement, enterprise)


def test_a_dry_run_names_the_enterprise_diagrams_it_would_redraw(deployment: _Deployment) -> None:
    relation, diagram = deployment.relation_drawn_by_an_enterprise_diagram()

    answered = deployment.removal(relation, dry_run=True)

    assert answered.status_code == 200, answered.text
    assert [one["artifact_id"] for one in answered.json()["redrawn_diagrams"]] == [diagram]
    assert deployment.recorded(diagram, deployment.enterprise) == [relation]


def test_the_removal_takes_the_relation_out_of_the_enterprise_diagram(deployment: _Deployment) -> None:
    relation, diagram = deployment.relation_drawn_by_an_enterprise_diagram()

    answered = deployment.removal(relation, dry_run=False)

    assert answered.status_code == 200, answered.text
    assert [one["artifact_id"] for one in answered.json()["redrawn_diagrams"]] == [diagram]
    assert deployment.recorded(diagram, deployment.enterprise) == []


def test_an_engagement_diagram_drawing_it_refuses_the_removal_by_name(deployment: _Deployment) -> None:
    relation, diagram = deployment.relation_drawn_by_an_enterprise_diagram()
    source, target = relation.split("@@")[0].split("---")
    engagement_diagram = deployment.wrote(deployment.api.post("/api/diagrams", json={
        "diagram_type": "archimate-application", "name": "Engagement View", "entity_ids": [source, target],
        "connection_ids": [relation], "dry_run": False,
    }))
    assert deployment.recorded(engagement_diagram, deployment.engagement) == [relation]

    for dry_run in (True, False):
        answered = deployment.removal(relation, dry_run=dry_run)

        assert answered.status_code == 400, answered.text
        assert engagement_diagram in answered.text and "Engagement View" in answered.text
    assert deployment.recorded(diagram, deployment.enterprise) == [relation]
    assert deployment.recorded(engagement_diagram, deployment.engagement) == [relation]
