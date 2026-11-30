"""The one `fields=` projector: a record narrowed to the keys a caller named, through its aliases."""

from __future__ import annotations

from src.application.response_shaping import omit_nulls, project, project_page, records_page, text_keys
from src.domain.paging import PageRequest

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


class TestRecordsPage:
    def test_newest_first_walks_every_record_once(self) -> None:
        records = [{"id": f"B{i:02d}", "at": f"2026-01-{i % 3 + 1:02d}"} for i in range(11)]
        seen: list[str] = []
        cursor: str | None = None
        while True:
            page = records_page(records, PageRequest(4, cursor), by=("at", "id"), direction="descending")
            seen.extend(str(record["id"]) for record in page["items"])  # type: ignore[attr-defined]
            cursor = page["next_cursor"]  # type: ignore[assignment]
            if cursor is None:
                break

        assert sorted(seen) == sorted(str(r["id"]) for r in records) and len(seen) == 11
        assert seen[0] in {"B02", "B05", "B08"}  # a newest one first

    def test_a_whole_number_is_ordered_as_a_number(self) -> None:
        page = records_page([{"revision": 10}, {"revision": 9}], PageRequest(), by=("revision",))

        assert [record["revision"] for record in page["items"]] == [9, 10]  # type: ignore[attr-defined]


class TestTextKeys:
    def test_one_sentence_per_family_is_keyed_by_the_family_and_the_rest_are_numbered(self) -> None:
        keys = text_keys([("E1", "a"), ("E1", "a"), ("E1", "b"), ("W2", "c")])

        assert keys == {("E1", "a"): "E1", ("E1", "b"): "E1.2", ("W2", "c"): "W2"}


class TestOmitNulls:
    def test_nulls_go_at_every_depth_and_list_positions_stay(self) -> None:
        assert omit_nulls({"a": None, "b": {"c": None, "d": [None, {"e": None}]}}) == {"b": {"d": [None, {}]}}


class TestAPageIsProjectedRowByRow:
    _BODY = {
        "items": [{"node_id": "N-1", "name": "Pump", "tlp": "TLP:GREEN"}, {"node_id": "N-2", "name": "Valve"}],
        "next_cursor": None,
        "total": 2,
        "messages": {"E1": "a sentence"},
    }

    def test_each_row_keeps_what_was_named_and_the_envelope_is_untouched(self) -> None:
        projected = project_page(self._BODY, ["name", "node_id"])

        assert projected["items"] == [{"name": "Pump", "node_id": "N-1"}, {"name": "Valve", "node_id": "N-2"}]
        assert {key: projected[key] for key in ("next_cursor", "total", "messages")} == {
            "next_cursor": None, "total": 2, "messages": {"E1": "a sentence"},
        }

    def test_rows_under_another_key_are_projected_where_named(self) -> None:
        projected = project_page({"rows": [{"a": 1, "b": 2}], "total": 1}, ["b"], rows="rows")

        assert projected == {"rows": [{"b": 2}], "total": 1}

    def test_no_fields_and_no_rows_leave_the_body_as_it_is(self) -> None:
        assert project_page(self._BODY, None) == self._BODY
        assert project_page({"error": "locked"}, ["name"]) == {"error": "locked"}
