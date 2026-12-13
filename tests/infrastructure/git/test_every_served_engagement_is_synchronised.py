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
from src.infrastructure.workspace.git_repos import configured_git_repos, served_git_repos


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


def _engagement(workspace: Path, name: str) -> Path:
    return workspace / "engagements" / name / "architecture-repository"


def test_the_workspace_declares_its_active_engagement_and_the_enterprise_repository(workspace: Path) -> None:
    assert _named(workspace, configured_git_repos(workspace)) == [
        ("engagements/ENG-A/architecture-repository", "engagement"), ("enterprise-repository", "enterprise"),
    ]


def test_each_engagement_served_is_synchronised_once_and_the_enterprise_repository_it_is_read_over(
    workspace: Path,
) -> None:
    repos = served_git_repos(
        [_engagement(workspace, "ENG-A"), _engagement(workspace, "ENG-B"), _engagement(workspace, "ENG-B")],
        workspace / "enterprise-repository",
    )

    assert _named(workspace, repos) == [
        ("engagements/ENG-A/architecture-repository", "engagement"),
        ("engagements/ENG-B/architecture-repository", "engagement"),
        ("enterprise-repository", "enterprise"),
    ]


def test_an_engagement_that_is_a_local_directory_or_not_declared_has_nothing_to_be_synchronised_with(
    workspace: Path,
) -> None:
    repos = served_git_repos([_engagement(workspace, "ENG-LOCAL"), workspace / "elsewhere"], None)

    assert repos == []


def test_the_backend_asks_for_every_engagement_it_serves(workspace: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(workspace)
    for name in ("ENG-A", "ENG-B"):
        _served.serve(_served.ServedEngagement(name, None, _engagement(workspace, name)), beside_the_others=True)  # type: ignore[arg-type]

    polled = backend_app.find_git_repos()

    assert {repo.path.parent.name for repo in polled if repo.role == "engagement"} == {"ENG-A", "ENG-B"}


def test_the_repositories_polled_are_the_served_ones_whatever_directory_the_backend_started_in(
    workspace: Path, tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A backend started from a product checkout to serve a deployment elsewhere: the checkout's own workspace
    declares an enterprise clone at a relative path, which resolved against the working directory is a
    repository the backend does not serve. It polled that one every minute and failed, while the deployment it
    served declared a local enterprise repository with nothing to poll."""
    checkout = tmp_path_factory.mktemp("checkout")
    (checkout / "arch-workspace.yaml").write_text(yaml.safe_dump({
        "enterprise": {"git": {"url": "https://git.example.org/enterprise.git", "path": "enterprise-repository"}},
        "engagements": {"active": "ENG-A", "available": {"ENG-A": _git("ENG-A")}},
    }), encoding="utf-8")
    deployment = tmp_path_factory.mktemp("deployment")
    (deployment / "arch-workspace.yaml").write_text(yaml.safe_dump({
        "enterprise": {"local": "enterprise-repository"},
        "engagements": {"active": "ENG-A", "available": {"ENG-A": _git("ENG-A")}},
    }), encoding="utf-8")
    monkeypatch.chdir(checkout)
    _served.serve(_served.ServedEngagement(  # type: ignore[arg-type]
        "ENG-A", None, _engagement(deployment, "ENG-A"), enterprise_root=deployment / "enterprise-repository",
    ))

    polled = backend_app.find_git_repos()

    assert [(repo.path, repo.role) for repo in polled] == [(_engagement(deployment, "ENG-A").resolve(), "engagement")]
