"""Where the repositories are on the server's disk, and what tools the backend offers, are not told to
whoever asks. [9.1]"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from src.application.access.default_policies import READER
from src.application.artifacts.repository import ArtifactRepository
from src.application.artifacts.visibility import UNRESTRICTED
from src.application.identity.tokens import mint_token
from src.domain.identity.token_scope import TokenScope
from src.infrastructure.artifact_index import shared_artifact_index
from src.infrastructure.backend.backend_probe import probe_backend_identity
from src.infrastructure.backend.local_tooling import ENV_TOKEN
from src.infrastructure.rest.routers import state
from tests.support.access_fixtures import ENGAGEMENT, ServedAccounts, serving_accounts
from tests.support.identity_fixtures import NOW, account
from tests.support.scoped_corpus import two_group_repository
from tests.support.served_over_a_socket import served_over_a_socket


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


@pytest.mark.parametrize(("administrator", "confirmed"), [(True, True), (False, False)])
def test_this_projects_own_probe_is_told_the_roots_with_a_system_administrators_token_only(
    served: ServedAccounts, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, administrator: bool, confirmed: bool,
) -> None:
    """The upgrade guard, the endpoint planner and the write command line ask as whoever runs them, with
    that person's token: the probe they share confirms a backend for a system administrator, and reads
    "cannot confirm" for anyone else."""
    holder = account(served.identity, "olga", administrator=administrator)
    scope = TokenScope(engagements=frozenset({ENGAGEMENT}))
    monkeypatch.delenv(f"{ENV_TOKEN}_FILE", raising=False)
    monkeypatch.setenv(ENV_TOKEN, mint_token(served.identity, holder.id, name="tooling", scope=scope, now=NOW).text)

    with served_over_a_socket(served.app) as backend:
        identity = probe_backend_identity(backend, timeout_s=10)

    assert (identity is not None) is confirmed
    if identity is not None:
        assert any(str(tmp_path) in root for root in identity.repo_roots)


def test_health_says_only_that_the_backend_serves(served: ServedAccounts) -> None:
    answer = served.client().get("/health")

    assert (answer.status_code, answer.json()) == (200, {"status": "ok"})
