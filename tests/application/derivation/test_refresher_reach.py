"""A refreshed derivation is answered whole to a refresher who reads all it reaches, and refused otherwise."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import pytest

from src.application.derivation.refresh import DerivationDiff, SelectionDelta
from src.application.derivation.refresher_reach import ReachesBeyondTheRefresher, answered_to

SEEN, HIDDEN, GONE = "APP@1.seen", "REQ@2.hidden", "APP@3.gone"
LINK = "APP@1.seen---REQ@2.hidden@@archimate-association"


@dataclass
class _Finds:
    entities: set[str] = field(default_factory=set)
    connections: set[str] = field(default_factory=set)

    def get_entity(self, artifact_id: str) -> Any:
        return artifact_id if artifact_id in self.entities else None

    def get_connection(self, artifact_id: str) -> Any:
        return artifact_id if artifact_id in self.connections else None


WHOLE = _Finds({SEEN, HIDDEN}, {LINK})
NARROW = _Finds({SEEN})


def _diff(**named: list[str]) -> DerivationDiff:
    lists = {key: named.get(key, []) for key in (
        "new_entity_ids", "new_connection_ids", "gone_entity_ids", "gone_connection_ids", "new_paths",
    )}
    return DerivationDiff(
        base_revision="r", diff_id="d", derivation_id="scope", selection_delta=SelectionDelta(),
        remove_binding_ids=[], **lists,
    )


def test_a_diff_within_the_refreshers_sight_is_answered_as_it_is() -> None:
    diff = _diff(new_entity_ids=[SEEN], gone_entity_ids=[GONE])

    assert answered_to(diff, whole=WHOLE, seen=NARROW) is diff, "a gone entity hides nothing"


@pytest.mark.parametrize("named", [
    {"new_entity_ids": [HIDDEN]}, {"gone_entity_ids": [HIDDEN]}, {"new_connection_ids": [LINK]},
    {"new_paths": [f"{LINK}@fwd"]},
], ids=["new entity", "gone entity", "connection", "path"])
def test_a_diff_reaching_beyond_the_refresher_is_refused_naming_nothing(named: dict[str, list[str]]) -> None:
    with pytest.raises(ReachesBeyondTheRefresher) as refused:
        answered_to(_diff(**named), whole=WHOLE, seen=NARROW)

    assert HIDDEN not in str(refused.value) and "hidden" not in str(refused.value)


def test_a_reader_of_everything_is_answered_everything() -> None:
    diff = _diff(new_entity_ids=[HIDDEN], new_connection_ids=[LINK])

    assert answered_to(diff, whole=WHOLE, seen=WHOLE) is diff
