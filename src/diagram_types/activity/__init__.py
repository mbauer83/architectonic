from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any

from src.diagram_types._base import DiagramTypeBase
from src.diagram_types._ontology_loader import load_diagram_ontology
from src.diagram_types.activity._legend import activity_legend
from src.diagram_types.activity._module_rules import session_overdrawn_steps, session_unexpressed_returns
from src.diagram_types.activity._portable import ACTIVITY_PORTABLE_CONTENTS
from src.diagram_types.activity._reading import ACTIVITY_READING
from src.diagram_types.activity._step_graph import arm_label
from src.diagram_types.activity.renderer import ActivityPumlRenderer
from src.domain.diagrams.diagram_entities_schema import derive_diagram_entities_schema
from src.domain.diagrams.diagram_ontology_loader import DiagramOntology
from src.domain.diagrams.diagram_ontology_merge import merge_ontology_into_diagram_only_types
from src.domain.diagrams.diagram_type_config import puml_notes_from_config
from src.domain.diagrams.legend import DiagramLegend, DrawnDiagram
from src.domain.diagrams.portable_contents import PortableContents
from src.domain.diagrams.reading_offer import ReadingOffer
from src.domain.diagrams.structure.declaration import ModuleRuleCheck, StructureDeclaration
from src.domain.modules.bridges import BridgeDeclaration
from src.domain.modules.module_types import ConnectionTypeName, DiagramTypeName, EntityTypeName, FreeOntology
from src.domain.ontology_representation.ontology_protocol import (
    DiagramRenderer,
    DiagramTypeModule,
    DiagramTypeWriteGuidance,
    diagram_type_ui_config_from_mapping,
    element_classes_from_config,
)
from src.domain.ontology_representation.ontology_types import ConnectionTypeInfo, ElementClassInfo, EntityTypeInfo
from src.domain.relationships.permitted_relationships import PermittedRelationshipSet
from src.domain.yaml_documents import parse_yaml

_OWN_ENTITY_TYPES: dict[EntityTypeName, EntityTypeInfo] = {}


def _load_config(package_dir: Path) -> dict[str, Any]:
    config_path = package_dir / "config.yaml"
    with config_path.open(encoding="utf-8") as handle:
        return parse_yaml(handle) or {}


class _ActivityDiagramType(DiagramTypeBase):
    def __init__(self, config: dict[str, Any], ontology: DiagramOntology) -> None:
        self._ontology = ontology
        merged_config = merge_ontology_into_diagram_only_types(config, ontology)
        self._config = merged_config
        self._name = DiagramTypeName(str(config["name"]))
        self._element_classes = element_classes_from_config(config)
        self._ui_config = diagram_type_ui_config_from_mapping(
            merged_config,
            default_label="Activity Diagram",
        )
        self._renderer = ActivityPumlRenderer(config)

    @property
    def element_classes(self) -> dict[str, ElementClassInfo]:
        return self._element_classes

    @property
    def name(self) -> DiagramTypeName:
        return self._name

    @property
    def primary_ontology(self):  # type: ignore[override]
        return FreeOntology

    @property
    def own_entity_types(self) -> dict[EntityTypeName, EntityTypeInfo]:
        return _OWN_ENTITY_TYPES

    @property
    def own_connection_types(self) -> dict[ConnectionTypeName, ConnectionTypeInfo]:
        return dict(self._ontology.connection_types)

    @property
    def own_permitted_relationships(self) -> PermittedRelationshipSet:
        return self._ontology.permitted_relationships

    @property
    def bridges(self) -> tuple[BridgeDeclaration, ...]:
        return self._ontology.bridges

    @property
    def structure(self) -> StructureDeclaration:
        return self._ontology.structure

    def structure_checks(self) -> Mapping[str, ModuleRuleCheck]:
        """W049 and W050 over a canvas session's content: what the drawing cannot express, and what it overdraws."""
        return {"W049": session_unexpressed_returns, "W050": session_overdrawn_steps}

    @property
    def reading(self) -> ReadingOffer:
        return ACTIVITY_READING

    @property
    def portable_contents(self) -> PortableContents:
        return ACTIVITY_PORTABLE_CONTENTS

    def reading_legend(self, drawn: DrawnDiagram) -> DiagramLegend:
        return activity_legend(drawn)

    def relation_label(self, diagram_entities: Mapping[str, object], relation: Mapping[str, object]) -> str:
        return arm_label(diagram_entities, relation)

    @property
    def renderer(self) -> DiagramRenderer:
        return self._renderer

    def diagram_verification_contributions(self) -> tuple:
        from src.diagram_types.activity._contributions import (  # noqa: PLC0415
            CYCLE_REFUSAL_CONTRIBUTION,
            EDGE_COLLISION_CONTRIBUTION,
            MERGE_TARGET_CONTRIBUTION,
            OVER_DRAWN_STEP_CONTRIBUTION,
            STEP_COVERAGE_CONTRIBUTION,
        )

        return (
            STEP_COVERAGE_CONTRIBUTION,
            MERGE_TARGET_CONTRIBUTION,
            EDGE_COLLISION_CONTRIBUTION,
            CYCLE_REFUSAL_CONTRIBUTION,
            OVER_DRAWN_STEP_CONTRIBUTION,
        )

    def write_guidance(self) -> DiagramTypeWriteGuidance:
        g: dict[str, Any] = self._config.get("guidance") or {}
        own_types = self._ui_config.diagram_only_types
        ab = self._ontology.allowed_bindings
        return DiagramTypeWriteGuidance(
            when_to_use=str(g.get("when_to_use") or ""),
            when_not_to_use=str(g.get("when_not_to_use") or ""),
            diagram_entities_schema=derive_diagram_entities_schema(own_types),
            own_entity_types=own_types,
            puml_notes=puml_notes_from_config(self._config),
            allowed_bindings=ab if not ab.is_empty() else None,
        )


_PACKAGE_DIR = Path(__file__).parent
_config = _load_config(_PACKAGE_DIR)
_ontology = load_diagram_ontology(_PACKAGE_DIR / "ontology.yaml")
module: DiagramTypeModule = _ActivityDiagramType(_config, _ontology)
