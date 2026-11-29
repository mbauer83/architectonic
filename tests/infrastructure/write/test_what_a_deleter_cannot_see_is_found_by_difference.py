"""What refers to an entity that its deleter cannot read is what the whole repository holds and the
deleter's reading of it does not. [4.6, I-20]

The deletion maintains the relations and diagrams among them and is refused for the rest, so which is
which decides whether a writer is stopped. Asked here of two registries the test makes.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, cast

import pytest

from src.application.artifacts.write_effects import LeavesHiddenContentInconsistent
from src.application.verification.artifact_verifier import ArtifactRegistry
from src.infrastructure.write.artifact_write.hidden_dependents import hidden_dependents

ENTITY = "REQ@1000000301.Mine.widget"


@dataclass(frozen=True)
class _Relation:
    source: str
    conn_type: str


@dataclass(frozen=True)
class _Held:
    """As much of a registry as the question asks of one."""

    relations: tuple[_Relation, ...] = ()
    diagrams: tuple[str, ...] = ()
    others: tuple[str, ...] = ()

    def find_connections_for(self, _artifact_id: str, *, direction: str) -> list[_Relation]:
        assert direction == "inbound"
        return list(self.relations)


def _asked(whole: _Held, seen: _Held) -> Any:
    return hidden_dependents(
        cast(ArtifactRegistry, whole), cast(ArtifactRegistry, seen), ENTITY,
        diagrams=lambda held: list(cast(_Held, held).diagrams),
        others=lambda held: list(cast(_Held, held).others),
    )


def test_a_writer_who_reads_everything_has_nothing_hidden_from_them() -> None:
    everything = _Held((_Relation("REQ@1.A.a", "archimate-association"),), ("DIA@2.B.b",), ("GRF@3.C.c",))

    assert not _asked(everything, everything)


def test_what_the_writer_reads_is_not_among_what_is_hidden() -> None:
    theirs = _Relation("REQ@1.A.theirs", "archimate-association")
    hidden = _Relation("REQ@2.B.hidden", "archimate-serving")
    whole = _Held((theirs, hidden), ("DIA@3.C.theirs", "DIA@4.D.hidden"))
    seen = _Held((theirs,), ("DIA@3.C.theirs",))

    found = _asked(whole, seen)

    assert found.relations == (("REQ@2.B.hidden", "archimate-serving"),)
    assert found.diagrams == ("DIA@4.D.hidden",)
    assert not found.others


def test_a_relation_of_the_entity_to_itself_is_not_one_into_it() -> None:
    """It is recorded in the entity's own file and goes with it."""
    whole = _Held((_Relation("REQ@1000000301.Mine.renamed-since", "archimate-association"),))

    assert not _asked(whole, _Held())


def test_a_hidden_reference_that_no_deletion_maintains_refuses_it() -> None:
    found = _asked(_Held(others=("GRF@5.E.hidden",)), _Held())

    assert found.others == ("GRF@5.E.hidden",)
    with pytest.raises(LeavesHiddenContentInconsistent):
        found.refuse_what_no_deletion_maintains()


def test_relations_and_diagrams_alone_refuse_nothing() -> None:
    found = _asked(_Held((_Relation("REQ@2.B.hidden", "archimate-serving"),), ("DIA@4.D.hidden",)), _Held())

    found.refuse_what_no_deletion_maintains()
