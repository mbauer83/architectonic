"""The facets about connections and their ends, applied to one diagram's content."""

from __future__ import annotations

from collections.abc import Iterator

from src.domain.diagrams.structure.content import DiagramContent, Link, Node
from src.domain.diagrams.structure.facets import (
    Acyclic,
    EndBound,
    EndMultiplicity,
    Entry,
    ExclusiveTarget,
    KindCompatibility,
    PermittedEnd,
)
from src.domain.diagrams.structure.findings import StructureFinding, StructureRule, generic_finding
from src.domain.multiplicity import parse_multiplicity


def bound_links(content: DiagramContent, node: Node, bound: EndBound) -> tuple[Link, ...]:
    """The links of `bound`'s connection at `node`'s end, in its direction."""
    match bound.direction:
        case "out":
            return content.links_from(node.id, bound.connection)
        case "in":
            return content.links_to(node.id, bound.connection)


def bound_applies(node: Node, bound: EndBound) -> bool:
    return node.kind == bound.kind and (bound.when is None or bound.when.is_met_by(node.fields))


def check_end_bound(content: DiagramContent, bound: EndBound) -> Iterator[StructureFinding]:
    rule: StructureRule = "placement" if bound.role == "placement" else "end-bound"
    for node in content.of_kind(bound.kind):
        if not bound_applies(node, bound):
            continue
        count = len(bound_links(content, node, bound))
        if count < bound.minimum:
            yield generic_finding(
                rule, bound.severity, "contradiction" if bound.role == "placement" else "gap", (node.id,),
                f"{bound.kind} '{node.id}' has {count} {bound.connection} ({bound.direction}); "
                f"it needs at least {bound.minimum}",
            )
        if bound.maximum is not None and count > bound.maximum:
            yield generic_finding(
                rule, bound.severity, "contradiction", (node.id,),
                f"{bound.kind} '{node.id}' has {count} {bound.connection} ({bound.direction}); "
                f"it may have at most {bound.maximum}",
            )


def check_permitted_end(content: DiagramContent, facet: PermittedEnd) -> Iterator[StructureFinding]:
    for link in content.links:
        if link.connection_type != facet.connection:
            continue
        source, target = content.kind_of(link.source), content.kind_of(link.target)
        if source is None or target is None or (source, target) in facet.pairs:
            continue
        yield generic_finding(
            "permitted-end", facet.severity, "contradiction", (link.id,),
            f"{facet.connection} may not join a {source} to a {target}",
        )


def check_acyclic(content: DiagramContent, facet: Acyclic) -> Iterator[StructureFinding]:
    edges = [link for link in content.links if link.connection_type == facet.connection]
    for cycle in _cycles(edges):
        yield generic_finding(
            "acyclic", facet.severity, "contradiction", cycle,
            f"{facet.connection} runs in a cycle through {', '.join(cycle)}",
        )


def _cycles(edges: list[Link]) -> Iterator[tuple[str, ...]]:
    """Each strongly connected group of more than one node, and each node joined to itself."""
    successors: dict[str, list[str]] = {}
    for link in edges:
        successors.setdefault(link.source, []).append(link.target)
    yield from (tuple(sorted({link.source})) for link in edges if link.source == link.target)
    reach = {node: _reachable(successors, node) for node in successors}
    groups = {
        tuple(sorted(member for member in reach if node in reach.get(member, set()) and member in reach[node]))
        for node in reach if node in reach[node]
    }
    yield from (group for group in sorted(groups) if len(group) > 1)


def _reachable(successors: dict[str, list[str]], start: str) -> set[str]:
    seen: set[str] = set()
    pending = list(successors.get(start, ()))
    while pending:
        node = pending.pop()
        if node not in seen:
            seen.add(node)
            pending.extend(successors.get(node, ()))
    return seen


def check_exclusive_target(content: DiagramContent, facet: ExclusiveTarget) -> Iterator[StructureFinding]:
    claims: dict[str, list[str]] = {}
    for link in content.links:
        if link.connection_type == facet.connection and content.node(link.target) is not None:
            claims.setdefault(link.target, []).append(link.id)
    for target, links in claims.items():
        if len(links) > 1:
            yield generic_finding(
                "exclusive-target", facet.severity, "contradiction", (target, *links),
                f"'{target}' is claimed by {len(links)} {facet.connection} connections; it may belong to one",
            )


def check_kind_compatibility(content: DiagramContent, facet: KindCompatibility) -> Iterator[StructureFinding]:
    for link in content.links:
        source, target = content.node(link.source), content.node(link.target)
        if link.connection_type != facet.connection or source is None or target is None:
            continue
        pair = (str(source.fields.get(facet.field, "")), str(target.fields.get(facet.field, "")))
        if all(pair) and pair not in facet.permits:
            yield generic_finding(
                "kind-compatibility", facet.severity, "contradiction", (link.id,),
                f"a {facet.field} '{pair[0]}' may not be joined to a '{pair[1]}' by {facet.connection}",
            )


def check_end_multiplicity(content: DiagramContent, facet: EndMultiplicity) -> Iterator[StructureFinding]:
    for link in content.links:
        stated = link.fields.get(facet.field)
        if link.connection_type != facet.connection or not isinstance(stated, str):
            continue
        bounds = parse_multiplicity(stated)
        if bounds is not None and (bounds.upper is None or bounds.upper > facet.upper_at_most):
            yield generic_finding(
                "end-multiplicity", facet.severity, "contradiction", (link.id,),
                f"{facet.connection} '{link.id}': {facet.field} '{stated}' exceeds {facet.upper_at_most}",
            )


def check_entry(content: DiagramContent, facet: Entry) -> Iterator[StructureFinding]:
    entered = {link.target for link in content.links if link.connection_type in facet.through}
    entries = tuple(node.id for node in content.nodes if node.kind in facet.over and node.id not in entered)
    if len(entries) > 1:
        yield generic_finding(
            "entry", facet.severity, "gap", entries,
            f"{len(entries)} steps have no way in; a flow begins at one: {', '.join(entries)}",
        )
