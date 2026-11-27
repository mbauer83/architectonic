"""Optional capabilities a diagram type's renderer or module may implement, beside `DiagramRenderer`.

Each is a `runtime_checkable` protocol a caller tests for, so a notation opts in by implementing it and the
core never names the notation. Split from `ontology_protocol`, which keeps the required contracts.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import TYPE_CHECKING, Protocol, runtime_checkable

from src.domain.diagrams.diagram_type_config import (
    DiagramRendererReferences,
)
from src.domain.icons.icon_ref import IconStyle
from src.domain.ontology_representation.ontology_protocol import DiagramRenderer

if TYPE_CHECKING:
    from src.domain.diagrams.instance_statements import DiagramInstances

# Re-export all diagram_type_config public names for backward-compatible imports.

@runtime_checkable
class NativeSvgDiagramRenderer(Protocol):
    """Optional capability for diagram types that own their SVG notation."""

    def render_svg(self, puml_body: str) -> str: ...


@runtime_checkable
class GeneratedHeaderRefreshingRenderer(Protocol):
    """Optional capability for a renderer whose header states things the *author* did not write.

    A stored body carries a header: colours, corner shapes, glyphs, relationship macros, the label
    width bound. None of that is authored — each is a rendering decision the product makes — and
    every one of them is written into the body once and then frozen there. So a decision taken after
    a diagram was last regenerated never reaches it. Nine ArchiMate diagrams here were drawing a
    superseded palette, and the same nine had never received the label-wrap bound either, which is
    why their boxes were 38px tall where every other diagram's were 52px.

    ``inject_includes`` cannot answer this. It *gives* a body a header, inserting the ``!include``
    markers when a body has none — correct for a body the renderer has just produced, and wrong for a
    stored one, where it either expands a second header beside the first or converts a storage form
    the author chose. Refreshing an existing header is the other question, so it is the other method.

    A capability rather than a required method, the idiom :class:`NativeSvgDiagramRenderer` and
    :class:`ModelReferencingDiagramRenderer` already establish: a notation whose header states
    nothing generated says so by not implementing this. The single caller
    (`artifact_write/diagram_references.py`) asks once with ``isinstance``.
    """

    def refresh_generated_header(self, body: str, repo_root: Path) -> str: ...


def generated_header_is_current(renderer: DiagramRenderer, body: str, repo_root: Path) -> bool:
    """Whether *body* already states everything *renderer* generates, as it states it today; true for a
    renderer whose header states nothing generated. The one predicate the verifier's W387 and the static
    includes gate both ask."""
    if not isinstance(renderer, GeneratedHeaderRefreshingRenderer):
        return True
    return renderer.refresh_generated_header(body, repo_root) == body


@runtime_checkable
class IconPresentingRenderer(Protocol):
    """Optional capability for a renderer that draws the icons a diagram assigns its elements.

    Such a renderer accepts `icon_source` in `render_body` — how a reference becomes a picture — and
    embeds what it draws in the body. `icon_styles` are the presentations it can draw, so a surface
    offers only those. A renderer without the capability is never handed a source, and a diagram of
    its type cannot be given icons.
    """

    @property
    def icon_styles(self) -> tuple[IconStyle, ...]: ...


def icon_styles_drawn_by(renderer: object) -> tuple[IconStyle, ...]:
    """The icon presentations *renderer* draws; none for a renderer without the capability."""
    return renderer.icon_styles if isinstance(renderer, IconPresentingRenderer) else ()


@runtime_checkable
class InstancePresentationRestatingRenderer(Protocol):
    """Optional capability for a renderer whose diagrams say how individual instances are shown.

    A diagram may state, per instance or per type, what this picture shows for it — a label other than
    the element's name, an icon. A body the renderer produces honours that as it draws; a body that
    arrived already written, supplied by a caller or kept as its author laid it out, hears about it only
    here. The write path resolves nothing about instances itself: it hands over what it knows, and the
    renderer decides which instances it needs.
    """

    def restate_instance_presentation(self, body: str, instances: DiagramInstances) -> str: ...


@runtime_checkable
class ModelReferencingDiagramRenderer(Protocol):
    """Optional capability for a renderer whose diagram-owned data *names model artifacts*.

    Required of every renderer, it was answered honestly by one — ``ArchimatePumlRenderer``, which
    reads connection ids out of a diagram's ``diagram-connections``. The other twelve implementations
    had nothing to discover, and seven of those were the same four lines: delete every argument,
    return an empty result. A method a class must define in order to say "not applicable" is a
    question asked in the wrong place.

    So it is a capability, the idiom :class:`NativeSvgDiagramRenderer` already establishes here, and
    the single caller (`artifact_write/diagram_references.py`) asks once with `isinstance`. A renderer
    that discovers no references now says so by not implementing this, which is both shorter and the
    truth — and a *new* renderer that does discover them cannot forget to be asked.
    """

    def collect_references(
        self,
        diagram_type: str,
        repo_root: Path,
        *,
        diagram_entities: Mapping[str, object] | None = None,
        diagram_connections: list[dict[str, object]] | None = None,
        bindings: list[dict[str, object]] | None = None,
    ) -> DiagramRendererReferences: ...


@runtime_checkable
class StoreGraphProjectingDiagramType(Protocol):
    """Optional capability for a diagram type drawn from a live graph rather than from an artifact.

    Such a type draws a *sub-graph* of the store behind it: which node types take part, and which
    edges between them are admitted. That is the diagram type's own knowledge — each notation shows
    a different slice of the same graph — so a read surface serving these projections asks the type
    instead of carrying a branch per type.

    Receives the graph the caller is allowed to see and returns the part this diagram draws; both
    lists are already exposure-filtered, and a projection must never widen them.

    Deliberately silent on *which unit of work* inside that store a projection is scoped to. That is
    the projecting module's question and the answer is in the module's own vocabulary, so it is
    declared in the module's own namespace and asked for by the module's own callers — see
    `src.domain.assurance.analysis_scoped_diagram` for how the assurance module states it. A term
    such as an analysis method has no place in this file: any module with a store behind it can
    satisfy this capability, and one that names another module's words excludes the next one.
    """

    def project_store_graph(
        self,
        nodes: Sequence[Mapping[str, object]],
        edges: Sequence[Mapping[str, object]],
    ) -> tuple[list[dict[str, object]], list[dict[str, object]]]: ...


@runtime_checkable
class NodeRepresentingEdgeRenderer(Protocol):
    """Optional capability for diagram types where some drawn edges stand for a *node*.

    A notation may render a node as the arrow between its neighbours rather than as a shape of its
    own — a STAMP control action is the labelled arrow from a controller to what it controls. The
    node still has to be selectable, so a viewer needs to know which drawn edge stands for which
    node. Each entry names the represented node and the endpoints of the edge that draws it.
    """

    def node_representing_edges(
        self,
        *,
        diagram_entities: Mapping[str, object] | None = None,
        diagram_connections: list[dict[str, object]] | None = None,
    ) -> list[dict[str, str]]: ...
