"""A promotion reads the indexes as its writes keep them, and tells them each file it writes.

Every promotion plan, a dry run included, refreshed the engagement's shared index — a rescan of the whole
repository, about 0.7 s on the self-model — and an execution refreshed five times: twice for the same
lookup, once because it told the index of the engagement's root rather than of the files it changed, and
twice more after it, by hand. Writes keep the shared indexes current; what a promotion has to do is say
which files it wrote, and then each index reads as a fresh scan would.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest

from src.infrastructure.artifact_index import service, shared_artifact_index
from src.infrastructure.artifact_index.bootstrap import normalize_mounts
from src.infrastructure.mcp import mcp_artifact_server as mcp
from tests.support.promotion_relation_fixtures import PROMOTED, STATED, reference_to

_SELECTION = {"entity_ids": [PROMOTED], "relation_outcomes": STATED}


@pytest.fixture()
def refreshed(monkeypatch: pytest.MonkeyPatch) -> list[list[str]]:
    """The roots of every index refreshed from here on."""
    seen: list[list[str]] = []
    refresh = service.ArtifactIndex.refresh

    def recorded(self: service.ArtifactIndex) -> None:
        seen.append([str(mount.root) for mount in self.repo_mounts])
        refresh(self)

    monkeypatch.setattr(service.ArtifactIndex, "refresh", recorded)
    return seen


def _as_held(index: object) -> dict[str, set[object]]:
    return {
        "entities": {(e.artifact_id, e.name, e.path) for e in index.list_entities()},  # type: ignore[attr-defined]
        "connections": {(c.artifact_id, c.path) for c in index.list_connections()},  # type: ignore[attr-defined]
        "documents": {(d.artifact_id, d.path) for d in index.list_documents()},  # type: ignore[attr-defined]
        "diagrams": {(d.artifact_id, d.path) for d in index.list_diagrams()},  # type: ignore[attr-defined]
    }


@pytest.fixture()
def fresh_scan() -> Iterator[object]:
    opened: list[service.ArtifactIndex] = []

    def scan(root: Path) -> dict[str, set[object]]:
        index = service.ArtifactIndex(normalize_mounts(root))
        opened.append(index)
        return _as_held(index)

    yield scan
    for index in opened:
        index.close()


def test_a_plan_rescans_nothing_and_holds_a_write_made_just_before_it(relations_workspace, refreshed) -> None:
    client, engagement, _enterprise, _repo = relations_workspace
    made = mcp.artifact_create_entity(artifact_type="requirement", name="Made Just Before", dry_run=False,
                                      repo_root=str(engagement))
    assert made["wrote"], made
    refreshed.clear()

    planned = client.post("/api/promote/plan", json={"entity_ids": [PROMOTED, made["artifact_id"]],
                                                     "relation_outcomes": STATED})

    assert planned.status_code == 200, planned.text
    assert made["artifact_id"] in planned.json()["entities_to_add"]
    assert refreshed == [], f"the plan refreshed {refreshed}"


def test_an_execution_rescans_nothing_and_leaves_each_index_as_a_fresh_scan_reads_it(
    relations_workspace, refreshed, fresh_scan,
) -> None:
    client, engagement, enterprise, _repo = relations_workspace
    read = client.post("/api/promote/plan", json=_SELECTION).json()
    for root in (engagement, enterprise):
        shared_artifact_index(root).list_entities()  # each index is built before the execution, as it is served
    refreshed.clear()

    done = client.post("/api/promote/execute", json={**_SELECTION, "plan_digest": read["plan_digest"],
                                                      "dry_run": False}).json()

    during = list(refreshed)
    assert done["executed"], done
    assert during == [], f"the execution refreshed {during}"
    for root in (engagement, enterprise):
        assert _as_held(shared_artifact_index(root)) == fresh_scan(root), f"the index of {root} is not current"
    # Last: this helper refreshes the index it reads, which would hide what is asked above.
    assert reference_to(engagement, PROMOTED) is not None, "the original was replaced by a reference"
