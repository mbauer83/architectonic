"""A derivation path key's writer and reader agree over everything the syntax permits. [B199]

A connection id may hold `@` (the stable form is `A---B@@type`) and anything but the step separator, so the
round trip is stated over generated ids, not the ones a strategy writes today. The derivation's readers —
the refresh telling a drifted path from a broken one, the reconstruction re-deriving it, the scoped store
counting what a diagram records — read through the one owner, and agree on a key with a step left
unoriented: it is malformed, and it still names its connection.
"""

from __future__ import annotations

from hypothesis import given
from hypothesis import strategies as st

from src.application.derivation.refresh import _is_path_well_formed
from src.domain.relationships.path_key import PathStep, connections_named, path_key, read_path_key
from src.domain.relationships.relationship_path_reconstruction import _parse_path_key
from src.domain.viewpoints.view_derivations import selected_ids

_CONNECTION_ID = st.text(
    alphabet=st.characters(blacklist_characters="|", blacklist_categories=("Cs",)), min_size=1, max_size=24,
)
_STEP = st.builds(PathStep, _CONNECTION_ID, st.sampled_from(["fwd", "rev"]))


@given(st.lists(_STEP, min_size=1, max_size=6))
def test_a_written_key_reads_back_as_its_steps(steps: list[PathStep]) -> None:
    key = path_key(steps)

    assert read_path_key(key) == tuple(steps)
    assert connections_named(key) == tuple(step.connection_id for step in steps)


def test_a_step_without_its_orientation_is_malformed_to_every_reader_and_still_names_its_connection() -> None:
    for key, named in (
        ("A---B@@serving@fwd|B---C@@flow", ("A---B@@serving", "B---C@@flow")),
        ("A---B@@serving@fwd|flow-2", ("A---B@@serving", "flow-2")),
    ):
        assert read_path_key(key) is None, key
        assert _parse_path_key(key) is None, key
        assert _is_path_well_formed(key, set(named)) is False, f"the refresh reads {key} as the rest do"
        assert connections_named(key) == named


def test_an_empty_key_names_nothing() -> None:
    assert read_path_key("") is None
    assert connections_named("") == ()


def test_what_a_derivation_records_includes_the_connections_of_its_paths() -> None:
    recorded = selected_ids({"view_derivations": [{"selection": {
        "included_paths": ["A---B@@s@fwd|B---C@@s@rev"], "excluded_paths": ["C---D@@s@fwd"],
        "path_provenance": {"D---E@@s@rev": {"certainty": "certain", "connection_type": "s"}},
    }}]})

    assert {"A---B@@s", "B---C@@s", "C---D@@s", "D---E@@s"} <= recorded

