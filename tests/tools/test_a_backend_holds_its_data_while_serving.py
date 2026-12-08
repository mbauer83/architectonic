"""Serving ownership is local to the data, including across OS processes."""

from __future__ import annotations

import fcntl
import os
import subprocess
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import Mock

import pytest

from src.infrastructure.backend import arch_backend, backend_start_lock

_LOCK_NAME = ".backend-serving.lock"


@contextmanager
def _hold_in_another_process(directory: Path) -> Iterator[subprocess.Popen[str]]:
    directory.mkdir(parents=True, exist_ok=True)
    script = """\
import fcntl, os, sys
with open(sys.argv[1], "w") as lock:
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    lock.write(str(os.getpid()))
    lock.flush()
    print("held", flush=True)
    sys.stdin.read()
"""
    with subprocess.Popen(
        [sys.executable, "-c", script, str(directory / _LOCK_NAME)],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True,
    ) as child:
        try:
            assert child.stdout is not None
            assert child.stdout.readline().strip() == "held"
            yield child
        finally:
            if child.poll() is None:
                child.kill()
            child.wait(timeout=5)


def _assert_unlocked(directory: Path) -> None:
    with (directory / _LOCK_NAME).open("r+") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)


def _assert_held(directory: Path) -> None:
    with (directory / _LOCK_NAME).open("r") as lock:
        assert lock.read() == str(os.getpid())
        with pytest.raises(BlockingIOError):
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)


def test_serving_acquires_and_releases_a_lock_independent_of_the_launcher(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("ARCH_BACKEND_STATE_DIR", str(tmp_path))
    with backend_start_lock.backend_start_lock(tmp_path, timeout_s=0):
        with backend_start_lock.backend_data_lock(tmp_path):
            _assert_held(tmp_path)
        _assert_unlocked(tmp_path)


def test_a_second_process_is_refused_and_a_dead_holders_file_is_reusable(tmp_path: Path) -> None:
    with _hold_in_another_process(tmp_path) as holder:
        with pytest.raises(RuntimeError, match=rf"{tmp_path}.*pid {holder.pid}"):
            with backend_start_lock.backend_data_lock(tmp_path):
                pytest.fail("another process already holds this data directory")
        holder.kill()
        holder.wait(timeout=5)

    assert (tmp_path / _LOCK_NAME).read_text() == str(holder.pid)
    with backend_start_lock.backend_data_lock(tmp_path):
        _assert_held(tmp_path)


@pytest.fixture
def start_backend(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path, Mock, Mock]:
    state_dir = tmp_path / "state"
    assurance_dir = tmp_path / "assurance"
    monkeypatch.setenv("ARCH_BACKEND_STATE_DIR", str(state_dir))
    monkeypatch.setenv("ARCH_ASSURANCE_DB_PATH", str(assurance_dir / "store.db"))
    settings = tmp_path / "settings.yaml"
    settings.write_text("storage: {assurance: {store_backend: sqlcipher}}\n", encoding="utf-8")
    monkeypatch.setenv("ARCH_SETTINGS_PATH", str(settings))
    monkeypatch.setattr(arch_backend.server_roots, "resolve_server_roots", lambda *_: (tmp_path, None))
    monkeypatch.setattr(arch_backend, "_is_background_tty_job", lambda: False)
    monkeypatch.setattr(arch_backend, "_guard_prestart", lambda *_, **__: True)
    monkeypatch.setattr(arch_backend._lifecycle_cli, "_serving_port", lambda _: 0)
    open_resources = Mock()
    serve = Mock()
    monkeypatch.setattr(arch_backend, "open_what_is_served", open_resources)
    monkeypatch.setattr(arch_backend, "_get_git_credentials", lambda: None)
    monkeypatch.setattr(arch_backend, "_build_app", lambda **_: object())
    monkeypatch.setattr(arch_backend, "_serve", serve)
    return state_dir, assurance_dir, open_resources, serve


@pytest.mark.parametrize("occupied", ["workspace", "assurance"])
def test_start_refuses_an_occupied_directory_before_opening_resources(
    start_backend: tuple[Path, Path, Mock, Mock], occupied: str, monkeypatch: pytest.MonkeyPatch,
) -> None:
    state_dir, assurance_dir, open_resources, serve = start_backend
    directory = state_dir if occupied == "workspace" else assurance_dir
    inspect_state = Mock(return_value=True)
    monkeypatch.setattr(arch_backend, "_guard_prestart", inspect_state)
    with _hold_in_another_process(directory) as holder, pytest.raises(SystemExit) as refused:
        arch_backend.main(["--port", "0"])

    assert isinstance(refused.value.code, str)
    assert str(directory) in refused.value.code
    assert f"pid {holder.pid}" in refused.value.code
    inspect_state.assert_not_called()
    open_resources.assert_not_called()
    serve.assert_not_called()
    assert not (state_dir / "backend.pid").exists()
    if occupied == "assurance":
        _assert_unlocked(state_dir)


def test_start_holds_both_locks_through_server_exit_and_pid_cleanup(
    start_backend: tuple[Path, Path, Mock, Mock], monkeypatch: pytest.MonkeyPatch,
) -> None:
    state_dir, assurance_dir, open_resources, serve = start_backend
    remove_state = arch_backend.remove_own_backend_state

    def assert_ownership(*_: object, **__: object) -> None:
        _assert_held(state_dir)
        _assert_held(assurance_dir)

    def clean_up() -> None:
        assert_ownership()
        remove_state()

    open_resources.side_effect = assert_ownership
    serve.side_effect = assert_ownership
    monkeypatch.setattr(arch_backend, "remove_own_backend_state", clean_up)
    arch_backend.main(["--port", "0"])

    open_resources.assert_called_once()
    serve.assert_called_once()
    _assert_unlocked(state_dir)
    _assert_unlocked(assurance_dir)
    assert not (state_dir / "backend.pid").exists()
