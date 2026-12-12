"""A promotion whose engagement side stops part-way names each promoted artifact by what became of it, and
promoting the same selection again completes it. [B192]

The enterprise side is committed before the engagement originals are replaced with references, and stays
committed when that replacement fails: undoing it would remove the copies while the originals are already
going. The failure used to be one sentence naming nothing — or, where removing an original failed, nothing
at all — and a second promotion of the same selection found the artifacts held by the enterprise and did
nothing for the originals the engagement still held.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest

from src.infrastructure.write.artifact_write import promote_references
from src.infrastructure.write.artifact_write.verify import collect_verification_errors
from tests.support.git_workflow_fixtures import git
from tests.support.promotion_relation_fixtures import DIRECTED, LEFT_BEHIND_END, PROMOTED, reference_to

_SELECTION = {"entity_ids": [PROMOTED, LEFT_BEHIND_END], "relation_outcomes": {DIRECTED: "downgrade"}}
_REQUIREMENTS = Path("model/motivation/requirement")


def _failing_on(artifact_id: str, remove: Callable[..., None]) -> Callable[..., None]:
    """The file seam's removal, failing for the original of `artifact_id` (not its relations file)."""
    def remove_file(path: Path, *args: object, **kwargs: object) -> None:
        if path.name == f"{artifact_id}.md":
            raise OSError(f"Permission denied: '{path}'")
        remove(path, *args, **kwargs)
    return remove_file


def _promote(client, *, dry_run: bool = False) -> dict:
    answered = client.post("/api/promote/execute", json={**_SELECTION, "dry_run": dry_run})
    assert answered.status_code == 200, answered.text
    return answered.json()


def _outcomes(done: dict) -> dict[str, str]:
    return {row["artifact_id"]: row["outcome"] for row in done["replacements"]}


@pytest.fixture
def stopped_part_way(relations_workspace, monkeypatch: pytest.MonkeyPatch):  # noqa: ANN201
    client, engagement, enterprise, repo = relations_workspace
    with monkeypatch.context() as patched:
        patched.setattr(promote_references, "remove_file", _failing_on(LEFT_BEHIND_END, promote_references.remove_file))
        done = _promote(client)
    return done, relations_workspace


def test_the_answer_names_each_promoted_artifact_by_outcome(stopped_part_way) -> None:
    done, (_client, engagement, enterprise, _repo) = stopped_part_way

    assert done["executed"], "the enterprise side stays committed"
    assert _outcomes(done) == {PROMOTED: "replaced", LEFT_BEHIND_END: "still_original"}
    (left,) = [row for row in done["replacements"] if row["outcome"] == "still_original"]
    assert "Permission denied" in left["reason"]
    assert any(LEFT_BEHIND_END in warning for warning in done["warnings"]), done["warnings"]
    assert (enterprise / _REQUIREMENTS / f"{LEFT_BEHIND_END}.md").is_file()
    assert (engagement / _REQUIREMENTS / f"{LEFT_BEHIND_END}.md").is_file()


def test_promoting_the_same_selection_again_completes_it(stopped_part_way) -> None:
    _done, (client, engagement, enterprise, repo) = stopped_part_way
    git(engagement, "add", "-A")
    git(engagement, "commit", "-q", "-m", "a promotion that stopped part-way")
    repo.refresh()
    enterprise_before = git(enterprise, "rev-parse", "HEAD"), git(enterprise, "status", "--short")

    planned = client.post("/api/promote/plan", json=_SELECTION).json()

    assert planned["originals_to_replace"] == [LEFT_BEHIND_END]
    assert planned["entities_to_add"] == [] and planned["schema_errors"] == []

    again = _promote(client)

    assert again["executed"], again
    assert _outcomes(again) == {LEFT_BEHIND_END: "replaced"}
    assert not (engagement / _REQUIREMENTS / f"{LEFT_BEHIND_END}.md").exists()
    assert reference_to(engagement, LEFT_BEHIND_END) is not None
    assert reference_to(engagement, PROMOTED) is not None
    assert (git(enterprise, "rev-parse", "HEAD"), git(enterprise, "status", "--short")) == enterprise_before
    assert collect_verification_errors(engagement, include_diagrams=True) == []
    assert collect_verification_errors(enterprise, include_diagrams=True) == []
