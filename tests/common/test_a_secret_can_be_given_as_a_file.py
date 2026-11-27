"""A secret is given inline or as a file, and a named file that cannot be read is refused.

The file form is what keeps a container's secrets out of its environment (`docker inspect`,
`/proc/<pid>/environ`). A wrong path used to read as "no secret configured" for the git token, so a
mounted secret at the wrong place started a backend that then failed every sync.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from src.config.secret_files import (
    SecretFileUnreadable,
    read_secret_file,
    secret_file_variable,
    secret_from_environment,
)

NAME = "ARCH_TEST_SECRET"


@pytest.fixture(autouse=True)
def _clean(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(NAME, raising=False)
    monkeypatch.delenv(secret_file_variable(NAME), raising=False)


def test_the_file_variable_is_the_name_with_a_file_suffix() -> None:
    assert secret_file_variable(NAME) == f"{NAME}_FILE"


def test_neither_form_set_is_no_secret() -> None:
    assert secret_from_environment(NAME) is None


def test_the_file_form_is_read_and_stripped(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    secret = tmp_path / "secret"
    secret.write_text("s3cret\n", encoding="utf-8")
    monkeypatch.setenv(secret_file_variable(NAME), str(secret))

    assert secret_from_environment(NAME) == "s3cret"


def test_the_inline_form_wins_over_the_file(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    secret = tmp_path / "secret"
    secret.write_text("from-file", encoding="utf-8")
    monkeypatch.setenv(secret_file_variable(NAME), str(secret))
    monkeypatch.setenv(NAME, "inline")

    assert secret_from_environment(NAME) == "inline"


def test_a_named_file_that_does_not_exist_is_refused(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv(secret_file_variable(NAME), str(tmp_path / "absent"))

    with pytest.raises(SecretFileUnreadable, match=f"{NAME}_FILE="):
        secret_from_environment(NAME)


def test_an_empty_file_is_refused(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    secret = tmp_path / "secret"
    secret.write_text("\n", encoding="utf-8")
    monkeypatch.setenv(secret_file_variable(NAME), str(secret))

    with pytest.raises(SecretFileUnreadable, match="empty"):
        read_secret_file(secret_file_variable(NAME))
