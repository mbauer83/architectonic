"""Helpers for config-backed ArchiMate diagram types."""

from __future__ import annotations

from pathlib import Path

from src.diagram_types._config_type import _ConfiguredOntologyDiagramType, _load_config, _load_ontology_module
from src.domain.diagrams.legend import DiagramLegend, DrawnDiagram
from src.domain.diagrams.rendering_options import RenderingOption
from src.domain.ontology_representation.ontology_protocol import (
    DiagramRenderer,
    DiagramTypeModule,
    DiagramTypeWriteGuidance,
)


class _ConfiguredArchimateDiagramType(_ConfiguredOntologyDiagramType):
    @property
    def hosts_candidates(self) -> bool:
        """An ArchiMate view draws the model's elements and relations, which a candidate's operations change."""
        return True

    @property
    def arranges_on_canvas(self) -> bool:
        """An ArchiMate view is arranged on the canvas: its layout is read from PlantUML's picture and kept."""
        return True

    @property
    def draws_occurrences(self) -> bool:
        """An ArchiMate view may draw an element again, and label any drawing on its own."""
        return True

    @property
    def restyles_by_attribute(self) -> bool:
        """An ArchiMate view declares each element it draws by its alias, which a reading colours and prints on."""
        return True

    @property
    def finishes_relation_notation(self) -> bool:
        """An ArchiMate view draws each relation in the standard's notation, which PlantUML cannot always express."""
        return True

    def reading_legend(self, drawn: DrawnDiagram) -> DiagramLegend:
        """The view's element-kind colours, shapes, glyphs, relation lines and nesting, as its body draws them."""
        from src.infrastructure.rendering.diagram_legend_for_reading import (  # noqa: PLC0415
            archimate_reading_legend,
        )

        return archimate_reading_legend(drawn)

    @property
    def rendering_options(self) -> tuple[RenderingOption, ...]:
        """Which way the view reads, and how an element's type is marked — by default as the deployment says."""
        from src.infrastructure.rendering.generic_puml_renderer import (  # noqa: PLC0415
            deployment_archimate_rendering_options,
        )

        return deployment_archimate_rendering_options()

    @property
    def renderer(self) -> DiagramRenderer:
        from src.infrastructure.rendering.archimate_puml_renderer import ArchimatePumlRenderer  # noqa: PLC0415

        return ArchimatePumlRenderer(self._config)

    def write_guidance(self) -> DiagramTypeWriteGuidance:
        base = super().write_guidance()
        return DiagramTypeWriteGuidance(
            when_to_use=base.when_to_use,
            when_not_to_use=base.when_not_to_use,
            accepted_domains=base.accepted_domains,
            diagram_entities_schema=base.diagram_entities_schema,
            own_entity_types=base.own_entity_types,
            puml_notes=(
                "ArchiMate connection descriptions are hidden by default."
                " Only render selected connection text when the diagram explicitly opts in.",
                "For manual PUML, keep model selectability by using real model entity aliases as arrow endpoints."
                " Explicit arrows are selectable based on endpoint alias matching regardless of label text"
                " — stereotype prefixes like <<serving>> are not required and should be omitted for cleaner diagrams."
                " Use --> for serving relations and -- for association relations.",
                "Correcting what a diagram claims to draw: entity_ids and connection_ids passed"
                " TOGETHER WITH puml replace the recorded lists — passing them states the set. Omit"
                " them and the lists are inferred from the body, and that inference is deliberately"
                " conservative: a stored reference is dropped only where the body positively"
                " contradicts it. A hand-laid body draws plain arrows with no stereotype, so no arrow"
                " can be attributed to one relation, so nothing is contradicted and nothing is"
                " dropped. That is why a view re-cut to a narrower scope keeps the wider view's"
                " references until you state the new set. artifact_verify names each wrong entry"
                " (W307). On a manual-layout diagram, pass connection_ids beside"
                " puml='auto-sync': the body is kept exactly as it is and only the lists change,"
                " which is the way to correct them without resending a hand-laid layout. A sync"
                " that regenerates the body refuses a stated set, because that body decides its"
                " own references.",
                "For ArchiMate diagrams, diagram_connections may be used as per-diagram connection annotation"
                " metadata keyed by model connection artifact_id. Supported opt-in keys are artifact_id"
                " (or connection_id), include_description, include_multiplicity, and label."
                " The show_stereotype key is not needed since stereotype text is not required for selectability.",
                "For additional occurrences of an already included model entity, add"
                " diagram_entities.occurrence[] items with id and backing_entity_id. The id is the"
                " occurrence identity; backing_entity_id is the model entity to render again. visual_role"
                " is optional human-readable metadata, not the occurrence identifier.",
                "To label an instance differently on this diagram alone, set"
                " diagram_entities.display_labels to a mapping of instance id to label, where the instance"
                " id is the entity's artifact_id for its base instance or the occurrence id for a further"
                " one. The model entity keeps its name; the label applies to this diagram only, and an"
                " absent entry means the element's own label.",
            ),
        )


def load_archimate_diagram_type(package_dir: Path) -> DiagramTypeModule:
    config = _load_config(package_dir)
    ontology_name = str(config.get("ontology") or "").strip()
    if not ontology_name:
        raise ValueError(f"Diagram type config at {package_dir / 'config.yaml'} must define an 'ontology' package")
    return _ConfiguredArchimateDiagramType(config, _load_ontology_module(ontology_name))
