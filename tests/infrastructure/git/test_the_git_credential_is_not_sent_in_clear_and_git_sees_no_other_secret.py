"""The git service credential and the environment git runs in (acceptance 1.9a; C12, SC20).

Old behaviour: a plain-`http://` origin was bound like an https one, so the askpass helper answered it with
the token in clear; and every git process inherited the backend's whole environment.
"""

from __future__ import annotations

import asyncio
import subprocess
from collections.abc import Iterator
from pathlib import Path

import pytest

from src.application.git_process_environment import git_process_environment, is_allowed_for_git
from src.infrastructure.git import _git_command, held_credentials
from src.infrastructure.git._git_command import ask_origin, push_to_origin, run_repo_git
from src.infrastructure.git.git_askpass import build_git_env, create_askpass_script
from src.infrastructure.git.git_auth import GitCredentials, cleartext_remotes, credential_origins
from src.infrastructure.git.git_sync import GitSyncManager, RepoSpec
from src.infrastructure.git.held_credentials import CleartextRemoteRefused
from src.infrastructure.mutation_adapters import run_git

_TOKEN = "s3cret-token"
_SECRETS = {
    "ARCH_ASSURANCE_MASTER_PASSWORD": "the vault's master password",
    "ARCH_IDENTITY_PEPPER_FILE": "/run/secrets/pepper",
    "AWS_SECRET_ACCESS_KEY": "an unrelated secret",
    "DATABASE_URL": "postgres://user:pw@db/x",
}


def _repository(root: Path, remote: str) -> Path:
    root.mkdir()
    subprocess.run(["git", "init", "-q", "-b", "main", str(root)], check=True)
    subprocess.run(["git", "-C", str(root), "remote", "add", "origin", remote], check=True)
    return root


@pytest.fixture
def holding_a_credential() -> Iterator[None]:
    held_credentials.hold(GitCredentials(https_username="svc", https_password=_TOKEN))
    yield
    held_credentials.release()


@pytest.fixture
def no_git_runs(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, ...]]:
    started: list[tuple[str, ...]] = []

    def record(repo: Path, args: tuple[str, ...], **_kwargs: object) -> subprocess.CompletedProcess[str]:
        started.append(tuple(args))
        return subprocess.CompletedProcess(args, 0, "", "")

    monkeypatch.setattr(_git_command, "run_git", record)
    return started


class TestAPlainHttpRemote:
    def test_it_is_never_an_origin_the_credential_is_bound_to(self) -> None:
        urls = ["http://git.example.com/team/repo.git", "https://git.example.com/team/repo.git"]

        assert credential_origins(urls) == {"https://git.example.com"}
        assert cleartext_remotes(urls) == ("http://git.example.com/team/repo.git",)

    def test_the_askpass_helper_gives_it_nothing(self) -> None:
        askpass = create_askpass_script()
        credentials = GitCredentials(https_username="svc", https_password=_TOKEN).for_origins(
            ["http://git.example.com/team/repo.git"],
        )
        try:
            env = build_git_env(credentials, askpass)
            answer = subprocess.run(
                [str(askpass), "Password for 'http://svc@git.example.com': "], env=env, capture_output=True,
                text=True, timeout=10,
            ).stdout.strip()
        finally:
            askpass.unlink(missing_ok=True)

        assert answer == ""

    @pytest.mark.parametrize("reach", [push_to_origin, ask_origin])
    def test_it_is_refused_while_a_credential_is_held_and_git_is_not_started(
        self, tmp_path: Path, holding_a_credential: None, no_git_runs: list[tuple[str, ...]], reach,  # type: ignore[no-untyped-def]
    ) -> None:
        repo = _repository(tmp_path / "repo", "http://svc:embedded@git.example.com/team/repo.git")

        with pytest.raises(CleartextRemoteRefused) as refused:
            reach(repo, "origin", "main")

        assert no_git_runs == []
        assert "http://git.example.com/team/repo.git" in str(refused.value)
        assert "embedded" not in str(refused.value), "the refusal names the remote without its userinfo"

    def test_an_https_remote_is_reached(
        self, tmp_path: Path, holding_a_credential: None, no_git_runs: list[tuple[str, ...]],
    ) -> None:
        repo = _repository(tmp_path / "repo", "https://git.example.com/team/repo.git")

        ask_origin(repo, "fetch", "origin")

        assert no_git_runs == [("fetch", "origin")]

    def test_a_push_url_over_http_is_refused_though_the_fetch_url_is_https(
        self, tmp_path: Path, holding_a_credential: None, no_git_runs: list[tuple[str, ...]],
    ) -> None:
        repo = _repository(tmp_path / "repo", "https://git.example.com/team/repo.git")
        subprocess.run(
            ["git", "-C", str(repo), "remote", "set-url", "--push", "origin", "http://git.example.com/team/repo.git"],
            check=True,
        )

        with pytest.raises(CleartextRemoteRefused):
            push_to_origin(repo, "origin", "main")

        assert no_git_runs == []

    def test_a_workspace_holding_no_credential_is_left_to_reach_what_it_names(
        self, tmp_path: Path, no_git_runs: list[tuple[str, ...]],
    ) -> None:
        held_credentials.release()
        repo = _repository(tmp_path / "repo", "http://localhost:9/team/repo.git")

        ask_origin(repo, "fetch", "origin")

        assert no_git_runs == [("fetch", "origin")]

    def test_the_background_fetch_does_not_contact_it_and_reports_why(
        self, tmp_path: Path, holding_a_credential: None,
    ) -> None:
        repo = _repository(tmp_path / "repo", "http://git.example.com/team/repo.git")
        manager = GitSyncManager([RepoSpec(repo, "engagement")])
        started: list[tuple[str, ...]] = []

        async def record(_repo: Path, *args: str, timeout: float = 10.0) -> tuple[int, str, str]:
            started.append(args)
            return 0, "", ""

        manager._git = record  # type: ignore[method-assign]

        outcome = asyncio.run(manager._fetch_origin(repo))

        assert started == []
        assert "plain http" in str(outcome)


