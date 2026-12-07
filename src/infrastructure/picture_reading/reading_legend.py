"""The legend a reader asks a diagram for: the type's answer, composed with what the reader's colouring adds.

One assembly for both surfaces that need it — the attribute panel, which offers the control only where a
legend would say something, and the picture, which draws it — so a checkbox offered from one reading
and a legend drawn from another cannot disagree.

Nothing here names a diagram type or its marks. What a diagram draws and what each mark stands for is
its type's answer (`DiagramTypeModule.reading_legend`, asked through the ontology catalogue); this module
gathers what the type is asked about, and writes the answer into the body.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from pathlib import Path

from src.application.artifacts.parsing import extract_declared_puml_aliases
from src.application.puml_legend import legend_block, with_legend
from src.application.runtime_catalogs import RuntimeCatalogs
from src.application.verification.artifact_verifier_registry import ArtifactRegistry
from src.application.viewpoints.diagram_reading_lens import ElementKindColouring, ReadingLens
from src.application.viewpoints.placed_occurrences import placed_connection_triples
from src.domain.diagrams.legend import DiagramLegend, DrawnDiagram
from src.infrastructure.rendering.diagram_legend_for_reading import reader_colour_rows


def declared_type_labels(catalogs: RuntimeCatalogs) -> dict[str, str]:
    """What each element type is called, where its own name is not it — keyed as a legend spells it.

    The ontology states this (`EntityTypeInfo.label`) so that every surface naming a type for a reader
    says the same thing; the legend takes it rather than deriving a second answer. Keyed on the spaced
    lower-case form because that is what `readable_label` has in hand at the point it decides.
    """
    return {
        info.artifact_type.replace("-", " "): info.label
        for info in catalogs.ontology.all_entity_types().values()
        if info.label
    }


def _statements(frontmatter: Mapping[str, object]) -> tuple[Mapping[str, object], tuple[Mapping[str, object], ...]]:
    """The diagram's own `diagram-entities` and diagram-local `connections`, as it states them."""
    entities = frontmatter.get("diagram-entities")
    connections = frontmatter.get("connections")
    return (
        entities if isinstance(entities, Mapping) else {},
        tuple(c for c in connections if isinstance(c, Mapping)) if isinstance(connections, list) else (),
    )


def drawn_diagram(
    frontmatter: Mapping[str, object],
    *,
    authored: str,
    shown: str,
    lens: ReadingLens,
    registry: ArtifactRegistry,
    catalogs: RuntimeCatalogs,
    repo_root: Path,
) -> DrawnDiagram:
    """One stored diagram as its type is asked about it, read as *lens* shows it."""
    entities, connections = _statements(frontmatter)
    return DrawnDiagram(
        authored=authored,
        shown=shown,
        repo_root=repo_root,
        declared_aliases=frozenset(extract_declared_puml_aliases(authored)),
        diagram_entities=entities,
        diagram_connections=connections,
        placed_connections=placed_connection_triples(dict(frontmatter), registry),
        relation_notations=catalogs.connections.all_relation_notations(),
        type_labels=declared_type_labels(catalogs),
        kinds_muted=lens.element_kind_colouring is ElementKindColouring.MUTED and bool(lens.colour_by),
    )


def legend_of(diagram_type: str, drawn: DrawnDiagram, catalogs: RuntimeCatalogs) -> DiagramLegend:
    """What *diagram_type* explains about *drawn*; nothing for a type the catalogue does not know."""
    return catalogs.ontology.reading_legend(diagram_type, drawn)


def body_with_legend(
    shown: str,
    legend: DiagramLegend,
    *,
    lens: ReadingLens,
    members: Sequence[str] = (),
    unset: str | None = None,
) -> str:
    """*shown* with the legend the reader asked for, or unchanged when they asked for none.

    The reader's colouring comes first, then the type's sections. A type whose notation library draws
    the legend itself is given the block whole: PlantUML draws one legend per diagram, and a type answers
    that way only where the reader's colouring has no hold on its declarations.

    *members* are the declared values of the attribute being coloured by, where it has a bounded set —
    the same list the lens assigns member colours from, so the key and the picture agree by
    construction rather than by both being computed correctly.
    """
    if not lens.legend:
        return shown
    if legend.own_block:
        return with_legend(shown, legend.own_block)
    return with_legend(shown, legend_block((*reader_colour_rows(lens, members, unset), *legend.rows)))
