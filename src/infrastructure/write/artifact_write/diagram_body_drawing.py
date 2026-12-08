"""A diagram's PUML body as a write arrives at it, with the references that body draws.

A write arrives at a body one of two ways: drawn from the diagram's elements by its type's renderer,
which reports what it drew; or supplied by the caller, checked, prepared and arranged, then read for
what it references. Create and edit both take one of the two, and differ only in what they do with
the references afterwards — a new diagram merges them with the caller's, an edit reconciles them with
what it had stored.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path

from src.application.modeling.artifact_write_layout import ensure_puml_layout
from src.application.modeling.diagram_render_input import render_entities_restored
from src.application.puml_directive_policy import assert_user_puml_safe
from src.application.verification.artifact_verifier import ArtifactVerifier
from src.domain.diagrams.bindings import Binding, bindings_to_raw

from .diagram_body_preparation import _prepare_diagram_puml_body, icons_for
from .diagram_references import _collect_diagram_renderer_references, _infer_reference_ids_from_puml
from .diagram_render import _render_diagram_entities_puml


@dataclass(frozen=True)
class DrawnBody:
    """A body, and the entity and connection ids it draws (None where it cannot say).

    ``undecided_pairs`` are endpoint pairs a supplied body draws something for that reading it could not
    name; a rendered body has none, because the renderer reports what it drew.
    """

    puml_body: str
    entity_ids: list[str] | None
    connection_ids: list[str] | None
    undecided_pairs: frozenset[frozenset[str]] = frozenset()


@dataclass(frozen=True)
class DiagramElements:
    """What a diagram's type renderer draws from: its elements, their bindings, the derivations it ratified."""

    entities: Mapping[str, object]
    connections: list[dict[str, object]] | None
    bindings: list[Binding]
    view_derivations: list[dict[str, object]] | None
    #: The values the diagram states for the rendering options its type offers.
    rendering_options: Mapping[str, str] = field(default_factory=dict)


def body_drawn_from_elements(
    elements: DiagramElements,
    *,
    diagram_type: str,
    name: str,
    repo_root: Path,
    verifier: ArtifactVerifier,
    edge_labels: dict[str, str] | None = None,
) -> DrawnBody:
    """The body *diagram_type*'s renderer draws from *elements*, with the scope and occurrences the persist
    path keeps elsewhere restored first (`render_entities_restored`)."""
    render_entities = render_entities_restored(dict(elements.entities), elements.bindings, elements.view_derivations)
    puml_body = _render_diagram_entities_puml(
        diagram_type, name, render_entities, elements.connections, repo_root,
        edge_labels=edge_labels, icon_source=icons_for(verifier, render_entities),
        rendering_options=elements.rendering_options,
    )
    entity_ids, connection_ids = _collect_diagram_renderer_references(
        diagram_type, repo_root, render_entities, elements.connections, bindings=bindings_to_raw(elements.bindings),
    )
    return DrawnBody(puml_body=puml_body, entity_ids=entity_ids, connection_ids=connection_ids)


def body_from_supplied_puml(
    puml: str,
    *,
    diagram_type: str,
    repo_root: Path,
    include_stereotypes: bool = True,
    arrange: Callable[[str], str] = ensure_puml_layout,
) -> DrawnBody:
    """A caller's *puml*, made fit to store, and the references read off it through the one shared parser.

    Untrusted input: file and network preprocessor directives are refused before the body is prepared,
    rendered (verification renders it) or stored — a submitted `!include /etc/passwd` would otherwise
    exfiltrate a server file into the SVG. *arrange* adds the generated ranking: `ensure_puml_layout`
    keeps any the body has, `rebuild_puml_layout` recomputes it; both leave explicit hidden chains alone.
    """
    assert_user_puml_safe(puml)
    puml_body = puml.strip("\n") + "\n"
    if include_stereotypes:
        puml_body = _prepare_diagram_puml_body(puml_body, repo_root, diagram_type)
    puml_body = arrange(puml_body)
    entity_ids, connection_ids, undecided_pairs = _infer_reference_ids_from_puml(repo_root, puml_body)
    return DrawnBody(
        puml_body=puml_body, entity_ids=entity_ids, connection_ids=connection_ids, undecided_pairs=undecided_pairs,
    )
