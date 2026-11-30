"""No answer about engagements says where the deployment keeps a repository on disk: not the list, not a
check or an attach, not a refusal, not git's own words. [owner 2026-11-30 (2)]"""

from __future__ import annotations

import subprocess
from collections.abc import Iterator
from pathlib import Path

import pytest
from starlette.testclient import TestClient

from src.application.artifacts.repository import ArtifactRepository
from src.application.artifacts.visibility import UNRESTRICTED
from src.domain.repository.engagement_inspection import GitSource
from src.infrastructure.artifact_index import shared_artifact_index
from src.infrastructure.backend import engagement_attachments
from src.infrastructure.backend.served_engagements import stop_serving
from src.infrastructure.rest.routers import _served
from src.infrastructure.workspace import engagement_sources
from src.infrastructure.workspace.engagement_repo_template import create_engagement_repo
from tests.support.access_fixtures import ENGAGEMENT, ServedAccounts, serving_accounts
from tests.support.identity_fixtures import account

_ENGAGEMENTS = "/admin/api/engagements"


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


def _olga(served: ServedAccounts) -> TestClient:
    browser = served.client()
    assert served.log_in(browser, "olga").status_code == 200
    return browser


def _folder(name: str, path: str | None = None) -> dict[str, object]:
    return {"name": name, "source": {"kind": "folder", "path": path or f"{name}/architecture-repository"}}


def test_no_answer_or_refusal_names_a_location_on_disk(
    served: ServedAccounts, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    def git_naming_where(args: list[str], *_: object, **__: object) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(args, 128, "", f"fatal: could not create work tree dir '{args[-1]}'")

    monkeypatch.setattr(engagement_sources, "run_git", git_naming_where)
    root = create_engagement_repo(tmp_path / "engagements" / "ENG-B" / "architecture-repository")
    olga = _olga(served)
    page = served.page_headers
    checked = olga.post(f"{_ENGAGEMENTS}?check=true", json=_folder("ENG-B"), headers=page)
    answers = [
        checked,
        olga.post(_ENGAGEMENTS, json={**_folder("ENG-B"), "expected_digest": checked.json()["digest"]}, headers=page),
        olga.get(_ENGAGEMENTS),
        olga.delete(f"{_ENGAGEMENTS}/ENG-B?preview=true", headers=page),
        olga.post(f"{_ENGAGEMENTS}?check=true", json=_folder("ENG-Z", "nowhere/at-all"), headers=page),
        olga.post(f"{_ENGAGEMENTS}?check=true", json=_folder("ENG-Y", "ENG-B/architecture-repository"), headers=page),
        olga.post(f"{_ENGAGEMENTS}?check=true", headers=page, json={
            "name": "ENG-C", "source": {"kind": "git", "url": "https://127.0.0.1:9/nothing.git", "branch": "main"},
        }),
    ]

    assert [answer.status_code for answer in answers] == [200, 201, 200, 200, 422, 422, 409]
    for answer in answers:
        assert str(tmp_path) not in answer.text and str(root) not in answer.text, answer.text
    assert checked.json()["source"] == "a folder of the engagements directory"


def test_a_fetch_that_takes_too_long_is_refused_and_leaves_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    def late(args: list[str], *_: object, **__: object) -> subprocess.CompletedProcess[str]:
        Path(args[-1]).mkdir(parents=True)
        raise subprocess.TimeoutExpired(args, 120)

    monkeypatch.setattr(engagement_sources, "run_git", late)
    into = tmp_path / "clone"

    with pytest.raises(engagement_sources.FetchFailed, match="in time") as refused:
        engagement_sources.HardenedGitFetcher().clone(GitSource("https://git.example/b.git", "main"), into)

    assert str(tmp_path) not in str(refused.value) and not into.exists()
