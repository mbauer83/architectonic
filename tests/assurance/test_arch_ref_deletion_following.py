"""Deleting an architecture entity says which assurance references it leaves dangling.

Old behaviour: the deletion knew nothing of the confidential tier, so an element merged into another and
deleted left its assurance references behind without a word, and the next verification found them.

The write path must not reach into the confidential tier, so it asks and a registered follower answers,
as for a rename (`test_arch_ref_rename_following`). The follower reports and changes nothing: the
references stay, the deletion is not refused, and what the deleting principal may not see is neither
named nor counted. A locked or unconfigured store answers nothing.

Every store here is a scratch store under the test's own directory.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from src.application.access.clearance import AssuranceReach
from src.application.assurance.reader_reach import reaching_with
from src.application.deletion_followers import (
    EntityDeletion,
    collect_follower_notes,
    register_deletion_follower,
    registered_deletion_followers,
)
from src.domain.assurance.classification import TLP_AMBER, TLP_GREEN, TLP_RED

_DELETED = "APP@1712870400.abc123.the-bridge-being-deleted"
_DELETED_KEY = "APP@1712870400.abc123"
_OTHER = "APP@1712870402.zzz999"


class TestTheQuestion:
    """Driven through `collect_follower_notes`, which takes its followers: the registry is process-local
    and only the composition root writes it, so a stand-in registered here could not be taken back."""

    _DELETION = EntityDeletion(artifact_id=_DELETED)

    def test_a_follower_is_asked_and_its_note_is_returned(self) -> None:
        asked: list[EntityDeletion] = []

        def follower(deletion: EntityDeletion) -> tuple[str, ...]:
            asked.append(deletion)
            return ("holds two references",)

        notes = collect_follower_notes([follower], self._DELETION)

        assert [d.artifact_id for d in asked] == [_DELETED]
        assert notes == ("holds two references",)

    def test_a_failing_follower_does_not_fail_the_deletion_and_is_not_silent(self) -> None:
        def broken(_deletion: EntityDeletion) -> tuple[str, ...]:
            raise RuntimeError("store went away")

        def working(_deletion: EntityDeletion) -> tuple[str, ...]:
            return ("holds two references",)

        notes = collect_follower_notes([broken, working], self._DELETION)

        assert any("store went away" in note for note in notes)
        assert "holds two references" in notes


class TestRegistration:
    def test_importing_the_assurance_follower_registers_it_once(self) -> None:
        from src.infrastructure.assurance.arch_ref_deletion_follower import report_assurance_references

        assert report_assurance_references in registered_deletion_followers()
        before = registered_deletion_followers()
        register_deletion_follower(report_assurance_references)

        assert registered_deletion_followers() == before


@pytest.fixture()
def store(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Any]:
    pytest.importorskip("sqlcipher3", reason="sqlcipher3 not installed")
    from tests.support.assurance_store_template import serving_the_store_at

    with serving_the_store_at(tmp_path / "assurance" / "store.db", monkeypatch) as opened:
        yield opened


def _report(artifact_id: str = _DELETED) -> tuple[str, ...]:
    from src.infrastructure.assurance.arch_ref_deletion_follower import report_assurance_references

    return report_assurance_references(EntityDeletion(artifact_id=artifact_id))


def _bound(store: Any, name: str, *, to: str = _DELETED_KEY, tlp: str = TLP_GREEN) -> str:
    node = str(store.create_node("control-structure-node", name, tlp=tlp))
    store.register_arch_ref(node, to, "binds-to")
    return node


class TestTheAssuranceFollower:
    def test_it_names_the_nodes_that_reference_the_entity_and_says_what_to_do(self, store: Any) -> None:
        bridge, failure = _bound(store, "Bridge"), _bound(store, "Failure")
        bystander = _bound(store, "Bystander", to=_OTHER)

        (note,) = _report()

        assert note.startswith("2 assurance nodes reference this entity")
        assert bridge in note and failure in note
        assert bystander not in note
        assert "Re-target" in note and "remove" in note

    def test_a_reference_stored_under_the_slugged_id_is_the_same_element(self, store: Any) -> None:
        node = _bound(store, "Bridge", to=_DELETED)

        (note,) = _report(_DELETED_KEY)

        assert note.startswith("1 assurance node ")
        assert node in note

    def test_it_changes_nothing(self, store: Any) -> None:
        _bound(store, "Bridge")
        before = store.list_arch_refs()

        _report()

        assert store.list_arch_refs() == before

    def test_a_node_the_principal_may_not_see_is_neither_named_nor_counted(self, store: Any) -> None:
        seen = _bound(store, "Bridge")
        withheld = _bound(store, "Withheld", tlp=TLP_RED)

        with reaching_with(lambda: AssuranceReach(ceiling=TLP_AMBER, clearance=TLP_AMBER)):
            (note,) = _report()

        assert note.startswith("1 assurance node ")
        assert seen in note
        assert withheld not in note

    def test_a_principal_cleared_for_nothing_is_told_nothing(self, store: Any) -> None:
        _bound(store, "Bridge")

        with reaching_with(lambda: AssuranceReach(ceiling=None, clearance=None)):
            assert _report() == ()

    def test_an_entity_nothing_references_yields_no_note(self, store: Any) -> None:
        _bound(store, "Bystander", to=_OTHER)

        assert _report() == ()

    def test_a_locked_store_yields_no_note(self, store: Any) -> None:
        _bound(store, "Bridge")
        store.lock()

        assert _report() == ()


def test_without_a_confidential_store_the_follower_is_silent(monkeypatch: pytest.MonkeyPatch) -> None:
    from src.infrastructure.mcp.assurance_mcp.context import AssuranceContext

    def unconfigured(_self: object) -> Any:
        raise RuntimeError("no confidential tier configured")

    monkeypatch.setattr(AssuranceContext, "_bundle", unconfigured)

    assert _report() == ()
