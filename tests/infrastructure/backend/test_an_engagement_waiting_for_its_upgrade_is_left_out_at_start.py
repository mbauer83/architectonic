"""At start, an attached engagement that waits for its upgrade and cannot be opened is left out with a
warning, and the others are served; any other repository that cannot be opened stops the start.
[owner 2026-11-30 (4)]"""

from __future__ import annotations

import logging
from argparse import Namespace
from pathlib import Path

import pytest

from src.infrastructure.backend import engagement_attachments
from src.infrastructure.backend._not_servable import RepositoryNotServable
from src.infrastructure.backend.engagement_attachments import opened_at_start

_ARGS = Namespace(admin_mode=False, read_only=False)


@pytest.fixture
def too_old(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Every repository opens, except the one under `too_old`."""
    old = tmp_path / "old"

    def opening(root: Path, _enterprise: Path | None, _args: Namespace) -> str:
        if root == old:
            raise RepositoryNotServable("group registry error: unknown meta_ontology 'archimate-next'")
        return f"repository of {root.name}"

    monkeypatch.setattr(engagement_attachments, "initialise_repo", opening)
    monkeypatch.setattr(engagement_attachments, "validate_served_repository", lambda _repo: None)
    return old


def test_one_waiting_for_its_upgrade_is_left_out_with_a_warning_and_the_others_are_served(
    tmp_path: Path, too_old: Path, caplog: pytest.LogCaptureFixture,
) -> None:
    started, attached = tmp_path / "start", tmp_path / "fine"

    with caplog.at_level(logging.WARNING):
        opened = opened_at_start(
            {"ENG-A": started}, [("ENG-OLD", too_old, True), ("ENG-B", attached, False)], None, _ARGS,
        )

    assert [(name, read_only) for name, _repo, _root, read_only in opened] == [("ENG-A", False), ("ENG-B", False)]
    assert any("ENG-OLD" in record.getMessage() and "upgrade" in record.getMessage() for record in caplog.records)


def test_one_the_start_configuration_names_that_cannot_be_opened_stops_the_start(
    tmp_path: Path, too_old: Path,
) -> None:
    with pytest.raises(RepositoryNotServable, match="ENG-A"):
        opened_at_start({"ENG-A": too_old}, [], None, _ARGS)


def test_an_attached_writable_one_that_cannot_be_opened_stops_the_start(tmp_path: Path, too_old: Path) -> None:
    with pytest.raises(RepositoryNotServable, match="ENG-X"):
        opened_at_start({"ENG-A": tmp_path / "start"}, [("ENG-X", too_old, False)], None, _ARGS)
