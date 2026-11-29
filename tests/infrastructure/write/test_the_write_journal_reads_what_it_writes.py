"""The write journal's file: what is appended is what is read back, and a torn line is passed over.

The writer and the reader of `.arch-repo/write-journal.jsonl` are one module; this holds the pair to each
other over what a record may hold — every field, empty lists, text outside ASCII — not over what one write
happens to produce.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from src.application.access.acting import CommitAttribution, acting_as
from src.application.write_journal import WriteRecord, performing
from src.domain.identity.principal import Principal, PrincipalId, SessionCredential
from src.domain.repository.repo_layout import ARCH_REPO, RUNTIME_STATE, WRITE_JOURNAL
from src.infrastructure.write.write_journal_file import journal_published_write, keep_only, read_journal

_ZOE = Principal(PrincipalId("usr_zoe"), SessionCredential("ses_1"))
_AS_ZOE = CommitAttribution("Zoë Ångström", "zoe@example.org", 'zoë via token "léger"', "zoë")


def _journalled(root: Path, **written: tuple[str, ...]) -> list[WriteRecord]:
    with acting_as(_ZOE, _AS_ZOE), performing("entities_delete_entity"):
        journal_published_write(
            root, changed=written.get("changed", ()), maintained=written.get("maintained", ()),
            kept=written.get("kept", ()),
        )
    return read_journal(root)


@pytest.mark.parametrize(
    "written",
    [
        {"changed": ("projects/open/model/z.md",)},
        {"changed": ("a b/ü.md", "model/x.md"), "maintained": ("diagram-catalog/diagrams/c/v.puml",)},
        {"changed": ("model/x.md",), "kept": ("DIA@1.Ab.view", "DIA@2.Cd.other")},
        {"maintained": ("model/only-maintained.md",)},
    ],
)
def test_a_record_reads_back_as_it_was_written(tmp_path: Path, written: dict[str, tuple[str, ...]]) -> None:
    (record,) = _journalled(tmp_path, **written)

    assert (record.account, record.operation) == ("zoë", "entities_delete_entity")
    assert record.changed == tuple(sorted(written.get("changed", ())))
    assert record.maintained == tuple(sorted(written.get("maintained", ())))
    assert record.kept == tuple(sorted(written.get("kept", ())))
    keep_only(tmp_path, [record])
    assert read_journal(tmp_path) == [record], "and a rewrite reads back as the same"


def test_records_are_appended_in_the_order_written(tmp_path: Path) -> None:
    _journalled(tmp_path, changed=("one.md",))
    records = _journalled(tmp_path, changed=("two.md",))

    assert [record.changed for record in records] == [("one.md",), ("two.md",)]


def test_a_torn_or_foreign_line_is_passed_over(tmp_path: Path) -> None:
    (record,) = _journalled(tmp_path, changed=("one.md",))
    journal = tmp_path / ARCH_REPO / WRITE_JOURNAL
    journal.write_text(journal.read_text() + "42\n{\"account\": \"x\"}\n{\"at\": \"2026-11-", encoding="utf-8")

    assert read_journal(tmp_path) == [record]


def test_nothing_is_journalled_where_nobody_is_attributed(tmp_path: Path) -> None:
    """A single-user process: its commits name no account, and the journal records none."""
    journal_published_write(tmp_path, changed=("one.md",), maintained=(), kept=())

    assert not (tmp_path / ARCH_REPO / WRITE_JOURNAL).exists()


def test_an_empty_journal_is_removed(tmp_path: Path) -> None:
    _journalled(tmp_path, changed=("one.md",))

    keep_only(tmp_path, [])

    assert not (tmp_path / ARCH_REPO / WRITE_JOURNAL).exists()
    assert read_journal(tmp_path) == []


def test_the_journal_is_runtime_state_and_ignored(tmp_path: Path) -> None:
    _journalled(tmp_path, changed=("one.md",))

    assert f"{ARCH_REPO}/{WRITE_JOURNAL}" in RUNTIME_STATE
    assert WRITE_JOURNAL in (tmp_path / ARCH_REPO / ".gitignore").read_text().splitlines()
