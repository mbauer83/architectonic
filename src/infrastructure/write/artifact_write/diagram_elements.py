"""The elements a diagram write is given, made fit to store: identified first, then their icons prepared,
then bound — their binding shorthand lifted into the explicit bindings the diagram stores.

One step for create and edit, and it comes first, because everything a write stores — the entities, the
connections, the bindings, the body drawn from them, the references collected from that body — is
computed from its output. The edit used to identify the workspace-scoped elements *after* those had been
taken from the caller's payload, so only the bindings carried the allocated ids, and the refusal that
reads the entities refused the temporary id it still found there (E335-fmt).
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import TYPE_CHECKING

from src.application.identifier_allocator import get_default_allocator
from src.application.modeling.binding_normalize import normalize_bindings, strip_diagram_shorthand
from src.application.verification._workspace_identity_rules import committed_workspace_entity_ids
from src.domain.diagrams.bindings import Binding, bindings_to_raw

from .diagram_body_preparation import with_icons_prepared
from .diagram_entity_identity import normalize_diagram_entity_identities

if TYPE_CHECKING:
    from src.domain.modules.catalogs import DiagramTypeCatalog


@dataclass(frozen=True)
class IdentifiedElements:
    """A caller's elements with every new workspace-scoped one given its id, and every reference to it
    rewritten. ``None`` stays ``None``: an edit that does not state connections or bindings keeps the
    diagram's own."""

    entities: dict[str, object]
    connections: list[dict[str, object]] | None
    bindings: list[dict[str, object]] | None


def identified_elements(
    *,
    diagram_type: str,
    entities: Mapping[str, object],
    connections: list[dict[str, object]] | None,
    bindings: list[dict[str, object]] | None,
    catalog: DiagramTypeCatalog,
    stored_frontmatter: Mapping[str, object] | None,
) -> IdentifiedElements:
    """*entities* and what refers to them, identified as the diagram will store them.

    *stored_frontmatter* is the diagram as committed — None for a diagram being created. The ids it
    already holds are not new and are kept as they are, exactly the ids the format refusal exempts.
    """
    identified, identified_connections, identified_bindings = normalize_diagram_entity_identities(
        diagram_type,
        entities,
        list(connections or []),
        list(bindings or []),
        module_catalog=catalog,
        allocator=get_default_allocator(),
        kept_ids=_held_ids(catalog, diagram_type, stored_frontmatter),
    )
    return IdentifiedElements(
        entities=with_icons_prepared(dict(identified)),
        connections=identified_connections if connections is not None else None,
        bindings=identified_bindings if bindings is not None else None,
    )


def _held_ids(
    catalog: DiagramTypeCatalog, diagram_type: str, stored_frontmatter: Mapping[str, object] | None,
) -> frozenset[str]:
    if stored_frontmatter is None:
        return frozenset()
    module = catalog.find_diagram_type(diagram_type)
    if module is None:
        return frozenset()
    return frozenset(committed_workspace_entity_ids(dict(stored_frontmatter), module))


@dataclass(frozen=True)
class BoundElements:
    """Elements in the form a diagram stores them: the binding shorthand on its items lifted into explicit
    bindings, and stripped from the items. The renderer is handed both, and restores what it needs."""

    entities: dict[str, object] | None
    bindings: list[Binding]

    @property
    def raw_bindings(self) -> list[dict[str, object]]:
        return bindings_to_raw(self.bindings)

    @property
    def stored_bindings(self) -> list[dict[str, object]] | None:
        """The `bindings:` block, absent where there is none."""
        return self.raw_bindings or None


def bound_elements(entities: object, bindings: list[dict[str, object]] | None) -> BoundElements:
    """*entities* and the explicit *bindings* beside them, bound as the diagram stores them."""
    stated = entities if isinstance(entities, dict) else None
    return BoundElements(entities=strip_diagram_shorthand(stated), bindings=normalize_bindings(stated, bindings))
