"""The words a save says whose writes it carries in: counts, never paths (I-20 part two)."""

from __future__ import annotations

from src.application.write_journal import WriteRecord
from src.infrastructure.git.commit_trailers import with_trailers, work_trailers

_ADA_EDIT = WriteRecord("2026-11-29T10:00:00+00:00", "ada", "entities_update_entity", ("model/a.md",))
_WANDA_DELETE = WriteRecord(
    "2026-11-29T10:01:00+00:00", "wanda", "entities_delete_entity", ("projects/open/z.md",),
    maintained=("diagram-catalog/diagrams/closed/v.puml", "projects/closed/s.outgoing.md"),
)


class TestTheTrailers:
    def test_one_changed_by_per_account_and_one_maintained_for_per_record(self) -> None:
        second = WriteRecord("t", "ada", "diagrams_create_diagram", ("diagram-catalog/diagrams/closed/w.puml",))

        assert work_trailers([_ADA_EDIT, _WANDA_DELETE, second]) == [
            "Changed-by: ada — 2 writes",
            "Changed-by: wanda — 1 write",
            "Maintained-for: wanda (entities_delete_entity) — 2 files",
        ]

    def test_a_diagram_left_referring_is_counted_and_never_named(self) -> None:
        one = WriteRecord("t", "wanda", "entities_delete_entity", ("z.md",), ("v.puml",), kept=("DIA@1.x.y",))
        only = WriteRecord("t", "wanda", "entities_delete_entity", ("y.md",), kept=("DIA@2.x.y", "DIA@3.x.y"))

        lines = work_trailers([one, only])

        assert lines[1:] == [
            "Maintained-for: wanda (entities_delete_entity) — 1 file, 1 diagram left referring to it",
            "Maintained-for: wanda (entities_delete_entity) — 2 diagrams left referring to it",
        ]
        assert not any(name in line for line in lines for name in ("DIA@", ".md", ".puml"))

    def test_no_path_is_ever_said(self) -> None:
        said = "\n".join(work_trailers([_ADA_EDIT, _WANDA_DELETE]))

        assert not any(path in said for record in (_ADA_EDIT, _WANDA_DELETE) for path in record.paths)

    def test_the_block_opens_with_who_asked(self) -> None:
        message = with_trailers("Save\n", "ada", ["Changed-by: wanda — 1 write"])

        assert message == "Save\n\nRequested-by: ada\nChanged-by: wanda — 1 write"

    def test_a_commit_with_nothing_to_say_is_its_message(self) -> None:
        assert with_trailers("Save", None, []) == "Save"
        assert with_trailers("Save", None, ["Changed-by: ada — 1 write"]) == "Save\n\nChanged-by: ada — 1 write"
