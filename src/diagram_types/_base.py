"""DiagramTypeBase mixin providing default DiagramTypeModule implementations."""

from __future__ import annotations

import functools
from collections.abc import Mapping
from typing import TYPE_CHECKING, Any

from src.domain.concept_scope import ConceptScope
from src.domain.diagrams.diagram_format_version import FIRST_FORMAT_VERSION, declared_format_version
from src.domain.diagrams.diagram_type_config import (
    DiagramTypeUiConfig,
    DiagramTypeWriteGuidance,
    diagram_type_ui_config_from_mapping,
)
from src.domain.diagrams.legend import NO_LEGEND, DiagramLegend, DrawnDiagram
from src.domain.diagrams.portable_contents import PortableContents
from src.domain.diagrams.reading_offer import ALONG_DRAWN_RELATIONS, ReadingOffer
from src.domain.diagrams.rendering_options import RenderingOption
from src.domain.diagrams.structure.declaration import ModuleRuleCheck, StructureDeclaration
from src.domain.modules.bridges import BridgeDeclaration
from src.domain.modules.module_types import ConnectionTypeName, EntityTypeName, _FreeOntologyType
from src.domain.ontology_representation.ontology_protocol import ModuleClass, OntologyModule, PictureFinish
from src.domain.ontology_representation.ontology_types import ConnectionTypeInfo, ElementClassInfo, EntityTypeInfo
from src.domain.relationships.permitted_relationships import PermittedRelationshipSet

if TYPE_CHECKING:
    from src.domain.modules.module_registry import ModuleRegistry


