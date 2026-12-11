"""A candidate in the model as a target state is not reported as conflicting with what it wrote there.

Applied as a target state, a candidate keeps its operations and the model holds each element it adds as a
draft. Read against the model again, the create then met its own element — "already exists and says
something else" — and the verifier warned (W421) about a candidate nobody had touched.
"""

from collections.abc import Iterator
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from src.application.artifacts.repository import ArtifactRepository
from src.application.artifacts.visibility import UNRESTRICTED
from src.application.modeling.artifact_write import generate_entity_id
from src.domain.repository.shipped_defaults import shipped_schemata
from src.infrastructure.artifact_index import shared_artifact_index
from src.infrastructure.candidates.repository import CandidateArchitectureStore
from src.infrastructure.candidates.service import CandidateService
from src.infrastructure.candidates.verification import verify_candidate
from src.infrastructure.mcp import mcp_artifact_server as model
from src.infrastructure.rest.routers import candidate_target_state, candidates, state
from tests.support.api_app import build_api_app
from tests.support.rest_state import reset_state_for_test


@pytest.fixture
def root(tmp_path: Path) -> Path:
    repo = tmp_path / "engagements" / "ENG-T" / "architecture-repository"
    (repo / "model").mkdir(parents=True)
    (repo / "diagram-catalog" / "diagrams").mkdir(parents=True)
    for shipped in shipped_schemata():
        (repo / shipped.location).parent.mkdir(parents=True, exist_ok=True)
        (repo / shipped.location).write_text(shipped.text, encoding="utf-8")
    return repo


@pytest.fixture
def client(root: Path) -> Iterator[TestClient]:
    state.init_state(ArtifactRepository(shared_artifact_index([root]), scope=UNRESTRICTED), root, None)
    try:
        with TestClient(build_api_app(candidates.router, candidate_target_state.router)) as served:
            yield served
    finally:
        reset_state_for_test()


def test_the_candidate_verifies_clean_and_stands_while_its_target_state_does(root: Path, client: TestClient) -> None:
    made = model.artifact_create_entity(
        artifact_type="application-component", name="Ledger", dry_run=False, repo_root=str(root),
    )
    journal = generate_entity_id("APP", "Journal")
    created = client.post("/api/candidates", json={"record": {"name": "A journal"}, "operations": [
        {"op": "create_entity", "artifact_id": journal,
         "fields": {"artifact_type": "application-component", "name": "Journal", "group": "uncategorized",
                    "properties": {"Source Repository": "https://example.org/ledger.git",
                                   "Source Paths": ["src/journal"]}}},
        {"op": "add_connection", "source_entity": journal, "connection_type": "archimate-serving",
         "target_entity": made["artifact_id"]},
    ]})
    assert created.status_code == 200, created.text
    ref = created.json()["record"]["id"]
    applied = client.post(f"/api/candidates/{ref}/apply-as-target-state", json={"dry_run": False})
    assert applied.status_code == 200 and applied.json()["applied"] is True, applied.text

    standing = client.get(f"/api/candidates/{ref}/standing").json()
    host = SimpleNamespace(registry=CandidateService(root).registry)
    verified = verify_candidate(host, CandidateArchitectureStore(root).path(ref), None)  # type: ignore[arg-type]

    assert [(one["standing"], one.get("reason")) for one in standing["standing"]
            if one["standing"] in ("conflicting", "drifted")] == []
    assert [(issue.code, issue.message) for issue in verified.issues] == []
