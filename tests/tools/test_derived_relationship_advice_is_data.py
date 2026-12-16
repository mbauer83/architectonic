"""A derived relationship's advice carries the relationship as data, and the entity read serves it typed.

The prose message of A127 once named the routes in raw type ids, and the entity page listed it verbatim — a
paragraph per relationship. A surface that wants to say it in its own words needs the relationship
itself: its type, its other end, and each route as steps from the element. So the rule emits that, and
the entity read serves it under a declared contract, with one summary line per kind of advice. Every
repository here is one the test writes.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import pytest

from src.application.artifacts.query import ArtifactRepository
from src.application.artifacts.visibility import UNRESTRICTED
from src.application.verification.advice_report import element_advice
from src.domain.modules.module_types import ConnectionTypeName, EntityTypeName
from src.domain.relationships.permitted_relationships import PermittedRelationship
from src.domain.relationships.relationship_standing import DirectRoute, RouteStep
from src.domain.verification_advice import ADVICE_CODES
from src.infrastructure.artifact_index import shared_artifact_index
from src.infrastructure.mcp import mcp_artifact_server as mcp
from src.infrastructure.rest.contracts.entity_advice import EntityAdvice
from src.infrastructure.rest.routers import state as gui_state
from src.infrastructure.rest.routers.entities.router import router as entities_router
from tests.support.api_app import build_api_app

httpx = pytest.importorskip("httpx")

_SERVING, _ASSIGNMENT = "archimate-serving", "archimate-assignment"


@lru_cache(maxsize=1)
def _catalogs():
    from src.infrastructure.app_bootstrap import build_runtime_catalogs, get_module_registry  # noqa: PLC0415

    return build_runtime_catalogs(get_module_registry())


@pytest.fixture()
def repo(tmp_path: Path) -> Path:
    root = tmp_path / "engagements" / "ENG-DERIVED-DATA" / "architecture-repository"
    (root / "model").mkdir(parents=True)
    (root / "diagram-catalog" / "diagrams").mkdir(parents=True)
    return root


def _entity(repo: Path, artifact_type: str, name: str) -> str:
    result = mcp.artifact_create_entity(
        artifact_type=artifact_type, name=name, summary=f"Summary for {name}", status="active",
        dry_run=False, repo_root=str(repo),
    )
    assert result["wrote"], result
    return str(result["artifact_id"])


def _relate(repo: Path, source: str, connection_type: str, target: str) -> None:
    result = mcp.artifact_add_connection(
        source_entity=source, target_entity=target, connection_type=connection_type,
        description="Stated by the test.", dry_run=False, repo_root=str(repo),
    )
    assert result["wrote"], result


def _relationship(repo: Path, element: str) -> dict:
    index = shared_artifact_index(repo)
    (advice,) = element_advice(index.get_entity(element), index, _catalogs()).open
    assert advice.code == "A127" and advice.details is not None
    return dict(advice.details["relationship"])


# ── the rule ─────────────────────────────────────────────────────────────────


def test_the_advice_carries_the_relationship_its_other_end_and_its_routes(repo: Path) -> None:
    one = _entity(repo, "application-component", "Billing Engine")
    other = _entity(repo, "application-component", "Ledger")
    _relate(repo, one, _SERVING, other)

    relationship = _relationship(repo, one)

    assert relationship["connection_type"] == _SERVING
    assert relationship["other_end"] == {"artifact_id": other, "name": "Ledger"}
    assert relationship["held"] is False
    assert relationship["routes"], "a derived relationship the ontology names routes for"
    for route in relationship["routes"]:
        assert route[-1]["reaches"] == "application-component", "every route ends at the other end's type"
        assert route[-1]["connection_type"] == _SERVING or any(s["connection_type"] == _SERVING for s in route)


def test_where_the_model_holds_a_route_that_route_alone_is_given(repo: Path) -> None:
    component = _entity(repo, "application-component", "Billing Engine")
    role = _entity(repo, "role", "Biller")
    function = _entity(repo, "function", "Raise Invoice")
    for source, target in ((component, role), (role, function), (component, function)):
        _relate(repo, source, _ASSIGNMENT, target)

    relationship = _relationship(repo, component)

    assert relationship["held"] is True
    assert relationship["routes"] == [[
        {"connection_type": _ASSIGNMENT, "reaches": "role", "forward": True},
        {"connection_type": _ASSIGNMENT, "reaches": "function", "forward": True},
    ]]


def test_a_route_walked_against_a_relationship_says_so() -> None:
    def leg(source: str, connection: str, target: str) -> PermittedRelationship:
        return PermittedRelationship(EntityTypeName(source), EntityTypeName(target), ConnectionTypeName(connection))

    route = DirectRoute((leg("node", "archimate-assignment", "system-software"),
                         leg("artifact", "archimate-realization", "system-software")), "certain")

    assert route.walked_from("node") == (
        RouteStep(ConnectionTypeName("archimate-assignment"), EntityTypeName("system-software"), True),
        RouteStep(ConnectionTypeName("archimate-realization"), EntityTypeName("artifact"), False),
    )


def test_each_advice_kind_counts_in_a_sentence() -> None:
    kind = ADVICE_CODES["A127"]

    assert kind.summary(1) == "1 relationship stands for a chain of direct ones"
    assert kind.summary(5) == "5 relationships stand for chains of direct ones"
    assert all("{count}" in each.many and "{count}" not in each.one for each in ADVICE_CODES.values())


# ── the entity read ──────────────────────────────────────────────────────────


@pytest.fixture()
def client(repo: Path):
    from starlette.testclient import TestClient

    gui_state.init_state(ArtifactRepository(shared_artifact_index([repo]), scope=UNRESTRICTED), repo, None)
    return TestClient(build_api_app(entities_router))


def test_the_entity_read_serves_one_line_per_kind_and_the_relationship_typed(client, repo: Path) -> None:
    one = _entity(repo, "application-component", "Billing Engine")
    for name in ("Ledger", "Archive", "Mailer"):
        _relate(repo, one, _SERVING, _entity(repo, "application-component", name))

    response = client.get(f"/api/entities/{one}")

    assert response.status_code == 200, response.text
    advice = EntityAdvice.model_validate(response.json()["advice"])
    (kind,) = advice.kinds
    assert (kind.code, kind.count) == ("A127", 3)
    assert kind.summary == "3 relationships stand for chains of direct ones"
    names = {finding.details.relationship.other_end.name for finding in advice.open if finding.details.relationship}
    assert names == {"Ledger", "Archive", "Mailer"}