class DiagramTypeBase:
    """Mixin providing default DiagramTypeModule implementations.

    Subclasses must provide: name, primary_ontology, own_entity_types,
    own_connection_types, own_permitted_relationships, and _config. They may
    override concept_scope when the default scope derived from ownership is not
    expressive enough.
    """

    module_class: ModuleClass = "architecture"

    @property
    def bridges(self) -> tuple[BridgeDeclaration, ...]:
        return ()

    @property
    def element_classes(self) -> Mapping[str, ElementClassInfo]:
        return {}

    def concept_scope(self, registry: ModuleRegistry | None = None) -> ConceptScope:
        del registry
        configured = getattr(self, "_concept_scope", None)
        if isinstance(configured, ConceptScope):
            return configured
        if isinstance(self.primary_ontology, _FreeOntologyType):  # type: ignore[attr-defined]
            return ConceptScope(
                entity_types=frozenset(self.own_entity_types),  # type: ignore[attr-defined]
                connection_types=frozenset(self.own_connection_types),  # type: ignore[attr-defined]
            )
        ontology: OntologyModule = self.primary_ontology  # type: ignore[assignment]
        return ConceptScope(connection_types=frozenset(ontology.connection_types))

    def accepts_entity_type(self, t: EntityTypeName) -> bool:
        if isinstance(self.primary_ontology, _FreeOntologyType):  # type: ignore[attr-defined]
            info = self.own_entity_types.get(t)  # type: ignore[attr-defined]
            return self.concept_scope().admits_entity_type(t, info)
        ontology: OntologyModule = self.primary_ontology  # type: ignore[assignment]
        info = ontology.entity_types.get(t)
        return info is not None and self.concept_scope().admits_entity_type(t, info)

    def accepts_connection_type(self, t: ConnectionTypeName) -> bool:
        return self.concept_scope().admits_connection_type(t)

    @property
    def effective_permitted_relationships(self) -> PermittedRelationshipSet:
        diagram_conn_rules = PermittedRelationshipSet.empty()
        for oe in self.ui_config.diagram_only_types:  # type: ignore[attr-defined]
            diagram_conn_rules = diagram_conn_rules | oe.permitted_connections

        if isinstance(self.primary_ontology, _FreeOntologyType):  # type: ignore[attr-defined]
            return self.own_permitted_relationships | diagram_conn_rules  # type: ignore[attr-defined]
        ontology: OntologyModule = self.primary_ontology  # type: ignore[assignment]
        accepted_base_entities = frozenset(
            t
            for t in ontology.entity_types
            if self.accepts_entity_type(t)  # type: ignore[attr-defined]
        )
        accepted_base_conns = frozenset(
            t
            for t in ontology.connection_types
            if self.accepts_connection_type(t)  # type: ignore[attr-defined]
        )
        inherited = ontology.permitted_relationships.filter_to(
            accepted_base_entities,
            accepted_base_conns,
        )
        return inherited | self.own_permitted_relationships | diagram_conn_rules  # type: ignore[attr-defined]

    def effective_entity_types(self, registry: ModuleRegistry | None = None) -> Mapping[EntityTypeName, EntityTypeInfo]:
        scope = self.concept_scope(registry)
        if isinstance(self.primary_ontology, _FreeOntologyType):  # type: ignore[attr-defined]
            candidates = dict(self.own_entity_types)  # type: ignore[attr-defined]
            if scope.entity_types is None or scope.entity_types:
                candidates.update(_resolve_registry(registry).all_entity_types())
            return scope.admitted_entity_types(candidates)
        ontology: OntologyModule = self.primary_ontology  # type: ignore[assignment]
        out = scope.admitted_entity_types(dict(ontology.entity_types))
        out.update(self.own_entity_types)  # type: ignore[attr-defined]
        return out

    def effective_connection_types(
        self, registry: ModuleRegistry | None = None
    ) -> Mapping[ConnectionTypeName, ConnectionTypeInfo]:
        scope = self.concept_scope(registry)
        if isinstance(self.primary_ontology, _FreeOntologyType):  # type: ignore[attr-defined]
            candidates = dict(self.own_connection_types)  # type: ignore[attr-defined]
            if scope.connection_types is None or scope.connection_types:
                candidates.update(_resolve_registry(registry).all_connection_types())
            return scope.admitted_connection_types(candidates)
        ontology: OntologyModule = self.primary_ontology  # type: ignore[assignment]
        out = scope.admitted_connection_types(dict(ontology.connection_types))
        out.update(self.own_connection_types)  # type: ignore[attr-defined]
        return out

    @functools.cached_property
    def ui_config(self) -> DiagramTypeUiConfig:
        """How this type presents itself, taken from the `ui:` block of its own `config.yaml`.

        A subclass that has to assemble its configuration from more than one source sets `_ui_config`
        in `__init__` and that wins; every other type is served from `_config` here rather than
        wiring up the same call itself. Reading it in one place is what makes the `ui:` contract
        real: while this defaulted to a title-cased type name, five types declared a label and
        description their config was never asked for, and shipped "Gsn" and "Uca Matrix" instead.
        """
        configured = getattr(self, "_ui_config", None)
        if isinstance(configured, DiagramTypeUiConfig):
            return configured
        default_label = str(self.name).replace("-", " ").title()  # type: ignore[attr-defined]
        config = getattr(self, "_config", None)
        if isinstance(config, Mapping):
            return diagram_type_ui_config_from_mapping(config, default_label=default_label)
        return DiagramTypeUiConfig(label=default_label, entity_search_filter=True)

    @property
    def body_is_rendered_from_diagram_entities(self) -> bool:
        """Types that declare their own entity types render from them; a type that keeps its nodes in
        `diagram-entities` without declaring them as types says so by overriding this."""
        return bool(self.ui_config.diagram_only_types)

    @property
    def diagram_format_version(self) -> int:
        """The stored format version this type writes, from its `config.yaml`; 1 where unstated."""
        config = getattr(self, "_config", None)
        return declared_format_version(config) if isinstance(config, Mapping) else FIRST_FORMAT_VERSION

    @property
    def structure(self) -> StructureDeclaration:
        """None, unless the type's ontology states it (a `structure:` block)."""
        return StructureDeclaration.empty()

    def structure_checks(self) -> Mapping[str, ModuleRuleCheck]:
        """No module checks, unless the type supplies them for the module rules it names."""
        return {}

    @property
    def rendering_options(self) -> tuple[RenderingOption, ...]:
        """None, unless the type offers ways a diagram of it may be drawn differently."""
        return ()

    @property
    def hosts_candidates(self) -> bool:
        """No, unless the type says so: a candidate is drawn only on a picture of the model as such."""
        return False

    @property
    def body_is_a_table(self) -> bool:
        """No, unless the type says so: a diagram is a picture."""
        return False

    @property
    def arranges_on_canvas(self) -> bool:
        """No, unless the type says so: the canvas arranges only a type whose picture it can read and keep."""
        return False

    @property
    def reading(self) -> ReadingOffer | None:
        """The relations the picture draws, unless the type says otherwise; nothing where it is a table."""
        return None if self.body_is_a_table else ALONG_DRAWN_RELATIONS

    @property
    def edits_content_on_canvas(self) -> bool:
        """Yes where the type declares how its content is arranged: its own content is then edited on its page by
        part commands, which the declaration governs — and, where it is also arranged on the canvas, laid out there
        in the same session."""
        return self.structure.arrangement is not None and not self.structure.content_is_projected

    @property
    def finishes_relation_notation(self) -> bool:
        """No, unless the type says so: a picture keeps the relation notation its renderer drew."""
        return False

    @property
    def picture_finish(self) -> PictureFinish | None:
        """None, unless the type says so: a picture is PlantUML's."""
        return None

    @property
    def portable_contents(self) -> PortableContents | None:
        """None, unless the type states what a portable file of one of its diagrams may carry."""
        return None

    def reading_legend(self, drawn: DrawnDiagram) -> DiagramLegend:
        """Nothing, unless the type explains the marks it draws."""
        del drawn
        return NO_LEGEND

    def own_shape_aliases(self, diagram_entities: object) -> Mapping[str, str]:
        """None, unless the type draws records it holds as shapes a layout places."""
        del diagram_entities
        return {}

    @property
    def restyles_by_attribute(self) -> bool:
        """No, unless the type says so: a reading restyles only the alias declarations a type's body draws."""
        return False

    @property
    def draws_occurrences(self) -> bool:
        """No, unless the type says so: a further drawing is a statement only a type that renders it may hold."""
        return False

    @property
    def held_relation_type(self) -> str:
        """None: a held relation states its type, unless the type says what one stating none is."""
        return ""

    def relation_label(self, diagram_entities: Mapping[str, object], relation: Mapping[str, object]) -> str:
        """The relation's own `label`, unless the type keeps the words on its line elsewhere."""
        del diagram_entities
        return str(relation.get("label") or "")

    @property
    def held_record_keys(self) -> frozenset[str]:
        """The declared diagram-only types; a type that keeps undeclared nodes says so by overriding this."""
        return frozenset(owned.entity_type for owned in self.ui_config.diagram_only_types)

    def write_guidance(self) -> DiagramTypeWriteGuidance:
        return DiagramTypeWriteGuidance(when_to_use="", when_not_to_use="")

    def build_context_extras(
        self,
        repo: Any,
        diagram_id: str,
        diagram_entities: dict[str, Any],
    ) -> dict[str, Any]:
        """This kind's own additions to a diagram-context read.

        Served under the response's ``type_extras``, never merged into the envelope: the envelope is
        a published contract with declared fields, and a hook that could add a key beside them made
        it a contract promising nothing.
        """
        return {}

    def read_diagram_extras(self, parsed_source: dict[str, Any]) -> dict[str, Any]:
        """This kind's own additions to a diagram read, served under ``type_extras``.

        For a key the envelope already declares, override the declared field instead — see
        :meth:`resolve_diagram_entities`. This hook used to serve both purposes, which is how a
        module came to be overwriting a declared field through the same channel it adds its own.
        """
        return {}

    def resolve_diagram_entities(
        self, parsed_source: dict[str, Any], diagram_entities: dict[str, Any]
    ) -> dict[str, Any] | None:
        """This kind's replacement for the read's declared ``diagram_entities``, or None to keep it.

        Separate from :meth:`read_diagram_extras` because it is a different job: this one fills in a
        field the surface declares, from somewhere only the module knows to look.
        """
        return None

    def diagram_verification_contributions(self) -> tuple:
        return ()

    def repository_verification_contributions(self) -> tuple:
        return ()

    def prepare_render_model(
        self, diagram_entities: dict[str, Any], candidate: Any = None
    ) -> dict[str, Any]:
        return diagram_entities


def _resolve_registry(registry: ModuleRegistry | None) -> ModuleRegistry:
    if registry is not None:
        return registry
    from src.infrastructure.app_bootstrap import get_module_registry  # noqa: PLC0415

    return get_module_registry()
