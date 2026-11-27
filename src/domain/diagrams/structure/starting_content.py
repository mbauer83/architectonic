"""What a new diagram starts with: the nodes its type asks a minimum of and nothing has to precede.

A type that declares at least two lanes starts with two, whichever surface creates the diagram — the
GUI's create page and MCP's create tool both write through here, so they cannot disagree about what a
new diagram is (owner default Q2). Fewer than the minimum stays a warning, so a diagram a caller
states with one lane is written as stated; seeding fills only a kind the caller stated none of.
"""

from __future__ import annotations

from collections.abc import Callable

from src.domain.diagrams.structure.content import DiagramContent, Node
from src.domain.diagrams.structure.declaration import StructureDeclaration
from src.domain.diagrams.structure.facets import KindCardinality
from src.domain.diagrams.structure.prerequisites import prerequisites

#: The id a seeded node of a kind gets, by its 1-based number among the seeded ones of that kind.
type SeedId = Callable[[str, int], str]


def seed_label(kind: str, number: int) -> str:
    return f"{kind.replace('_', ' ').replace('-', ' ').capitalize()} {number}"


def starting_content(content: DiagramContent, declaration: StructureDeclaration, seed_id: SeedId) -> DiagramContent:
    """`content` with the minimum of each kind that needs nothing first, where it states none of it."""
    seeded = tuple(
        Node(seed_id(rule.kind, number), rule.kind, {"label": seed_label(rule.kind, number)})
        for rule in declaration.of_type(KindCardinality)
        if rule.minimum > 0 and not content.of_kind(rule.kind) and not prerequisites(declaration, rule.kind)
        for number in range(1, rule.minimum + 1)
    )
    return content.with_nodes((*content.nodes, *seeded)) if seeded else content
