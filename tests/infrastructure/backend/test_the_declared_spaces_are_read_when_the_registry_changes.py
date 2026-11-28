"""The access runtime asks which spaces the engagement declares with every scope mask, so the answer is
read from the group registry only when that file has changed — and is never an answer from before a change."""

from __future__ import annotations

import os
from pathlib import Path

from src.application import group_registry
from src.infrastructure.backend._access_startup import _declared_spaces_of

_ONE = "spaces:\n- slug: payments\n  id: SPC@1.a\n  name: Payments\n"
_TWO = _ONE + "- slug: platform\n  id: SPC@1.b\n  name: Platform\n"


def _registry(root: Path, content: str, *, at: int) -> None:
    path = root / ".arch-repo" / "groups.yaml"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    os.utime(path, ns=(at, at))


def test_a_repository_without_a_registry_declares_none(tmp_path: Path) -> None:
    assert _declared_spaces_of(tmp_path)() == frozenset()


def test_a_changed_registry_is_read_again(tmp_path: Path) -> None:
    _registry(tmp_path, _ONE, at=1_000_000_000)
    declared = _declared_spaces_of(tmp_path)
    first = declared()

    _registry(tmp_path, _TWO, at=2_000_000_000)

    assert (first, declared()) == (frozenset({"payments"}), frozenset({"payments", "platform"}))


def test_an_unchanged_registry_is_not_parsed_again(tmp_path: Path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    _registry(tmp_path, _ONE, at=1_000_000_000)
    declared = _declared_spaces_of(tmp_path)
    declared()
    parsed = []
    original = group_registry.load_group_registry
    monkeypatch.setattr(
        "src.infrastructure.backend._access_startup.load_group_registry",
        lambda root: parsed.append(root) or original(root),
    )

    assert declared() == frozenset({"payments"})
    assert parsed == []


def test_a_registry_that_is_removed_declares_none_again(tmp_path: Path) -> None:
    _registry(tmp_path, _ONE, at=1_000_000_000)
    declared = _declared_spaces_of(tmp_path)
    declared()

    (tmp_path / ".arch-repo" / "groups.yaml").unlink()

    assert declared() == frozenset()
