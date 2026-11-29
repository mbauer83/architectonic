"""What a save carries of the write journal, and what it keeps (I-20 part two)."""

from __future__ import annotations

from src.application.write_journal import WriteRecord, carried_by, performed_operation, performing, still_pending

_ADA_EDIT = WriteRecord("2026-11-29T10:00:00+00:00", "ada", "entities_update_entity", ("model/a.md",))
_WANDA_DELETE = WriteRecord(
    "2026-11-29T10:01:00+00:00", "wanda", "entities_delete_entity", ("projects/open/z.md",),
    maintained=("diagram-catalog/diagrams/closed/v.puml", "projects/closed/s.outgoing.md"),
)
_ADA_DISCARDED = WriteRecord("2026-11-29T10:02:00+00:00", "ada", "entities_update_entity", ("model/b.md",))


class TestWhatACommitCarries:
    def test_a_record_is_carried_narrowed_to_what_is_committed(self) -> None:
        committed = {"projects/open/z.md", "diagram-catalog/diagrams/closed/v.puml"}

        (carried,) = carried_by([_WANDA_DELETE], committed)

        assert carried.changed == ("projects/open/z.md",)
        assert carried.maintained == ("diagram-catalog/diagrams/closed/v.puml",)

    def test_a_change_the_tree_no_longer_holds_is_not_carried(self) -> None:
        assert carried_by([_ADA_EDIT, _ADA_DISCARDED], {"model/a.md"}) == [_ADA_EDIT]

    def test_a_kept_diagram_is_carried_with_a_record_that_is(self) -> None:
        kept = WriteRecord("t", "wanda", "entities_delete_entity", ("projects/open/z.md",), kept=("DIA@1.x.y",))

        assert carried_by([kept], {"projects/open/z.md"})[0].kept == ("DIA@1.x.y",)
        assert carried_by([kept], {"model/other.md"}) == []


class TestWhatIsKeptAfterwards:
    def test_what_was_carried_is_consumed_and_what_is_gone_is_stale(self) -> None:
        assert still_pending([_ADA_EDIT, _ADA_DISCARDED], {"model/a.md"}, uncommitted=set()) == []

    def test_a_change_still_uncommitted_stays(self) -> None:
        assert still_pending([_ADA_EDIT, _ADA_DISCARDED], {"model/a.md"}, {"model/b.md"}) == [_ADA_DISCARDED]

    def test_a_record_partly_committed_is_consumed(self) -> None:
        assert still_pending([_WANDA_DELETE], {"projects/open/z.md"}, {"projects/closed/s.outgoing.md"}) == []


def test_the_operation_is_bound_for_the_unit_of_work_only() -> None:
    assert performed_operation() is None
    with performing("entities_delete_entity"):
        assert performed_operation() == "entities_delete_entity"
    assert performed_operation() is None
