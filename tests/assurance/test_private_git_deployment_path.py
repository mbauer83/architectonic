"""A private-git deployment uses the same repository from init through serving."""

import argparse
from pathlib import Path

import pytest

from src.domain.yaml_documents import parse_yaml
from src.infrastructure.assurance import _credential_accounts as accounts
from src.infrastructure.assurance.capability import capability_for_deployment
from src.infrastructure.backend import _serving_data
from src.infrastructure.backend.backend_start_lock import BackendDataInUse, backend_data_lock
from src.infrastructure.cli import _assurance_commands as cli
from src.infrastructure.cli import _assurance_status as status
from src.infrastructure.deployment import layout
from src.infrastructure.mcp.assurance_mcp import context


@pytest.fixture(params=["compatibility", "explicit"])
def deployment(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, request: pytest.FixtureRequest,
) -> Path:
    config = tmp_path / "settings.yaml"
    config.write_text(
        "storage: {assurance: {store_backend: private-git, signals_backend: sqlite, activation_policy: persistent}}\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(layout, "source_tree_root", lambda: tmp_path)
    monkeypatch.setattr(context, "_workspace_root", lambda: tmp_path)
    monkeypatch.setattr(cli, "_workspace_root", lambda: tmp_path)
    monkeypatch.setattr(cli, "write_storage_config", lambda *args: None)
    monkeypatch.setattr(cli, "_running_backend_url", lambda: None)
    monkeypatch.setattr(status, "backend_holds_store_open", lambda: None)
    monkeypatch.setenv("ARCH_SETTINGS_PATH", str(config))
    monkeypatch.setenv("ARCH_BACKEND_STATE_DIR", str(tmp_path / "state"))
    monkeypatch.delenv("ARCH_ASSURANCE_DB_PATH", raising=False)
    if request.param == "explicit":
        repo_path = tmp_path / "volumes" / "encrypted-tree"
        monkeypatch.setenv("ARCH_ASSURANCE_DB_PATH", str(repo_path))
        return repo_path
    return tmp_path / ".arch-assurance-git"


def test_init_then_serving_and_status_use_the_same_path(
    deployment: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch,
) -> None:
    with _serving_data.hold_serving_data():
        pass  # The serving lock can leave a file in a directory that is still uninitialized.
    args = argparse.Namespace(backend="private-git", signals=None, db_path=None, force=False)
    assert cli.cmd_init(args) == 0
    initialized = parse_yaml(capsys.readouterr().out)

    assert initialized["repo_path"] == str(deployment)
    assert initialized["signals_backend"] == "sqlite"
    assert accounts.present(accounts.GIT_KEY, deployment)
    accounts.write(accounts.SETUP_GATE, deployment, "1")
    serving = context.AssuranceContext()
    store = serving.store
    try:
        assert store.is_unlocked()  # The serving path and activation credential scope agree.
        capability = capability_for_deployment()
        assert capability.db_path == deployment
        assert capability.enabled

        assert cli.cmd_status(args) == 0
        reported = parse_yaml(capsys.readouterr().out)
        assert reported["db_path"] == str(deployment)
        assert reported["db_exists"] is True
        assert reported["key_in_keychain"] is True
        assert reported["status"] == "locked"

        monkeypatch.setattr(status, "backend_holds_store_open", store.is_unlocked)
        assert cli.cmd_status(args) == 0
        assert parse_yaml(capsys.readouterr().out)["status"] == "unlocked"
    finally:
        store.lock()


def test_serving_reserves_the_private_git_repository(deployment: Path) -> None:
    with _serving_data.hold_serving_data():
        with pytest.raises(BackendDataInUse), backend_data_lock(deployment):
            pytest.fail("The serving lock must reserve the private-git store directory.")


def test_cli_unlock_identifies_private_git_without_calling_sqlcipher(
    deployment: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    from src.infrastructure.assurance import activation

    def unexpected_sqlcipher_activation(_path: Path) -> None:
        pytest.fail("The SQLCipher activation helper cannot activate a private-git store.")

    monkeypatch.setattr(activation, "activate_store", unexpected_sqlcipher_activation)
    assert cli.cmd_unlock(argparse.Namespace(db_path=None)) == 1
    assert str(deployment) in capsys.readouterr().err
    assert not accounts.present(accounts.SETUP_GATE, deployment)
