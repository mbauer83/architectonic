"""OntologyModule, DiagramTypeModule, DiagramRenderer protocols."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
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
from src.domain.diagrams.legend import DiagramLegend, DrawnDiagram
from src.domain.diagrams.portable_contents import PortableContents
from src.domain.diagrams.reading_offer import ReadingOffer
from src.domain.diagrams.rendering_options import RenderingChoices, RenderingOption
from src.domain.diagrams.structure.declaration import ModuleRuleCheck, StructureDeclaration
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
    "ModuleClass",
    "OntologyModule",
    "PrimaryOntology",
    "diagram_type_ui_config_from_mapping",
    "element_classes_from_config",
]

PrimaryOntology: TypeAlias = "OntologyModule | _FreeOntologyType"

ModuleClass = Literal["architecture", "assurance"]

#: A diagram type's own finishing of the SVG PlantUML drew of one of its diagrams: the finished SVG, and a
#: warning for anything it could not finish.
PictureFinish: TypeAlias = Callable[[str], tuple[str, list[str]]]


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
    def permitted_relationships(self) -> PermittedRelationshipSet:
        """Every relationship a model may store: the direct ones and the derived ones listed as storable."""
        ...

    @property
    def storable_derived_relationships(self) -> PermittedRelationshipSet:
        """The part of `permitted_relationships` that is derived rather than direct; empty for an
        ontology that does not tell the two apart."""
        ...

    @property
    def relationships_for_members(self) -> PermittedRelationshipSet:
        """The part of `permitted_relationships` an element holds on behalf of the elements it gathers.

        Such a relationship stands for relationships with those members: it is direct, and no derived
        relationship is routed through it. Empty for an ontology without such an element."""
        ...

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
        rendering_options: RenderingChoices | None = None,
    ) -> str: ...

    def inject_includes(self, body: str, repo_root: Path) -> str: ...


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
    def reading(self) -> ReadingOffer | None:
        """What reading a diagram of this type offers — what a reach follows and whether its flow can be
        shown — or None where the type draws nothing to follow.

        Every surface answers it (`GET /api/diagram-types`, `artifact_help`), and the GUI's Reading panel
        offers only what it says.
        """
        ...

    @property
    def edits_content_on_canvas(self) -> bool:
        """Whether a diagram of this type has its own content edited on its page by part commands: its type
        declares how that content is arranged (`structure.arrangement`). Independent of `arranges_on_canvas`: a
        type may be both, its content and its layout then edited in one session (data-type). The GUI's *Edit*
        opens that canvas where it also reads the type's picture."""
        ...

    @property
    def draws_occurrences(self) -> bool:
        """Whether a diagram of this type may draw one element more than once and label each drawing on its own.

        The further drawings and their labels are statements in `diagram-entities` (`occurrence`,
        `display_labels`) that only a type which says True renders.
        """
        ...

    @property
    def restyles_by_attribute(self) -> bool:
        """Whether a reading may colour a diagram of this type by an attribute and print attribute values with its
        elements (`diagram_reading_lens`). Both restyle the line that declares a drawn element by its alias, so
        only a type whose body declares its elements that way can be read like this; elsewhere the options would
        change nothing, and they are not offered.
        """
        ...

    @property
    def finishes_relation_notation(self) -> bool:
        """Whether a picture of this type has each relation drawn in the notation its connection type declares.

        PlantUML draws the picture; where it cannot express a relation's declared notation — line ends, dash
        style — the server corrects that relation afterwards from the declaration, and nothing else. False for a
        type whose relations are drawn in a notation of its own, or in the one PlantUML draws.
        """
        ...

    @property
    def portable_contents(self) -> PortableContents | None:
        """What a portable file of one of this type's diagrams may carry of its `diagram-entities`; None where the
        type states nothing, and a type that must state it (`STATED_PORTABLE_TYPES`) is then not exported."""
        ...

    @property
    def picture_finish(self) -> PictureFinish | None:
        """How this type finishes PlantUML's picture of one of its diagrams in its own notation, if it does.

        Applied first, before the relation notation and the layout (`laid_out_rendering`), on every path that
        draws a stored diagram. None for a type whose picture is PlantUML's.
        """
        ...

    def reading_legend(self, drawn: DrawnDiagram) -> DiagramLegend:
        """What a diagram of this type explains of the picture a reader is looking at (`src.domain.diagrams.legend`).

        Only the kinds *drawn* draws, each by its mark and the name its type declares for it: rows of the
        product's legend table, or a legend the type's notation library writes itself. `NO_LEGEND` for a
        type that explains nothing, which withholds the legend control.
        """
        ...

    def own_shape_aliases(self, diagram_entities: object) -> Mapping[str, str]:
        """The shapes a diagram of this type draws for records it holds itself, each by the record's id, with the
        alias the picture draws it under: what a layout places and a picture of it is joined to (a data-type
        card, package or n-ary diamond). Empty for a type that draws none, or arranges none on the canvas.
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
    def held_relation_type(self) -> str:
        """The connection type a relation this diagram holds is of where its row states none: the one way a type
        relates its own items (a standalone C4 view's relations, which are written without one). Empty for a
        type whose held relations each state their type.
        """
        ...

    def relation_label(self, diagram_entities: Mapping[str, object], relation: Mapping[str, object]) -> str:
        """The words a picture of this type writes on the line of *relation*, a relation the diagram holds: its
        own `label`, unless the type keeps them elsewhere (a decision's arm is labelled on the decision). Empty
        where it writes none.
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
    def rendering_options(self) -> tuple[RenderingOption, ...]:
        """The ways a diagram of this type may be drawn differently (`src.domain.diagrams.rendering_options`),
        served beside `structure`; a diagram states its choice of each, and every body drawn for it is drawn
        with the values it chose and the defaults for the rest. Empty for a type that offers none."""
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
