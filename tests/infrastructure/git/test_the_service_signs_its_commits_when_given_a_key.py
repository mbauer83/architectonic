"""Service-signed commits are opt-in: a deployment names a key, and every commit the server makes is
signed with it. [1.9; I-10]

The signature is the service's — it says the commit came through this server — while the author line
says for whom. Without a key nothing about signing is touched.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from src.config.git_identity import ENV_SIGNING_KEY_FILE, load_service_git_identity
from src.infrastructure.git._git_command import commit_with_identity


@pytest.fixture
def repository(tmp_path: Path) -> Path:
    root = tmp_path / "repo"
    root.mkdir()
    subprocess.run(["git", "init", "-q", "-b", "main", str(root)], check=True)
    return root


@pytest.fixture
def key(tmp_path: Path) -> Path:
    path = tmp_path / "keys" / "service"
    path.parent.mkdir()
    subprocess.run(
        ["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "service", "-f", str(path)], check=True,
    )
    return path


def _commit(repository: Path, name: str) -> tuple[int, str]:
    (repository / f"{name}.md").write_text(name)
    subprocess.run(["git", "-C", str(repository), "add", "-A"], check=True)
    code, _out, error = commit_with_identity(repository, f"change {name}")
    return code, error


def _raw_head(repository: Path) -> str:
    return subprocess.run(
        ["git", "-C", str(repository), "cat-file", "commit", "HEAD"], check=True, capture_output=True, text=True,
    ).stdout


def test_with_a_key_the_commit_carries_a_signature_that_verifies_as_the_service(
    repository: Path, key: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(ENV_SIGNING_KEY_FILE, str(key))

    code, error = _commit(repository, "signed")

    assert code == 0, error
    assert "gpgsig -----BEGIN SSH SIGNATURE-----" in _raw_head(repository)
    signers = tmp_path / "allowed_signers"
    signers.write_text(f"{load_service_git_identity().email} {key.with_suffix('.pub').read_text()}")
    verified = subprocess.run(
        ["git", "-C", str(repository), "-c", "gpg.format=ssh", "-c", f"gpg.ssh.allowedSignersFile={signers}",
         "verify-commit", "HEAD"],
        capture_output=True, text=True, check=False,
    )
    assert verified.returncode == 0, verified.stderr


def test_without_a_key_the_commit_is_not_signed(repository: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(ENV_SIGNING_KEY_FILE, raising=False)

    code, error = _commit(repository, "plain")

    assert code == 0, error
    assert "gpgsig" not in _raw_head(repository)


def test_a_key_that_is_not_there_fails_the_commit_and_says_which_variable(
    repository: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Asked-for signing that silently does not happen would look the same in every listing."""
    monkeypatch.setenv(ENV_SIGNING_KEY_FILE, str(tmp_path / "missing"))

    code, error = _commit(repository, "unsigned")

    assert code != 0
    assert ENV_SIGNING_KEY_FILE in error
    committed = subprocess.run(
        ["git", "-C", str(repository), "rev-list", "--all"], capture_output=True, text=True, check=False,
    )
    assert committed.stdout == "", "nothing was committed"
