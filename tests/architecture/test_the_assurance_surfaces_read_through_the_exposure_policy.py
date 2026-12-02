"""On a surface that answers a person, a read of the assurance store goes straight into the exposure policy.

The REST routers and MCP tools of the assurance store answer people, and every record they answer must
have passed `exposure_policy_of`'s policy: clearance at the record's level and read access to its
engagement. Five MCP tools and one REST route did not — the method completeness checks and the GSN draft
read `store.list_nodes()` and `store.list_edges()` and reported over every engagement and level, their
gap lists naming the nodes. The MCP node read answered its edges unfiltered, naming the node at the other
end.

The rule here is the shape that cannot do that: on these surfaces, a store read that returns records is
written as the first argument of the policy call that filters it, so nothing can hold it unfiltered. A
graph-shaped read goes through `application.assurance.exposed_graph`, which is the policy's own.
"""

from __future__ import annotations

import ast
from pathlib import Path

_SRC = Path(__file__).resolve().parents[2] / "src"

#: The surfaces that answer a person and read the assurance store.
_SURFACES = (
    *sorted((_SRC / "infrastructure" / "rest" / "routers" / "assurance").glob("*.py")),
    *sorted((_SRC / "infrastructure" / "mcp" / "assurance_mcp").glob("*.py")),
    _SRC / "infrastructure" / "rest" / "routers" / "entities" / "search.py",
    _SRC / "infrastructure" / "rest" / "routers" / "diagrams" / "_serving.py",
)

#: The store and archive reads that return assurance records.
_READS = frozenset({
    "list_nodes", "list_edges", "list_analyses", "search_nodes", "list_baselines", "get_node", "get_analysis",
})

#: The policy calls that decide what of them a reader is shown.
_DECIDERS = frozenset({
    "filter_nodes", "filter_edges", "filter_analyses", "filter_baselines", "apply_node", "apply_analysis",
})


def _undecided_reads(source: str) -> list[int]:
    """The lines of `source` where a record read is not the first argument of a policy decision."""
    tree = ast.parse(source)
    decided = {
        id(node.args[0])
        for node in ast.walk(tree)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
        and node.func.attr in _DECIDERS and node.args
    }
    return [
        node.lineno
        for node in ast.walk(tree)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
        and node.func.attr in _READS and id(node) not in decided
    ]


def test_every_record_read_on_an_assurance_surface_is_decided_by_the_policy() -> None:
    offenders = {
        str(path.relative_to(_SRC.parent)): lines
        for path in _SURFACES
        if (lines := _undecided_reads(path.read_text(encoding="utf-8")))
    }
    assert offenders == {}, (
        "pass the read straight to the exposure policy (filter_nodes, apply_node, ...), or read the "
        f"graph through exposed_graph(): {offenders}"
    )


def test_the_rule_sees_a_read_held_before_it_is_filtered() -> None:
    """The shape the MCP node read had: the edges read into a name, then answered without a filter."""
    held = "edges = ctx.store.list_edges(source_id=node_id)\nanswer = {'edges': edges}\n"
    filtered = "edges = policy.filter_edges(ctx.store.list_edges(source_id=node_id), ends)\n"

    assert _undecided_reads(held) == [1]
    assert _undecided_reads(filtered) == []


def test_every_surface_named_exists() -> None:
    assert all(path.is_file() for path in _SURFACES)
