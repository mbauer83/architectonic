"""An engagement whose entity owns relations to entities that are not promoted with it.

Real git repositories from `git_workflow_fixtures`. `PROMOTED` owns one relation of each kind a promotion has
to decide — one that says the same of both ends, two directed ones — and one to an enterprise artifact, which
goes along; another engagement entity points at it. Shared by the tests of planning and carrying out a
promotion and of taking one back, which read the same relations before and after.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from starlette.testclient import TestClient

from src.application.artifacts.query import ArtifactRepository
from src.application.artifacts.visibility import UNRESTRICTED
from src.application.modeling.artifact_write_formatting import format_outgoing_markdown
from src.application.modeling.enterprise_reference import GLOBAL_ARTIFACT_REFERENCE_TYPE
from src.infrastructure.artifact_index import combined_artifact_index, shared_artifact_index
from src.infrastructure.write.artifact_write.global_artifact_reference import ensure_global_artifact_reference
from src.infrastructure.write.artifact_write.parse_existing import parse_outgoing_file
from tests.support.git_workflow_fixtures import ENT_ENTITY_ID, build_workflow_pair, git, write_entity

PROMOTED = "REQ@1000000801.PrmA.promoted-requirement"
SYMMETRIC_END = "REQ@1000000802.PrmX.associated-requirement"
DOWNGRADED_END = "REQ@1000000803.PrmY.influenced-requirement"
LEFT_BEHIND_END = "REQ@1000000804.PrmZ.aggregated-requirement"
POINTS_AT_PROMOTED = "REQ@1000000805.PrmW.requirement-pointing-at-the-promoted"

ASSOCIATION = "archimate-association"
INFLUENCE = "archimate-influence"
AGGREGATION = "archimate-aggregation"
REALIZATION = "archimate-realization"

SYMMETRIC = f"{PROMOTED}---{SYMMETRIC_END}@@{ASSOCIATION}"
DIRECTED = f"{PROMOTED}---{DOWNGRADED_END}@@{INFLUENCE}"
OTHER_DIRECTED = f"{PROMOTED}---{LEFT_BEHIND_END}@@{AGGREGATION}"

#: The outcomes a test states for the two directed relations: one of each.
STATED = {DIRECTED: "downgrade", OTHER_DIRECTED: "leave_behind"}


def write_relations(root: Path, source: str, sections: list[dict[str, object]]) -> Path:
    path = root / "model" / "motivation" / "requirement" / f"{source}.outgoing.md"
    path.write_text(
        format_outgoing_markdown(
            source_entity=source, version="0.1.0", status="draft", last_updated="2026-01-01", connections=sections,
        ),
        encoding="utf-8",
    )
    return path


def owned_relations(root: Path) -> dict[str, list[dict[str, object]]]:
    """Every relation the repository at `root` states, by the entity that owns it, each as its file reads."""
    return {
        str(parsed.frontmatter["source-entity"]): sorted(
            parsed.connections, key=lambda one: (str(one["connection_type"]), str(one["target_entity"]))
        )
        for path in sorted(root.rglob("*.outgoing.md"))
        if (parsed := parse_outgoing_file(path)).connections
    }


def unrestricted(root: Path) -> ArtifactRepository:
    index = shared_artifact_index(root)
    index.refresh()
    return ArtifactRepository(index, scope=UNRESTRICTED)


def reference_to(engagement: Path, artifact_id: str):  # noqa: ANN201
    """The reference the engagement holds for `artifact_id`, or None."""
    held = unrestricted(engagement).list_entities(artifact_type=GLOBAL_ARTIFACT_REFERENCE_TYPE)
    return next((one for one in held if one.extra.get("global-artifact-id") == artifact_id), None)


@pytest.fixture()
def relations_workspace(tmp_path: Path):  # noqa: ANN201
    """An engagement and an enterprise checkout, served over REST, with `PROMOTED` and its relations saved."""
    from src.infrastructure.app_bootstrap import install_module_registry, process_runtime_catalogs
    from src.infrastructure.backend import sync_status_cache
    from src.infrastructure.rest.routers import state as gui_state
    from src.infrastructure.rest.routers.change_notices import router as notices_router
    from src.infrastructure.rest.routers.promote import router as promote_router
    from src.infrastructure.rest.routers.sync.router import router as sync_router
    from src.infrastructure.verification.verifier_factory import build_artifact_verifier
    from src.infrastructure.workspace.mutation_gate import get_workspace_gate
    from src.infrastructure.write.authorized_mutation_executor import build_workspace_mutation_executor
    from src.infrastructure.write.mutation_executor_registry import install_mutation_executor
    from src.infrastructure.write.workspace_authorization import (
        WorkspaceAuthorizationSnapshots,
        persisted_sync_health,
    )
    from tests.support.api_app import build_api_app

    sync_status_cache.reset_sync_status_cache()
    engagement, enterprise = build_workflow_pair(tmp_path)
    for artifact_id, name in (
        (PROMOTED, "Promoted Requirement"), (SYMMETRIC_END, "Associated Requirement"),
        (DOWNGRADED_END, "Influenced Requirement"), (LEFT_BEHIND_END, "Aggregated Requirement"),
        (POINTS_AT_PROMOTED, "Requirement Pointing At The Promoted"),
    ):
        write_entity(engagement, artifact_id, name)
    enterprise_reference = ensure_global_artifact_reference(
        engagement_repo=unrestricted(engagement), engagement_root=engagement,
        verifier=build_artifact_verifier(None, catalogs=process_runtime_catalogs()),
        clear_repo_caches=lambda _path: None, global_artifact_id=ENT_ENTITY_ID,
        global_artifact_name="Workflow Enterprise Requirement", global_artifact_type="entity",
        global_artifact_entity_type="requirement",
    ).artifact_id
    write_relations(engagement, PROMOTED, [
        {"connection_type": ASSOCIATION, "target_entity": SYMMETRIC_END, "description": "Considered together.",
         "src_multiplicity": "1", "tgt_multiplicity": "0..*"},
        {"connection_type": INFLUENCE, "target_entity": DOWNGRADED_END, "description": "Shapes it.",
         "metadata": {"strength": "+"}},
        {"connection_type": AGGREGATION, "target_entity": LEFT_BEHIND_END, "description": "Has it as a part."},
        {"connection_type": ASSOCIATION, "target_entity": enterprise_reference, "description": "Goes along."},
    ])
    write_relations(engagement, POINTS_AT_PROMOTED, [
        {"connection_type": INFLUENCE, "target_entity": PROMOTED, "description": "Points at it."},
    ])
    git(engagement, "add", "-A")
    git(engagement, "commit", "-q", "-m", "an entity with relations to its neighbours")

    index = combined_artifact_index(engagement, enterprise)
    index.refresh()
    repo = ArtifactRepository(index, excluded_entity_types=frozenset({GLOBAL_ARTIFACT_REFERENCE_TYPE}),
                              scope=UNRESTRICTED)
    gui_state.init_state(repo, engagement, enterprise)
    install_mutation_executor(build_workspace_mutation_executor(WorkspaceAuthorizationSnapshots(
        engagement_root=engagement, enterprise_root=enterprise, admin_mode=False, read_only=False,
        gate=get_workspace_gate(), sync_health=persisted_sync_health(enterprise),
    )))
    app = build_api_app(promote_router, sync_router, notices_router)
    install_module_registry(app)
    try:
        yield TestClient(app), engagement, enterprise, repo
    finally:
        sync_status_cache.reset_sync_status_cache()
        index.close()
