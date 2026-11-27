"""The one `fields=` projector: a record narrowed to the keys a caller named, through its aliases."""

from __future__ import annotations

from src.application.response_shaping import project

_RECORD = {"artifact_id": "APP@1.a", "name": "A", "path": "/abs/a.md"}


def test_no_fields_is_the_whole_record() -> None:
    assert project(_RECORD, None) == _RECORD
    assert project(_RECORD, []) == _RECORD


def test_the_named_keys_in_the_order_they_were_named() -> None:
    assert list(project(_RECORD, ["name", "artifact_id"])) == ["name", "artifact_id"]


def test_a_key_the_record_lacks_is_left_out() -> None:
    assert project(_RECORD, ["name", "absent"]) == {"name": "A"}


def test_an_alias_resolves_to_the_key_it_names() -> None:
    assert project(_RECORD, ["id"], aliases={"id": "artifact_id"}) == {"artifact_id": "APP@1.a"}


def test_a_key_named_twice_is_answered_once() -> None:
    assert project(_RECORD, ["id", "artifact_id"], aliases={"id": "artifact_id"}) == {"artifact_id": "APP@1.a"}


def test_the_record_is_not_changed() -> None:
    record = dict(_RECORD)
    project(record, ["name"])
    assert record == _RECORD
