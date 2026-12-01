"""An engagement attached read-only for an upgrade is reviewed, then upgraded as one commit by the machine
account, or left read-only. [EN.2, Q11; 4b.5]

The review runs the steps on a copy and writes nothing. Accepting is held to the review's digest, commits
with `Requested-by:` and `Upgraded-from:`, pushes, and opens the engagement for writing — or, where the
remote refuses the push to its branch, publishes `arch-upgrade/format-<N>` and keeps it read-only until
that is merged upstream.
"""

from __future__ import annotations

import shutil
import subprocess
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from starlette.testclient import TestClient

from src.application.artifacts.repository import ArtifactRepository
from src.application.artifacts.visibility import UNRESTRICTED
from src.application.repository_upgrade.registry import FORMAT_CONTRACT_VERSION
from src.config.git_identity import load_service_git_identity
from src.infrastructure.artifact_index import shared_artifact_index
from src.infrastructure.backend import engagement_attachments
from src.infrastructure.backend.served_engagements import stop_serving
from src.infrastructure.rest.routers import _served
from src.infrastructure.workspace.engagement_repo_template import create_engagement_repo
from tests.support.access_fixtures import ENGAGEMENT, ServedAccounts, serving_accounts
from tests.support.identity_fixtures import account

_UPGRADE = "/admin/api/engagements/ENG-B/upgrade"


def _git(root: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=root, check=True, capture_output=True, text=True).stdout.strip()


