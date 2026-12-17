"""A viewpoint execution derives its relationships once, and answers what deriving per term answered.

Each term that derives relationships — a derived inclusion, a derived connection selection, a derived
incident condition in a criterion or a styling rule, a relationship-derived attribute — used to run its own
derivation. An execution now holds one enumeration per bounds and every term reads it
(`RegistrySnapshot.derivations`). The oracle is the old behaviour, run in the same test: the same execution
with no shared enumeration, where each term derives afresh.

Where a derivation stops at its time budget the two can differ (each search is cut off at a different
point), so the comparison is exact only for complete searches. At the configured budget the derived
viewpoints stop early on the self-model, so the second test lifts the budget for two viewpoints whose terms
share an enumeration: one through a derived inclusion and its styling, one through a derived inclusion, a
derived connection selection and a derived attribute.
"""

from __future__ import annotations

import shutil
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import src.application.viewpoints.evaluate_viewpoint as evaluation
from src.application.artifacts.repository import ArtifactRepository
from src.application.artifacts.visibility import UNRESTRICTED
from src.infrastructure.artifact_index import shared_artifact_index
from src.infrastructure.mcp import mcp_artifact_server as mcp
from src.infrastructure.rest.routers import state as s
from src.infrastructure.rest.routers.viewpoints.authoring import router as authoring_router
from src.infrastructure.rest.routers.viewpoints.router import router as viewpoints_router
from tests.support.api_app import build_api_app
from tests.support.rest_state import reset_state_for_test

SELF_MODEL = Path(__file__).resolve().parents[2] / "engagements" / "ENG-ARCH-REPO" / "architecture-repository"
STOPPED_EARLY = "derived-relationship search stopped early after its time budget; results may be incomplete"
_ANSWER_TIME = {"duration_ms", "executed_at", "generated_at"}


@pytest.fixture(scope="module")
def repo(tmp_path_factory: pytest.TempPathFactory) -> Path:
    repo = tmp_path_factory.mktemp("self-model") / "engagements" / "ENG-P" / "architecture-repository"
    shutil.copytree(SELF_MODEL, repo, ignore=shutil.ignore_patterns(".git", "transactions"))
    warmed = mcp.artifact_create_entity(artifact_type="value", name="warm up", dry_run=False, repo_root=str(repo))
    assert warmed["wrote"]
    return repo


@pytest.fixture
def client(repo: Path) -> Iterator[TestClient]:
    s.init_state(ArtifactRepository(shared_artifact_index([repo]), scope=UNRESTRICTED), repo, None)
    try:
        with TestClient(build_api_app(authoring_router, viewpoints_router)) as client:
            yield client
    finally:
        reset_state_for_test()


def _parameters(repo: Path) -> dict[str, dict[str, object]]:
    """An argument for each required parameter of a shipped viewpoint, chosen from what the model holds."""
    entities = sorted(shared_artifact_index([repo]).list_entities(), key=lambda entity: entity.artifact_id)
    component = next(entity for entity in entities if entity.artifact_type == "application-component")
    process = next(entity for entity in entities if entity.artifact_type == "process")
    anchored = {"anchor": component.artifact_id}
    return {
        "element-dependents": anchored, "element-dependencies": anchored, "data-access": anchored,
        "intent-to-implementation": anchored, "process-technology-support": {"anchor": process.artifact_id},
        "group-overview": {"group": [component.group]},
    }


def _without_time(body: object) -> object:
    if isinstance(body, dict):
        return {key: _without_time(value) for key, value in body.items() if key not in _ANSWER_TIME}
    if isinstance(body, list):
        return [_without_time(value) for value in body]
    return body


def _executed(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, slug: str, parameters: dict[str, object], *, shared: bool,
) -> tuple[int, object]:
    with monkeypatch.context() as patched:
        if not shared:
            patched.setattr(evaluation, "RelationshipEnumerations", lambda: None)
        answer = client.post("/api/viewpoints/execute", json={"slug": slug, "parameters": parameters})
    return answer.status_code, _without_time(answer.json())


def _complete(status: int, body: object) -> bool:
    """Whether no search of the execution stopped at its budget: neither a term's (a warning) nor the trace
    table's own derived-realization pass, which it reports apart (`derived_truncated`)."""
    if status != 200 or not isinstance(body, dict) or STOPPED_EARLY in (body.get("warnings") or []):
        return False
    trace = body.get("trace_table")
    return not (isinstance(trace, dict) and trace.get("derived_truncated"))


def test_every_shipped_viewpoint_answers_what_deriving_per_term_answered(
    client: TestClient, repo: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    slugs = sorted(definition["slug"] for definition in client.get("/api/viewpoints").json()["viewpoints"])
    parameters = _parameters(repo)
    compared: list[str] = []
    for slug in slugs:
        shared = _executed(client, monkeypatch, slug, parameters.get(slug, {}), shared=True)
        assert shared[0] == 200, (slug, shared)
        if not _complete(*shared):
            continue  # stopped at its budget: a search cut off elsewhere is no oracle
        fresh = _executed(client, monkeypatch, slug, parameters.get(slug, {}), shared=False)
        if _complete(*fresh):
            assert shared == fresh, slug
            compared.append(slug)
    assert len(compared) > len(slugs) // 2, f"most searches complete, or this compares little: {compared}"


@pytest.mark.parametrize("slug", ["requirements-realization", "element-dependents"])
def test_terms_sharing_an_enumeration_answer_what_each_deriving_afresh_answered(
    client: TestClient, repo: Path, monkeypatch: pytest.MonkeyPatch, slug: str,
) -> None:
    unbounded = 600.0
    for name in ("viewpoints_execution_timeout_seconds", "viewpoints_derivation_time_budget_seconds"):
        for module in [module for module in sys.modules.values() if module is not None]:
            if module.__name__.startswith("src.") and callable(getattr(module, name, None)):
                monkeypatch.setattr(module, name, lambda: unbounded)
    parameters = _parameters(repo).get(slug, {})

    fresh = _executed(client, monkeypatch, slug, parameters, shared=False)
    shared = _executed(client, monkeypatch, slug, parameters, shared=True)

    assert _complete(*fresh), fresh[0]
    assert isinstance(fresh[1], dict) and fresh[1]["connections"], "it draws relations, or this compares little"
    assert shared == fresh
