"""A page states once what every row of it has alike (`response_shaping.hoist_common`)."""

from __future__ import annotations

from src.application.response_shaping import EVERY_ROW, hoist_common, hoisted_page_body, state_once
from src.domain.paging import Page
from tools.mcp._answers import rows_of


def test_a_field_identical_on_every_row_moves_to_the_page() -> None:
    rows = [{"id": "a", "source": "S", "version": "0.1.0"}, {"id": "b", "source": "S", "version": "0.2.0"}]

    common, slimmed = hoist_common(rows, keep=frozenset({"id"}))

    assert common == {"source": "S"}
    assert slimmed == [{"id": "a", "version": "0.1.0"}, {"id": "b", "version": "0.2.0"}]


def test_a_kept_field_stays_on_the_row_and_a_single_row_shares_nothing() -> None:
    rows = [{"id": "a", "source": "S"}, {"id": "b", "source": "S"}]

    assert hoist_common(rows, keep=frozenset({"id", "source"})) == ({}, rows)
    assert hoist_common(rows[:1]) == ({}, rows[:1])


def test_a_field_missing_from_one_row_is_not_common() -> None:
    assert hoist_common([{"id": "a", "x": 1}, {"id": "b"}])[0] == {}


def test_the_reader_puts_what_was_hoisted_back_on_each_row() -> None:
    """The writer and the reader of `every_row`, as a pair: hoisting then reading loses nothing."""
    rows = [{"artifact_id": "a", "record_type": "entity"}, {"artifact_id": "b", "record_type": "entity"}]
    body = hoisted_page_body(Page(tuple(rows), None, 2), rows, keep=frozenset({"artifact_id"}))

    assert EVERY_ROW in body
    assert rows_of(body) == rows


def test_a_message_every_finding_of_a_code_repeats_is_stated_once() -> None:
    """R.12 — a verifier's message is a template per code; a page stated it on every finding."""
    findings = [
        {"code": "E1", "message": "missing name", "location": "a"},
        {"code": "E1", "message": "missing name", "location": "b"},
        {"code": "W2", "message": "one of a kind", "location": "c"},
        {"code": "E3", "message": "x is wrong", "location": "d"},
        {"code": "E3", "message": "y is wrong", "location": "e"},
    ]

    table, slimmed = state_once(findings, key="code", field="message")

    assert table == {"E1": "missing name"}
    assert [("message" in finding) for finding in slimmed] == [False, False, True, True, True]
    assert [table.get(f["code"], f.get("message")) for f in slimmed] == [f["message"] for f in findings]