@pytest.fixture
def served(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[ServedAccounts]:
    served = serving_accounts(tmp_path / "accounts")
    first = create_engagement_repo(tmp_path / "start" / ENGAGEMENT)
    _served.serve(_served.ServedEngagement(
        ENGAGEMENT, ArtifactRepository(shared_artifact_index(first), scope=UNRESTRICTED), first,
    ))
    monkeypatch.setattr(engagement_attachments, "load_workspace_config", lambda start=None: (tmp_path, {}))
    account(served.identity, "olga", administrator=True, role=None)
    yield served
    stop_serving("ENG-B")


def _due(tmp_path: Path) -> Path:
    """A repository one step behind: its default schemata are missing, and that is committed."""
    root = create_engagement_repo(tmp_path / "engagements" / "ENG-B" / "architecture-repository")
    shutil.rmtree(root / ".arch-repo" / "schemata")
    _git(root, "add", "-A")
    _git(root, "-c", "user.name=t", "-c", "user.email=t@example.org", "commit", "-qm", "drop the schemata")
    return root


def _attached(served: ServedAccounts) -> TestClient:
    olga = served.client()
    assert served.log_in(olga, "olga").status_code == 200
    offer = {"name": "ENG-B", "source": {"kind": "folder", "path": "ENG-B/architecture-repository"}}
    checked = olga.post("/admin/api/engagements?check=true", json=offer, headers=served.page_headers).json()
    assert checked["outcome"] == "upgradable", checked
    added = olga.post("/admin/api/engagements", json={**offer, "expected_digest": checked["digest"]},
                      headers=served.page_headers)
    assert added.status_code == 201 and added.json()["read_only"], added.text
    return olga


def _row(olga: TestClient) -> dict[str, Any]:
    return {row["name"]: row for row in olga.get("/admin/api/engagements").json()["items"]}["ENG-B"]


def _decide(olga: TestClient, served: ServedAccounts, decision: str, digest: str | None) -> Any:
    return olga.post(_UPGRADE, json={"decision": decision, "expected_digest": digest}, headers=served.page_headers)


def test_the_review_names_each_steps_files_and_writes_nothing(served: ServedAccounts, tmp_path: Path) -> None:
    root = _due(tmp_path)
    olga = _attached(served)
    head = _git(root, "rev-parse", "HEAD")

    review = olga.get(_UPGRADE).json()

    steps = {step["step_id"]: step for step in review["steps"]}
    assert "default-schemata-ensure" in steps, review
    written = steps["default-schemata-ensure"]["files"]
    assert any(change["path"].startswith(".arch-repo/schemata/") for change in written)
    assert review["to_format"] == FORMAT_CONTRACT_VERSION and len(review["digest"]) == 64
    assert not (root / ".arch-repo" / "schemata").exists() and _git(root, "rev-parse", "HEAD") == head
    assert _git(root, "status", "--porcelain") == ""


def test_accepting_commits_as_the_machine_account_and_opens_it(served: ServedAccounts, tmp_path: Path) -> None:
    root = _due(tmp_path)
    olga = _attached(served)
    digest = olga.get(_UPGRADE).json()["digest"]

    accepted = _decide(olga, served, "accept", digest)

    assert accepted.status_code == 200, accepted.text
    assert (accepted.json()["published"], accepted.json()["read_only"]) == ("local", False)
    message = _git(root, "log", "-1", "--format=%B")
    assert "Requested-by: olga" in message and "Upgraded-from: format" in message
    assert _git(root, "log", "-1", "--format=%an") == load_service_git_identity().name, "the machine account"
    found = _served.find("ENG-B")
    assert found is not None and not found.read_only
    assert olga.get(_UPGRADE).status_code == 409, "nothing is due any more"


def test_accepting_is_held_to_the_review(served: ServedAccounts, tmp_path: Path) -> None:
    root = _due(tmp_path)
    olga = _attached(served)
    digest = olga.get(_UPGRADE).json()["digest"]
    (root / ".arch-repo" / "schemata").mkdir()  # one of the files the step would write is there now
    (root / ".arch-repo" / "schemata" / "attributes.application-component.schema.json").write_text("{}")

    assert _decide(olga, served, "accept", None).status_code == 422
    assert _decide(olga, served, "accept", digest).status_code == 409


def test_rejecting_keeps_it_read_only_and_is_in_its_history(served: ServedAccounts, tmp_path: Path) -> None:
    _due(tmp_path)
    olga = _attached(served)

    rejected = _decide(olga, served, "reject", None)

    assert rejected.status_code == 200 and rejected.json()["read_only"] is True
    found = _served.find("ENG-B")
    assert found is not None and found.read_only
    kinds = {row["kind"] for row in olga.get("/admin/api/access/changes").json()["items"]}
    assert "engagement-upgrade-rejected" in kinds


def test_where_the_remote_refuses_the_push_it_waits_on_a_branch_until_merged(
    served: ServedAccounts, tmp_path: Path,
) -> None:
    root = _due(tmp_path)
    remote = tmp_path / "remote"
    subprocess.run(["git", "clone", "-q", str(root), str(remote)], check=True)
    _git(root, "remote", "add", "origin", str(remote))
    _git(root, "fetch", "-q", "origin")
    _git(root, "branch", "-q", "-u", "origin/main")
    olga = _attached(served)

    waiting = _decide(olga, served, "accept", olga.get(_UPGRADE).json()["digest"]).json()

    branch = f"arch-upgrade/format-{FORMAT_CONTRACT_VERSION}"
    assert (waiting["published"], waiting["branch"], waiting["read_only"]) == ("branch", branch, True)
    assert _git(remote, "branch", "--list", branch)
    row = _row(olga)
    assert (row["read_only"], row["pending_upgrade"]) == (True, False), "opened read-only at once"
    waits = row["awaiting_merge"]
    assert (waits["branch"], waits["commit"]) == (branch, _git(root, "rev-parse", "HEAD"))
    assert olga.get("/e/ENG-B/api/entities").status_code == 200, "served, for reading"
    still = _decide(olga, served, "accept", olga.get(_UPGRADE).json()["digest"]).json()
    assert still["read_only"] is True, "not merged upstream yet"

    _git(remote, "merge", "-q", "--ff-only", branch)
    opened = _decide(olga, served, "accept", olga.get(_UPGRADE).json()["digest"]).json()

    assert (opened["published"], opened["read_only"]) == ("nothing", False)
    assert _row(olga)["awaiting_merge"] is None
