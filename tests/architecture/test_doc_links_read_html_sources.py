"""The documentation link checker reads an HTML element's `src` and `srcset` as it reads a Markdown link.

The README shows the product's mark in a `<picture>` that switches between a light and a dark figure. The checker
read Markdown links and `media:` comments only, so both figures read as orphans in `docs/media` and a broken
`srcset` would have passed unseen.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path
from types import ModuleType

import pytest

_CHECKER = Path(__file__).resolve().parents[2] / "tools" / "docs" / "check_doc_links.py"


def _checker(root: Path, monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    spec = importlib.util.spec_from_file_location("check_doc_links_under_test", _CHECKER)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setattr(module, "REPO_ROOT", root)
    return module


def test_a_picture_s_sources_are_references(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    media = tmp_path / "media"
    media.mkdir()
    (media / "light.svg").write_text("<svg/>", encoding="utf-8")
    (media / "dark.svg").write_text("<svg/>", encoding="utf-8")
    page = tmp_path / "README.md"
    page.write_text(
        '<picture>\n  <source media="(prefers-color-scheme: dark)" srcset="media/dark.svg">\n'
        '  <img src="media/light.svg" alt="" width="96">\n</picture>\n',
        encoding="utf-8",
    )
    referenced: set[Path] = set()

    errors = _checker(tmp_path, monkeypatch)._check_file(page, {}, referenced)

    assert errors == []
    assert referenced == {(media / "light.svg").resolve(), (media / "dark.svg").resolve()}


def test_a_srcset_naming_no_file_is_a_broken_link(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    page = tmp_path / "README.md"
    page.write_text('<img src="https://example.org/a.png" srcset="media/gone.svg 1x, media/gone@2x.svg 2x">\n',
                    encoding="utf-8")

    errors = _checker(tmp_path, monkeypatch)._check_file(page, {}, set())

    assert errors == ["README.md: broken link -> media/gone.svg", "README.md: broken link -> media/gone@2x.svg"]
