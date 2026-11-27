"""OntologyModule, DiagramTypeModule, DiagramRenderer protocols."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal, Protocol, TypeAlias, runtime_checkable

from src.domain.concept_scope import ConceptScope
from src.domain.diagrams.diagram_type_config import (
    DiagramOwnEntityTypePropertySpec,
    DiagramOwnEntityTypeUiConfig,
    DiagramRendererReferences,
    DiagramTypeUiConfig,
    DiagramTypeWriteGuidance,
    diagram_type_ui_config_from_mapping,
    element_classes_from_config,
)
from src.domain.diagrams.structure.declaration import ModuleRuleCheck, StructureDeclaration
from src.domain.icons.icon_ref import IconStyle
from src.domain.modules.bridges import BridgeDeclaration
from src.domain.modules.module_types import (
    ConnectionTypeName,
    DiagramTypeName,
    ElementClassName,
    EntityTypeName,
    _FreeOntologyType,
)
from src.domain.ontology_representation.behavioral_elements import BehavioralElementDeclaration
from src.domain.ontology_representation.element_appearance import ElementAppearance
from src.domain.ontology_representation.ontology_types import (
    ConnectionTypeInfo,
    ElementClassInfo,
    EntityTypeInfo,
)
from src.domain.ontology_representation.profile_registry import ProfileRegistry
from src.domain.ontology_representation.purpose_line_elements import PurposeLineElements
from src.domain.ontology_representation.specializations import SpecializationCatalog
from src.domain.ontology_representation.target_state_relations import TargetStateRelations
from src.domain.relationships.permitted_relationships import PermittedRelationshipSet
from src.domain.relationships.relationship_derivation_restrictions import DerivationRestriction
from src.domain.relationships.relationship_derivation_rules import CompositionRule

if TYPE_CHECKING:
    from src.domain.diagrams.diagram_verification import (
        DiagramVerificationContribution,
        RepositoryVerificationContribution,
    )
    from src.domain.diagrams.instance_statements import DiagramInstances
    from src.domain.modules.module_registry import ModuleRegistry
    from src.domain.ontology_representation.artifact_types import ConnectionRecord, EntityRecord

# Re-export all diagram_type_config public names for backward-compatible imports.
__all__ = [
    "DiagramOwnEntityTypePropertySpec",
    "DiagramOwnEntityTypeUiConfig",
    "DiagramRendererReferences",
    "DiagramTypeModule",
    "DiagramTypeUiConfig",
    "DiagramTypeWriteGuidance",
    "DiagramRenderer",
    "NativeSvgDiagramRenderer",
    "ModelReferencingDiagramRenderer",
    "ModuleClass",
    "OntologyModule",
    "PrimaryOntology",
    "diagram_type_ui_config_from_mapping",
    "element_classes_from_config",
]

PrimaryOntology: TypeAlias = "OntologyModule | _FreeOntologyType"

ModuleClass = Literal["architecture", "assurance"]


@runtime_checkable
class OntologyModule(Protocol):
    @property
    def name(self) -> str: ...

    @property
    def module_class(self) -> ModuleClass: ...

    @property
    def entity_types(self) -> Mapping[EntityTypeName, EntityTypeInfo]: ...

    @property
    def connection_types(self) -> Mapping[ConnectionTypeName, ConnectionTypeInfo]: ...

    @property
    def permitted_relationships(self) -> PermittedRelationshipSet: ...

    @property
    def derivation_rules(self) -> tuple[CompositionRule, ...]: ...

    @property
    def derivation_restrictions(self) -> tuple[DerivationRestriction, ...]: ...

    @property
    def element_classes(self) -> Mapping[str, ElementClassInfo]: ...

    @property
    def behavioral_elements(self) -> BehavioralElementDeclaration:
        """Which of this ontology's entity types denote something that acts.

        A fact about the ontology's own vocabulary, not about any analysis. Empty is a valid
        answer and means the ontology has not said — see `behavioral_elements`.
        """
        ...

    @property
    def purpose_line_elements(self) -> PurposeLineElements:
        """Which of this ontology's entity types a purpose line may refer to: as a stakeholder, or as
        the element stating a concern. Empty is a valid answer and admits no reference — see
        `purpose_line_elements`.
        """
        return PurposeLineElements()

    @property
    def element_appearance(self) -> ElementAppearance:
        """How this ontology's elements are drawn — domain colour, and corner shape per class.

        A fact about the vocabulary rather than about any renderer, in the same sense
        `relation_notation` is: a corner style says `diagonal`, never `motivation`. Empty is a
        valid answer and means the ontology has not said.
        """
        return ElementAppearance()

    @property
    def target_state_relations(self) -> TargetStateRelations | None:
        """How a candidate applied as a target state is related in this ontology: what traces a copy to its
        original, and what a plateau holds its elements by. None where the ontology cannot express one."""
        ...

    @property
    def display_section_id(self) -> str: ...

    @property
    def specialization_catalog(self) -> SpecializationCatalog: ...

    @property
    def profile_registry(self) -> ProfileRegistry: ...

    def entity_types_with_class(self, cls: ElementClassName) -> frozenset[EntityTypeName]: ...

    def connection_types_with_class(self, cls: str) -> frozenset[ConnectionTypeName]: ...

    def permits_connection(
        self,
        src: EntityTypeName,
        tgt: EntityTypeName,
        conn: ConnectionTypeName,
    ) -> bool: ...

    def render_display_section(self, artifact_type: str, name: str, alias: str) -> str: ...

    def extract_display_section(self, section_content: str) -> dict | None: ...

    def sprite_for(self, artifact_type: str) -> str | None: ...


@runtime_checkable
class DiagramRenderer(Protocol):
    def render_body(
        self,
        name: str,
        entities: Sequence[EntityRecord],
        connections: Sequence[ConnectionRecord],
        diagram_type: str,
        repo_root: Path,
        *,
        diagram_entities: Mapping[str, object] | None = None,
        diagram_connections: list[dict[str, object]] | None = None,
    ) -> str: ...

    def inject_includes(self, body: str, repo_root: Path) -> str: ...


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


@runtime_checkable
class DiagramTypeModule(Protocol):
    @property
    def name(self) -> DiagramTypeName: ...

    @property
    def module_class(self) -> ModuleClass: ...

    @property
    def primary_ontology(self) -> OntologyModule | _FreeOntologyType: ...

    @property
    def element_classes(self) -> Mapping[str, ElementClassInfo]: ...

    def concept_scope(self, registry: ModuleRegistry | None = None) -> ConceptScope: ...
    def accepts_entity_type(self, t: EntityTypeName) -> bool: ...
    def accepts_connection_type(self, t: ConnectionTypeName) -> bool: ...

    def effective_entity_types(
        self, registry: ModuleRegistry | None = None
    ) -> Mapping[EntityTypeName, EntityTypeInfo]: ...
    def effective_connection_types(
        self, registry: ModuleRegistry | None = None
    ) -> Mapping[ConnectionTypeName, ConnectionTypeInfo]: ...

    @property
    def own_entity_types(self) -> Mapping[EntityTypeName, EntityTypeInfo]: ...

    @property
    def own_connection_types(self) -> Mapping[ConnectionTypeName, ConnectionTypeInfo]: ...

    @property
    def ui_config(self) -> DiagramTypeUiConfig: ...

    @property
    def body_is_rendered_from_diagram_entities(self) -> bool:
        """Whether this type's body is generated from its `diagram-entities`, so an edit of them re-renders.

        True where the nodes a diagram draws are hosted by the diagram itself — declared diagram-owned
        entity types, or nodes a type keeps in `diagram-entities` without declaring types. False where
        `diagram-entities` is metadata beside a body the diagram owns, and for a type drawn from a
        store (`StoreGraphProjectingDiagramType`), whose nodes exist in the store and are drawn from it.
        """
        ...

    @property
    def hosts_candidates(self) -> bool:
        """Whether a candidate architecture may be drawn on a diagram of this type.

        True where the diagram's picture is the model's elements and relations as such — what a candidate's
        operations change — so the candidate's editor can sketch on it. The server refuses a candidate drawn
        on a diagram of a type that says False, and the GUI offers only the diagrams whose type says True.
        """
        ...

    @property
    def body_is_a_table(self) -> bool:
        """Whether a diagram of this type is a table its own module writes rather than a picture.

        The diagram edit keeps such a diagram's table and edits only what describes it, through the
        type's own table edit; nothing picture-shaped (a body, elements, a layout) is taken.
        """
        ...

    @property
    def arranges_on_canvas(self) -> bool:
        """Whether a diagram of this type is arranged on the canvas: its layout written by the layout and
        arrange operations, and edited on its own page in the GUI.

        The first piece of a per-type canvas profile. The layout writes refuse a diagram whose type says
        False, naming the types that say True, and the GUI offers the canvas only where it says True.
        """
        ...

    @property
    def draws_occurrences(self) -> bool:
        """Whether a diagram of this type may draw one element more than once and label each drawing on its own.

        The further drawings and their labels are statements in `diagram-entities` (`occurrence`,
        `display_labels`) that only a type which says True renders.
        """
        ...

    @property
    def held_record_keys(self) -> frozenset[str]:
        """The `diagram-entities` keys whose items are records this diagram holds, each a record of that type.

        Everything else under `diagram-entities` is a statement about the diagram's instances — an
        ArchiMate occurrence, a label, an icon — not a record, and is never indexed as one.
        """
        ...

    @property
    def diagram_format_version(self) -> int:
        """The stored format version this type writes; a higher one is not rewritten here."""
        ...

    @property
    def structure(self) -> StructureDeclaration:
        """The rules this type declares about its own content (`src.domain.diagrams.structure`)."""
        ...

    def structure_checks(self) -> Mapping[str, ModuleRuleCheck]:
        """The checks behind the module rules `structure` names, keyed by code."""
        ...

    @property
    def own_permitted_relationships(self) -> PermittedRelationshipSet: ...

    @property
    def effective_permitted_relationships(self) -> PermittedRelationshipSet: ...

    @property
    def bridges(self) -> tuple[BridgeDeclaration, ...]: ...

    @property
    def renderer(self) -> DiagramRenderer: ...

    def write_guidance(self) -> DiagramTypeWriteGuidance: ...

    def build_context_extras(
        self,
        repo: Any,
        diagram_id: str,
        diagram_entities: dict[str, Any],
    ) -> dict[str, Any]: ...

    def read_diagram_extras(self, parsed_source: dict[str, Any]) -> dict[str, Any]: ...

    def resolve_diagram_entities(
        self, parsed_source: dict[str, Any], diagram_entities: dict[str, Any]
    ) -> dict[str, Any] | None: ...

    def diagram_verification_contributions(self) -> tuple[DiagramVerificationContribution, ...]: ...

    def repository_verification_contributions(self) -> tuple[RepositoryVerificationContribution, ...]: ...

    def prepare_render_model(self, diagram_entities: dict[str, Any], candidate: Any) -> dict[str, Any]: ...
