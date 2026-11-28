"""An engagement a backend serves is synchronised, whichever of the workspace's it is. [4b.1]

Synchronisation polled the workspace's active engagement and the enterprise repository. A backend that
serves further engagements would have served them and never pulled them — content drifting from its
remote with nothing saying so.
"""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

import src.infrastructure.backend.arch_backend_app as backend_app
from src.infrastructure.rest.routers import _served
from src.infrastructure.workspace.git_repos import configured_git_repos


def _git(name: str) -> dict[str, object]:
    path = f"engagements/{name}/architecture-repository"
    return {"git": {"url": f"https://git.example.org/{name}.git", "path": path}}


@pytest.fixture
def workspace(tmp_path: Path) -> Path:
    config = {
        "enterprise": {"git": {"url": "https://git.example.org/enterprise.git", "path": "enterprise-repository"}},
        "engagements": {
            "active": "ENG-A",
            "available": {
                "ENG-A": _git("ENG-A"), "ENG-B": _git("ENG-B"),
                "ENG-LOCAL": {"local": "engagements/ENG-LOCAL/architecture-repository"},
            },
        },
    }
    (tmp_path / "arch-workspace.yaml").write_text(yaml.safe_dump(config), encoding="utf-8")
    return tmp_path


def _named(workspace: Path, repos: list) -> list[tuple[str, str]]:  # type: ignore[type-arg]
    return [(str(repo.path.relative_to(workspace)), repo.role) for repo in repos]


def test_the_active_engagement_and_the_enterprise_repository_as_before(workspace: Path) -> None:
    assert _named(workspace, configured_git_repos(workspace)) == [
        ("engagements/ENG-A/architecture-repository", "engagement"), ("enterprise-repository", "enterprise"),
    ]


def test_and_each_further_engagement_that_is_served_once(workspace: Path) -> None:
    repos = configured_git_repos(workspace, also=["ENG-A", "ENG-B", "ENG-B"])

    assert _named(workspace, repos) == [
        ("engagements/ENG-A/architecture-repository", "engagement"), ("enterprise-repository", "enterprise"),
        ("engagements/ENG-B/architecture-repository", "engagement"),
    ]


def test_an_engagement_that_is_a_local_directory_or_not_declared_has_nothing_to_be_synchronised_with(
    workspace: Path,
) -> None:
    assert len(configured_git_repos(workspace, also=["ENG-LOCAL", "ENG-UNDECLARED"])) == 2


def test_the_backend_asks_for_every_engagement_it_serves(workspace: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(workspace)
    for name in ("ENG-A", "ENG-B"):
        root = workspace / "engagements" / name / "architecture-repository"
        _served.serve(_served.ServedEngagement(name, None, root), beside_the_others=True)  # type: ignore[arg-type]

    polled = backend_app.find_git_repos()

    assert {repo.path.parent.name for repo in polled if repo.role == "engagement"} == {"ENG-A", "ENG-B"}