class TestTheEnvironmentGitRunsIn:
    @pytest.fixture(autouse=True)
    def _a_backend_environment_full_of_secrets(self, monkeypatch: pytest.MonkeyPatch) -> None:
        for name, value in _SECRETS.items():
            monkeypatch.setenv(name, value)
        monkeypatch.setenv("ARCH_GIT_HTTPS_TOKEN", _TOKEN)

    def _seen_by_git(self, repo: Path, runner) -> dict[str, str]:  # type: ignore[no-untyped-def]
        """What a command started *by* git finds in its environment: a shell alias printing it."""
        output = runner(repo, "-c", "alias.show-environment=!env", "show-environment")
        return dict(line.split("=", 1) for line in output.splitlines() if "=" in line)

    def test_a_command_git_starts_sees_only_allow_listed_names(self, tmp_path: Path) -> None:
        repo = _repository(tmp_path / "repo", "https://git.example.com/team/repo.git")

        seen = self._seen_by_git(repo, lambda root, *args: run_git(root, args).stdout)

        assert "PATH" in seen
        assert not set(_SECRETS) & set(seen)
        # git adds a few of its own (`GIT_DIR`, `GIT_PREFIX`) and the shell `PWD`, `SHLVL`, `_`.
        the_shells_own = {"PWD", "SHLVL", "_", "OLDPWD"}
        unexpected = {name for name in seen if not is_allowed_for_git(name) and name not in the_shells_own}
        assert unexpected == set()

    def test_the_same_holds_with_a_credential_held(self, tmp_path: Path, holding_a_credential: None) -> None:
        repo = _repository(tmp_path / "repo", "https://git.example.com/team/repo.git")

        seen = self._seen_by_git(repo, lambda root, *args: run_repo_git(root, *args)[1])

        assert not set(_SECRETS) & set(seen)
        assert seen["GIT_TERMINAL_PROMPT"] == "0", "the askpass wiring is there"

    def test_the_askpass_environment_is_allow_listed_too(self) -> None:
        askpass = create_askpass_script()
        try:
            env = build_git_env(GitCredentials(https_username="svc", https_password=_TOKEN), askpass)
        finally:
            askpass.unlink(missing_ok=True)

        assert not set(_SECRETS) & set(env)
        assert all(is_allowed_for_git(name) for name in env)

    def test_an_environment_handed_in_is_filtered_as_the_process_one_is(self) -> None:
        handed = {"PATH": "/usr/bin", "GIT_AUTHOR_NAME": "Ada", "LC_ALL": "C", **_SECRETS}

        given = git_process_environment(handed)

        # What was handed in and is git's to have, and the configuration every git process is given
        # (tests/infrastructure/git/test_a_repositorys_own_configuration_runs_nothing.py) — no secret.
        assert {name: value for name, value in given.items() if not name.startswith("GIT_CONFIG_")} == {
            "PATH": "/usr/bin", "GIT_AUTHOR_NAME": "Ada", "LC_ALL": "C",
        }
        assert not set(_SECRETS) & set(given)
