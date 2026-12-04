"""A reference from an assurance node to an architecture element can be removed, and moved to another element.

Old behaviour: a reference left the store only with its node. An element merged into another and then
deleted kept its references for good, each one reported as dangling by every later verification, because
the only follower of the architecture respells an id whose stem is unchanged and a merge gives the
references a different element.

Proved in every backend: the removal is on the port, so all four adapters owe it the same behaviour, and
the two use cases are driven over each of them rather than over a double that would agree with whatever
the use case assumed.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from src.application.access.clearance import AssuranceReach
from src.application.assurance import arch_reference_changes as changes
from src.application.assurance import mutations
from src.application.assurance.reader_reach import reaching_with
from src.domain.assurance.classification import TLP_AMBER, TLP_RED
from tests.support.assurance_backends import ASSURANCE_BACKENDS, BACKEND_NAMES

_REPLACED = "APP@1712870400.abc123"
_REPLACED_SLUGGED = "APP@1712870400.abc123.the-bridge-it-was"
_SURVIVOR = "APP@1712870401.def456"
_OTHER = "APP@1712870402.zzz999"
_ABSENT = "APP@1712870403.qqq000"


class _Archive:
    def __init__(self) -> None:
        self.entries: list[dict[str, Any]] = []

    def append(
        self, operation: str, *, node_id: str | None = None, payload: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        entry = {"operation": operation, "node_id": node_id, "payload": payload}
        self.entries.append(entry)
        return entry


class _Model:
    """The architecture model the target is looked up in: the survivor and one other element."""

    def get_entity(self, artifact_id: str) -> Any:
        known = {_SURVIVOR, _OTHER}
        return SimpleNamespace(artifact_type="application-component", extra={}) if artifact_id in known else None


#: A store nobody unlocked: the one question a use case asks of it before anything else.
_LOCKED: Any = SimpleNamespace(is_unlocked=lambda: False)


@pytest.fixture(params=BACKEND_NAMES, ids=BACKEND_NAMES)
def store(request: pytest.FixtureRequest, tmp_path: Path) -> Iterator[Any]:
    yield from ASSURANCE_BACKENDS[request.param](tmp_path)


def _node(store: Any, name: str = "Bridge", **fields: Any) -> str:
    return str(store.create_node("control-structure-node", name, **{"tlp": "TLP:GREEN", **fields}))


def _refs(store: Any) -> set[tuple[str, str, str]]:
    return {
        (str(ref["assurance_node_id"]), str(ref["arch_artifact_id"]), str(ref["ref_type"]))
        for ref in store.list_arch_refs()
    }


def _retarget(store: Any, archive: _Archive, *, dry_run: bool = False, **overrides: Any) -> Any:
    arguments: dict[str, Any] = {
        "from_arch_artifact_id": _REPLACED, "to_arch_artifact_id": _SURVIVOR, "dry_run": dry_run,
        "elements": _Model(), **overrides,
    }
    return changes.retarget_arch_refs(store, archive, **arguments)


class TestEveryBackendRemovesOneReference:
    def test_the_named_reference_goes_and_its_neighbours_stay(self, store: Any) -> None:
        node, other = _node(store), _node(store, "Other")
        store.register_arch_ref(node, _REPLACED, "binds-to")
        store.register_arch_ref(node, _REPLACED, "evidenced-by-artifact")
        store.register_arch_ref(node, _OTHER, "binds-to")
        store.register_arch_ref(other, _REPLACED, "binds-to")

        store.remove_arch_ref(node, _REPLACED, "binds-to")

        assert _refs(store) == {
            (node, _REPLACED, "evidenced-by-artifact"), (node, _OTHER, "binds-to"), (other, _REPLACED, "binds-to"),
        }

    def test_removing_a_reference_that_is_not_there_changes_nothing(self, store: Any) -> None:
        node = _node(store)
        store.register_arch_ref(node, _OTHER, "binds-to")

        store.remove_arch_ref(node, _REPLACED, "binds-to")

        assert _refs(store) == {(node, _OTHER, "binds-to")}

    def test_deleting_a_node_still_takes_its_references(self, store: Any) -> None:
        node, other = _node(store), _node(store, "Other")
        store.register_arch_ref(node, _REPLACED, "binds-to")
        store.register_arch_ref(other, _REPLACED, "binds-to")

        store.delete_node(node)

        assert _refs(store) == {(other, _REPLACED, "binds-to")}


class TestRemovingAReference:
    def test_it_is_removed_and_recorded(self, store: Any) -> None:
        node, archive = _node(store), _Archive()
        store.register_arch_ref(node, _REPLACED, "binds-to")

        result = changes.remove_arch_ref(
            store, archive, assurance_node_id=node, arch_artifact_id=_REPLACED, ref_type="binds-to",
        )

        assert isinstance(result, mutations.MutationOk)
        assert result.payload == {
            "assurance_node_id": node, "arch_artifact_id": _REPLACED, "ref_type": "binds-to", "status": "removed",
        }
        assert _refs(store) == set()
        assert archive.entries == [{
            "operation": "REMOVE_ARCH_REF", "node_id": node,
            "payload": {"arch_artifact_id": _REPLACED, "ref_type": "binds-to"},
        }]

    def test_either_spelling_of_the_id_names_the_stored_reference(self, store: Any) -> None:
        """A reference stored before ids were keyed by their stem holds the slug; the caller holds either."""
        node, archive = _node(store), _Archive()
        store.register_arch_ref(node, _REPLACED_SLUGGED, "binds-to")

        result = changes.remove_arch_ref(
            store, archive, assurance_node_id=node, arch_artifact_id=_REPLACED, ref_type="binds-to",
        )

        assert isinstance(result, mutations.MutationOk)
        assert result.payload["arch_artifact_id"] == _REPLACED_SLUGGED
        assert _refs(store) == set()

    @pytest.mark.parametrize(("artifact", "ref_type"), [(_OTHER, "binds-to"), (_REPLACED, "refines-requirement")])
    def test_a_reference_the_node_does_not_hold_is_not_found(self, store: Any, artifact: str, ref_type: str) -> None:
        node, archive = _node(store), _Archive()
        store.register_arch_ref(node, _REPLACED, "binds-to")

        result = changes.remove_arch_ref(
            store, archive, assurance_node_id=node, arch_artifact_id=artifact, ref_type=ref_type,
        )

        assert isinstance(result, mutations.MutationNotFound)
        assert _refs(store) == {(node, _REPLACED, "binds-to")}
        assert archive.entries == []

    def test_a_node_that_does_not_exist_is_not_found(self, store: Any) -> None:
        result = changes.remove_arch_ref(
            store, _Archive(), assurance_node_id="CSN@none", arch_artifact_id=_REPLACED, ref_type="binds-to",
        )

        assert isinstance(result, mutations.MutationNotFound)

    def test_a_node_above_the_writers_clearance_is_not_found(self, store: Any) -> None:
        node, archive = _node(store, tlp=TLP_RED), _Archive()
        store.register_arch_ref(node, _REPLACED, "binds-to")

        with reaching_with(lambda: AssuranceReach(ceiling=TLP_AMBER, clearance=TLP_AMBER)):
            result = changes.remove_arch_ref(
                store, archive, assurance_node_id=node, arch_artifact_id=_REPLACED, ref_type="binds-to",
            )

        assert isinstance(result, mutations.MutationNotFound)
        assert _refs(store) == {(node, _REPLACED, "binds-to")}
        assert archive.entries == []

    def test_a_locked_store_answers_locked(self) -> None:
        result = changes.remove_arch_ref(
            _LOCKED, _Archive(), assurance_node_id="CSN@1", arch_artifact_id=_REPLACED, ref_type="binds-to",
        )

        assert isinstance(result, mutations.MutationLocked)


class TestRetargetingReferences:
    def test_every_reference_to_the_replaced_element_names_the_survivor(self, store: Any) -> None:
        bridge, failure, bystander = _node(store), _node(store, "Failure"), _node(store, "Bystander")
        store.register_arch_ref(bridge, _REPLACED, "binds-to")
        store.register_arch_ref(failure, _REPLACED_SLUGGED, "binds-to")
        store.register_arch_ref(bystander, _OTHER, "binds-to")

        result = _retarget(store, _Archive())

        assert isinstance(result, mutations.MutationOk)
        assert _refs(store) == {
            (bridge, _SURVIVOR, "binds-to"), (failure, _SURVIVOR, "binds-to"), (bystander, _OTHER, "binds-to"),
        }
        assert result.payload["moved_count"] == 2
        assert {(m["assurance_node_id"], m["outcome"]) for m in result.payload["moved"]} == {
            (bridge, changes.MOVED), (failure, changes.MOVED),
        }
        assert result.payload["visibility_limited"] is False

    def test_a_reference_the_node_already_holds_to_the_survivor_is_not_duplicated(self, store: Any) -> None:
        node, archive = _node(store), _Archive()
        store.register_arch_ref(node, _REPLACED, "binds-to")
        store.register_arch_ref(node, _SURVIVOR, "binds-to")
        store.register_arch_ref(node, _REPLACED, "evidenced-by-artifact")

        result = _retarget(store, archive)

        assert isinstance(result, mutations.MutationOk)
        assert _refs(store) == {(node, _SURVIVOR, "binds-to"), (node, _SURVIVOR, "evidenced-by-artifact")}
        assert {(m["ref_type"], m["outcome"]) for m in result.payload["moved"]} == {
            ("binds-to", changes.ALREADY_HELD), ("evidenced-by-artifact", changes.MOVED),
        }
        # Only the reference that was not held yet is registered; both replaced ones are removed.
        assert [e["operation"] for e in archive.entries].count("ADD_ARCH_REF") == 1
        assert [e["operation"] for e in archive.entries].count("REMOVE_ARCH_REF") == 2

    def test_the_history_records_the_registration_and_the_removal_with_both_elements(self, store: Any) -> None:
        node, archive = _node(store), _Archive()
        store.register_arch_ref(node, _REPLACED, "binds-to")

        _retarget(store, archive)

        assert archive.entries == [
            {"operation": "ADD_ARCH_REF", "node_id": node, "payload": {
                "arch_artifact_id": _SURVIVOR, "ref_type": "binds-to", "retargeted_from": _REPLACED,
            }},
            {"operation": "REMOVE_ARCH_REF", "node_id": node, "payload": {
                "arch_artifact_id": _REPLACED, "ref_type": "binds-to", "retargeted_to": _SURVIVOR,
            }},
        ]

    def test_a_dry_run_lists_what_would_move_and_changes_nothing(self, store: Any) -> None:
        node, archive = _node(store), _Archive()
        store.register_arch_ref(node, _REPLACED, "binds-to")

        result = _retarget(store, archive, dry_run=True)

        assert isinstance(result, mutations.MutationOk)
        assert result.payload["dry_run"] is True
        assert result.payload["moved"] == [
            {"assurance_node_id": node, "ref_type": "binds-to", "outcome": changes.MOVED},
        ]
        assert _refs(store) == {(node, _REPLACED, "binds-to")}
        assert archive.entries == []

    def test_the_replaced_element_need_not_exist_but_the_survivor_must(self, store: Any) -> None:
        node, archive = _node(store), _Archive()
        store.register_arch_ref(node, _REPLACED, "binds-to")

        result = _retarget(store, archive, to_arch_artifact_id=_ABSENT)

        assert isinstance(result, mutations.MutationRejected)
        assert result.field == "to_arch_artifact_id"
        assert _refs(store) == {(node, _REPLACED, "binds-to")}
        assert archive.entries == []

    def test_without_a_model_to_look_the_survivor_up_in_nothing_moves(self, store: Any) -> None:
        node = _node(store)
        store.register_arch_ref(node, _REPLACED, "binds-to")

        result = _retarget(store, _Archive(), elements=None)

        assert isinstance(result, mutations.MutationRejected)
        assert _refs(store) == {(node, _REPLACED, "binds-to")}

    def test_moving_references_to_the_element_they_name_is_refused(self, store: Any) -> None:
        result = _retarget(store, _Archive(), from_arch_artifact_id=f"{_SURVIVOR}.some-slug")

        assert isinstance(result, mutations.MutationRejected)

    def test_a_reference_above_the_writers_clearance_stays_and_is_not_named(self, store: Any) -> None:
        seen, unseen, archive = _node(store), _node(store, "Withheld", tlp=TLP_RED), _Archive()
        store.register_arch_ref(seen, _REPLACED, "binds-to")
        store.register_arch_ref(unseen, _REPLACED, "binds-to")

        with reaching_with(lambda: AssuranceReach(ceiling=TLP_AMBER, clearance=TLP_AMBER)):
            result = _retarget(store, archive)

        assert isinstance(result, mutations.MutationOk)
        assert _refs(store) == {(seen, _SURVIVOR, "binds-to"), (unseen, _REPLACED, "binds-to")}
        assert result.payload["visibility_limited"] is True
        assert result.payload["moved_count"] == 1
        assert unseen not in repr(result.payload)
        assert unseen not in repr(archive.entries)

    def test_a_reference_of_an_engagement_the_writer_does_not_read_is_left_and_not_hinted_at(
        self, store: Any,
    ) -> None:
        own = _node(store, engagement="ENG-A")
        elsewhere = _node(store, "Elsewhere", engagement="ENG-B")
        store.register_arch_ref(own, _REPLACED, "binds-to")
        store.register_arch_ref(elsewhere, _REPLACED, "binds-to")
        reach = AssuranceReach(
            ceiling=TLP_RED, clearance=TLP_RED, engagement="ENG-A", engagements=frozenset({"ENG-A"}),
            everywhere=False,
        )

        with reaching_with(lambda: reach):
            result = _retarget(store, _Archive())

        assert isinstance(result, mutations.MutationOk)
        assert _refs(store) == {(own, _SURVIVOR, "binds-to"), (elsewhere, _REPLACED, "binds-to")}
        assert result.payload["visibility_limited"] is False
        assert elsewhere not in repr(result.payload)

    def test_a_locked_store_answers_locked(self) -> None:
        assert isinstance(_retarget(_LOCKED, _Archive()), mutations.MutationLocked)
