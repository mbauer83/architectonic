"""The boxes a body computes when its diagram states none: one per domain, stacked in layer order.

Moved out of the renderer as it stood. Domain boxes stack in the ontology's declared layer order
(motivation above strategy above business, common, application, technology); the alias lets a hidden
chain enforce that rank on the canvas.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass

from src.domain.diagrams.layout.box_aliases import domain_box_alias
from src.domain.diagrams.puml_alias import normalize_puml_alias
from src.domain.ontology_representation.artifact_types import EntityRecord


@dataclass(frozen=True)
class LayerContent:
    """What one domain's box holds: the members its canvas laid out, and the lines drawn inside the box —
    the canvas's, then those of the diagram's own type boxes the canvas could not draw in place."""

    members: Sequence[EntityRecord]
    lines: Sequence[str]

    def aliases(self) -> set[str]:
        return {alias for entity in self.members if (alias := normalize_puml_alias(entity.display_alias))}


def stacked_below(previous: tuple[str, set[str]] | None, alias: str, members: set[str],
                  connection_alias_pairs: frozenset[frozenset[str]]) -> list[str]:
    """The hidden edge that keeps the layer box *alias* below the *previous* one — its alias and members —
    unless a relation between their members already ranks the two."""
    if previous is None:
        return []
    connected = any(frozenset((above, below)) in connection_alias_pairs for above in previous[1] for below in members)
    return [] if connected else [f"{previous[0]} -[hidden]down- {alias}"]


def render_domain_boxes(
    ordered_domain_keys: Sequence[str],
    layers: Mapping[str, LayerContent],
    *,
    stereotype_of: Callable[[str], str],
    connection_alias_pairs: frozenset[frozenset[str]],
    domain_rank_by_alias: dict[str, int],
) -> list[str]:
    """One box per domain that still has something to show; fills *domain_rank_by_alias* for the arrows."""
    lines: list[str] = []
    previous: tuple[str, set[str]] | None = None
    for domain_rank, domain in enumerate(ordered_domain_keys):
        for alias in layers[domain].aliases():
            domain_rank_by_alias[alias] = domain_rank
    # Only the domains with something left to show. Claiming empties a domain's list
    # rather than removing the domain, so one an authored grouping emptied still has a key
    # here — and drew an empty labelled box, which a cross-domain grouping makes routine.
    for domain in (key for key in ordered_domain_keys if layers[key].members or layers[key].lines):
        domain_alias = domain_box_alias(domain)
        lines.append(f'rectangle "{domain.title()}" <<{stereotype_of(domain)}>> as {domain_alias} {{')
        # The same component canvas runs INSIDE each domain box — a domain used
        # to emit its members unordered, which erased the flow entirely.
        lines.extend(layers[domain].lines)
        lines.append("}")
        domain_aliases = layers[domain].aliases()
        lines.extend(stacked_below(previous, domain_alias, domain_aliases, connection_alias_pairs))
        previous = (domain_alias, domain_aliases)
        lines.append("")
    return lines
