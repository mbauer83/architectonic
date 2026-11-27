"""A diagram's own content reads back as written — over what the stored shape permits.

`diagram_content` reads the `diagram-entities` and `connections` blocks for the structure rules and
`stored_entities`/`stored_connections` write them back. The pair is tested together, and over what
the shape *permits* rather than what any type writes today: kinds no declaration names, fields no
renderer reads, values that are not lists, entries that are not connections. Those are what a newer
product version writes and an older one must not drop (C.5b) — a part command applied by an older
version would otherwise lose them on the way through.
"""

from __future__ import annotations

from hypothesis import given, settings
from hypothesis import strategies as st

from src.domain.diagrams.structure.content import diagram_content, stored_connections, stored_entities

_names = st.text(alphabet="abcdefghij_-", min_size=1, max_size=8)
_scalars = st.one_of(st.text(max_size=6), st.integers(-3, 3), st.booleans(), st.none())
_values = st.recursive(
    _scalars,
    lambda inner: st.one_of(st.lists(inner, max_size=3), st.dictionaries(_names, inner, max_size=3)),
    max_leaves=6,
)
_fields = st.dictionaries(_names.filter(lambda name: name != "id"), _values, max_size=4)


@st.composite
def _records(draw: st.DrawFn, prefix: str) -> list[dict[str, object]]:
    count = draw(st.integers(0, 4))
    return [{"id": f"{prefix}{index}", **draw(_fields)} for index in range(count)]


@st.composite
def _entities(draw: st.DrawFn) -> dict[str, object]:
    kinds = draw(st.lists(_names, unique=True, max_size=4))
    stored: dict[str, object] = {kind: draw(_records(kind)) for kind in kinds}
    # What is not a list of records is kept as it stands: a scope shorthand, a kind in an unknown shape.
    opaque = draw(st.dictionaries(_names.map(lambda name: f"_{name}"), _values, max_size=2))
    return {**stored, **opaque}


@st.composite
def _connections(draw: st.DrawFn) -> list[object]:
    links = [
        {"id": f"c{index}", "conn_type": draw(_names), "source": draw(_names), "target": draw(_names), **draw(_fields)}
        for index in range(draw(st.integers(0, 4)))
    ]
    unreadable = draw(st.lists(st.one_of(st.dictionaries(_names, _scalars, max_size=2), st.text(max_size=3)),
                               max_size=2))
    return [*links, *unreadable]


@settings(max_examples=150, deadline=None)
@given(_entities(), _connections())
def test_content_reads_back_as_written(entities: dict[str, object], connections: list[object]) -> None:
    content = diagram_content(entities, connections)

    assert stored_entities(content) == entities
    readable = [c for c in connections if isinstance(c, dict) and all(
        isinstance(c.get(key), str) and c.get(key) for key in ("id", "conn_type", "source", "target"))]
    assert stored_connections(content) == readable + [c for c in connections if c not in readable]


def test_a_kind_whose_list_holds_a_non_record_is_kept_whole() -> None:
    entities = {"message": [{"id": "m1"}, "stray"]}

    content = diagram_content(entities, [])

    assert content.nodes == ()
    assert stored_entities(content) == entities


def test_a_node_s_binding_is_read_through_the_bindings_owner() -> None:
    bindings = [{"id": "b", "subject": {"kind": "entity", "id": "l1"}, "correspondence_kind": "represents",
                 "target": {"entity_id": "APP@1.x"}}]

    content = diagram_content({"lifeline": [{"id": "l1"}]}, [], bindings)

    assert content.bindings == {"l1": "APP@1.x"}
