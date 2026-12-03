"""Where the repositories are on the server's disk, and what tools the backend offers, are not told to
whoever asks. [9.1]"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from src.application.access.default_policies import READER
from src.application.artifacts.repository import ArtifactRepository
from src.application.artifacts.visibility import UNRESTRICTED
from src.infrastructure.artifact_index import shared_artifact_index
from src.infrastructure.rest.routers import state
from tests.support.access_fixtures import ENGAGEMENT, ServedAccounts, serving_accounts
from tests.support.identity_fixtures import account
from tests.support.scoped_corpus import two_group_repository


@pytest.fixture
def served(tmp_path: Path) -> ServedAccounts:
    root = two_group_repository(tmp_path, ENGAGEMENT)
    served = serving_accounts(tmp_path / "accounts")
    state.init_state(ArtifactRepository(shared_artifact_index(root), scope=UNRESTRICTED), root, None)
    return served


def _as(served: ServedAccounts, login: str, **made: Any) -> Any:
    account(served.identity, login, **made)
    browser = served.client()
    assert served.log_in(browser, login).status_code == 200
    return browser


def test_the_server_info_names_the_repository_roots_to_system_administrators_only(
    served: ServedAccounts, tmp_path: Path,
) -> None:
    grace = _as(served, "grace", role=READER)
    olga = _as(served, "olga", administrator=True, role=None)

    to_grace, to_olga = grace.get("/admin/api/server-info"), olga.get("/admin/api/server-info")

    assert to_grace.status_code == 200 and str(tmp_path) not in to_grace.text
    assert to_grace.json()["engagement_root"] is None
    assert to_olga.json()["engagement_root"] is not None


def test_the_backend_identity_names_the_repository_roots_to_system_administrators_only(
    served: ServedAccounts, tmp_path: Path,
) -> None:
    """Old behaviour: every reader was told the absolute roots, which `/admin/api/server-info` already withheld."""
    grace = _as(served, "grace", role=READER)
    olga = _as(served, "olga", administrator=True, role=None)

    to_grace, to_olga = grace.get("/api/backend-identity"), olga.get("/api/backend-identity")

    assert to_grace.status_code == 200 and str(tmp_path) not in to_grace.text
    assert to_grace.json()["repo_roots"] is None
    assert to_olga.json()["repo_roots"], to_olga.text


def test_health_says_only_that_the_backend_serves(served: ServedAccounts) -> None:
    answer = served.client().get("/health")

    assert (answer.status_code, answer.json()) == (200, {"status": "ok"})
