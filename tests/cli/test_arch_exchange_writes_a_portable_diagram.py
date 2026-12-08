"""`arch-exchange portable-diagram` asks the backend serving the engagement for a diagram's portable file.

The export is decided and recorded where every other is, so the command never assembles a file itself: it
reads the backend's answer and writes it where it was told, and relays a refusal as it was given.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from src.infrastructure.cli import arch_exchange as cli
from src.infrastructure.cli import backend_write


def test_the_file_is_the_backends_answer_written_where_asked(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    asked: list[tuple[str, str]] = []
    monkeypatch.setattr(backend_write, "serving_url", lambda root: "http://backend")
    monkeypatch.setattr(backend_write, "fetch", lambda url, path: asked.append((url, path)) or b"<!DOCTYPE html>")
    out = tmp_path / "view.html"

    assert cli.main(["portable-diagram", "ARC@1.x.view", "--out", str(out), "--repo", str(tmp_path)]) == 0

    assert asked == [("http://backend", "/api/diagrams/ARC@1.x.view/portable")]
    assert out.read_bytes() == b"<!DOCTYPE html>"
    assert "ARC@1.x.view" in capsys.readouterr().out


def test_a_refusal_is_relayed_and_nothing_is_written(
    tmp_path: Path, served_repo: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    out = tmp_path / "missing.html"

    assert cli.main(["portable-diagram", "ARC@0.none.missing", "--out", str(out), "--repo", str(served_repo)]) == 1

    assert "not found" in capsys.readouterr().err
    assert not out.exists()


def test_without_the_serving_backend_nothing_is_asked(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv("ARCH_BACKEND_STATE_DIR", str(tmp_path / "state"))

    out = tmp_path / "v.html"
    assert cli.main(["portable-diagram", "ARC@1.x.view", "--out", str(out), "--repo", str(tmp_path)]) == 1

    assert "arch-backend" in capsys.readouterr().err
