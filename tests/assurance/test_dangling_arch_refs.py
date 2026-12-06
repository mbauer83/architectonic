"""Assurance references into the architecture model that no longer resolve.

An assurance node cites an architecture artifact id. The architecture model evolves
independently, so the cited entity can be renamed away or deleted while the analysis that
depends on it stays silent — the analysis still reads as complete, and the reference it
rests on points at nothing. Surfacing that is the point; the risk is reporting it wrongly.

Losses this guards: an analyst trusts an analysis whose foundation has gone (a dangling
reference reported as sound), and an analyst chases a phantom because a present entity was
reported missing. The first is the severe one — it is invisible in every other surface.

Behaviour that must hold, and why:

- **Never writes.** This is called from `assurance_verify`, a read tool. The previous
  version stamped `resolved_at` on the confidential store, which is what kept it from ever
  having a caller. A read that mutates a gated store is not a read.
- **Locked is not clean.** A store nobody can open has an unknown number of dangling
  references, not zero. Collapsing the two would report an unreadable store as being in
  good order.
- **Missing means missing.** Only a lookup that returns nothing counts as dangling.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

from src.infrastructure.assurance.arch_ref_resolver import architecture_reference_report, dangling_arch_refs


class _Store:
    """A confidential store stub that records any attempt to write to it."""

    def __init__(self, refs: list[dict[str, Any]], *, unlocked: bool = True) -> None:
        self._refs = refs
        self._unlocked = unlocked
        self.writes: list[tuple[str, str, str]] = []

    def is_unlocked(self) -> bool:
        return self._unlocked

    def list_arch_refs(self) -> list[dict[str, Any]]:
        return list(self._refs)

    def mark_arch_ref_resolved(self, node_id: str, arch_id: str, ref_type: str) -> None:
        self.writes.append((node_id, arch_id, ref_type))


class _Lookup:
    def __init__(self, present: set[str]) -> None:
        self._present = present
        self.queried: list[str] = []

    def get_entity(self, artifact_id: str) -> object | None:
        self.queried.append(artifact_id)
        # An ordinary element: the check also asks whether a record is a promoted element's proxy.
        present = artifact_id in self._present
        return SimpleNamespace(artifact_type="application-component", extra={}) if present else None


#: Every node the references below name, as a reader who may see them all.
_SEEN = frozenset({"HAZ@1", "HAZ@2", "HAZ@3", "UCA@2"})


def _ref(node: str, arch: str, kind: str = "analyses") -> dict[str, Any]:
    return {"assurance_node_id": node, "arch_artifact_id": arch, "ref_type": kind}


class TestItNeverWrites:
    def test_a_resolvable_reference_is_not_stamped(self) -> None:
        """The whole reason this is callable from a read tool."""
        store = _Store([_ref("HAZ@1", "APP@present")])
        dangling_arch_refs(store, _Lookup({"APP@present"}), visible_node_ids=_SEEN)
        assert store.writes == [], "a read surface must not write to the confidential store"

    def test_a_dangling_reference_is_not_stamped_either(self) -> None:
        store = _Store([_ref("HAZ@1", "APP@gone")])
        dangling_arch_refs(store, _Lookup(set()), visible_node_ids=_SEEN)
        assert store.writes == []


class TestLockedIsNotClean:
    def test_a_locked_store_reports_locked_rather_than_zero_dangling(self) -> None:
        store = _Store([_ref("HAZ@1", "APP@gone")], unlocked=False)
        lookup = _Lookup(set())

        out = dangling_arch_refs(store, lookup, visible_node_ids=_SEEN)

        assert out["store"] == "locked"
        assert out["dangling_refs"] == []
        assert lookup.queried == [], "a locked store must not be read from at all"

    def test_an_unlocked_store_says_so(self) -> None:
        out = dangling_arch_refs(_Store([]), _Lookup(set()), visible_node_ids=_SEEN)
        assert out["store"] == "unlocked"


class TestWhatCountsAsDangling:
    def test_a_missing_entity_is_reported_with_its_reference_intact(self) -> None:
        ref = _ref("HAZ@1", "APP@gone", "analyses")
        out = dangling_arch_refs(_Store([ref]), _Lookup(set()), visible_node_ids=_SEEN)
        assert out["dangling"] == 1
        assert out["dangling_refs"] == [ref], "the caller needs which node cited what, not just a count"

    def test_a_present_entity_is_not_reported(self) -> None:
        out = dangling_arch_refs(
            _Store([_ref("HAZ@1", "APP@here")]), _Lookup({"APP@here"}), visible_node_ids=_SEEN,
        )
        assert out["dangling"] == 0 and out["dangling_refs"] == []

    def test_a_mixed_set_reports_only_the_missing_ones(self) -> None:
        refs = [_ref("HAZ@1", "APP@here"), _ref("HAZ@2", "APP@gone"), _ref("HAZ@3", "APP@also-gone")]
        out = dangling_arch_refs(_Store(refs), _Lookup({"APP@here"}), visible_node_ids=_SEEN)
        assert out["checked"] == 3
        assert out["dangling"] == 2
        assert [r["arch_artifact_id"] for r in out["dangling_refs"]] == ["APP@gone", "APP@also-gone"]

    def test_every_reference_is_checked_not_just_the_first(self) -> None:
        refs = [_ref("HAZ@1", "APP@a"), _ref("HAZ@2", "APP@b"), _ref("HAZ@3", "APP@c")]
        lookup = _Lookup({"APP@a", "APP@b", "APP@c"})
        dangling_arch_refs(_Store(refs), lookup, visible_node_ids=_SEEN)
        assert lookup.queried == ["APP@a", "APP@b", "APP@c"]

    def test_the_same_entity_cited_twice_is_reported_twice(self) -> None:
        """Two analyses resting on one deleted entity are two findings — deduplicating
        would hide that the second analysis is affected at all."""
        refs = [_ref("HAZ@1", "APP@gone"), _ref("UCA@2", "APP@gone")]
        out = dangling_arch_refs(_Store(refs), _Lookup(set()), visible_node_ids=_SEEN)
        assert out["dangling"] == 2

    def test_an_empty_store_is_reported_as_checked_nothing(self) -> None:
        out = dangling_arch_refs(_Store([]), _Lookup(set()), visible_node_ids=_SEEN)
        assert out["checked"] == 0 and out["dangling"] == 0


class TestOnlyWhatTheReaderMaySee:
    def test_a_reference_of_a_withheld_node_is_neither_reported_nor_counted(self) -> None:
        """A reference names its assurance node: reporting one of a node the reader may not see would name
        it, and counting it would say it exists."""
        refs = [_ref("HAZ@1", "APP@gone"), _ref("HAZ@WITHHELD", "APP@gone")]
        lookup = _Lookup(set())

        out = dangling_arch_refs(_Store(refs), lookup, visible_node_ids=frozenset({"HAZ@1"}))

        assert (out["checked"], out["dangling"]) == (1, 1)
        assert [r["assurance_node_id"] for r in out["dangling_refs"]] == ["HAZ@1"]
        assert lookup.queried == ["APP@gone"]


class _NodeStore(_Store):
    def __init__(self, refs: list[dict[str, Any]], node_ids: list[str]) -> None:
        super().__init__(refs)
        self._node_ids = node_ids

    def list_nodes(self) -> list[dict[str, Any]]:
        return [{"node_id": node_id} for node_id in self._node_ids]


class _Policy:
    """Admits the nodes it is told to; the rest are withheld."""

    def __init__(self, admitted: set[str]) -> None:
        self._admitted = admitted

    def filter_nodes(self, nodes: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], int]:
        seen = [node for node in nodes if node["node_id"] in self._admitted]
        return seen, len(nodes) - len(seen)


class TestTheReportEveryTransportAnswers:
    """`architecture_reference_report` is what the MCP tool and the REST route both call."""

    def test_it_reports_the_references_of_the_nodes_the_policy_admits(self) -> None:
        store = _NodeStore([_ref("HAZ@1", "APP@gone"), _ref("HAZ@2", "APP@gone")], ["HAZ@1", "HAZ@2"])

        out = architecture_reference_report(store, _Policy({"HAZ@1"}), _Lookup(set()))  # type: ignore[arg-type]

        assert out is not None
        assert [r["assurance_node_id"] for r in out["dangling_refs"]] == ["HAZ@1"]  # type: ignore[union-attr]

    def test_without_an_architecture_model_it_claims_nothing(self) -> None:
        """No lookup is not "nothing dangles": the answer is absent rather than clean."""
        store = _NodeStore([_ref("HAZ@1", "APP@gone")], ["HAZ@1"])
        assert architecture_reference_report(store, _Policy({"HAZ@1"}), None) is None  # type: ignore[arg-type]
