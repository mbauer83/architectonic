"""One diagram's attribute panel, as the reading surface serialises it.

Its own module for the reason `_search_hits.py` is one: a router holds what a request handler reaches
for, and this is a mapping from a domain answer to display fields. It has one arm per offered facet, so
it grows whenever the panel learns a new one — and it grew `viewpoints/router.py` past the
source-length policy doing exactly that, on the commit that introduced it.

The keys are the wire contract's, which is `DiagramAttributePanelResponse`. Nothing is decided here:
which attributes are offered, what each is declared to be and which can take a colour are the
application layer's answers, and this turns them into JSON.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException

from src.application.runtime_catalogs import RuntimeCatalogs
from src.application.viewpoints.diagram_attribute_panel import AttributeOffer, DiagramAttributeOffers
from src.domain.viewpoints.viewpoint_style_values import (
    ATTRIBUTE_GRADIENTS,
    graded_colors,
)
from src.infrastructure.rest.contracts.viewpoint_projection import DiagramAttributePanelResponse
from src.infrastructure.rest.routers import state as s
from src.infrastructure.rest.routers._openapi import READ_RESPONSES, TAG_VIEWPOINTS
from src.infrastructure.rest.routers.viewpoints._freshness import (
    fresh_viewpoints_runtime_catalogs_dependency,
)


def _attribute_to_dict(attribute: AttributeOffer) -> dict[str, Any]:
    return {
        "name": attribute.name,
        "declared_type": attribute.declared_type,
        "colour": attribute.colour,
        "values": list(attribute.values),
        "present_on": attribute.present_on,
        "unset_value": attribute.unset_value,
        # Every gradient's answer, from the one derivation the picture also uses. A control deriving
        # its own swatches is a second opinion about the colouring it is the key to.
        "colour_by_gradient": {
            gradient: dict(
                graded_colors(attribute.values, unset=attribute.unset_value, gradient=gradient)
            )
            for gradient in ATTRIBUTE_GRADIENTS
        } if attribute.values else {},
    }


def _offered_gradients() -> list[str]:
    """The gradient names in declared order — each base gradient, then each reverse.

    Declared order rather than sorted: it groups a gradient with its own reverse and puts the default
    first, which alphabetical does neither of.
    """
    return list(ATTRIBUTE_GRADIENTS)


def attribute_panel_to_dict(
    offers: DiagramAttributeOffers, *, can_explain: bool, restyles: bool,
) -> dict[str, Any]:
    """The whole panel: what reads across the diagram, then one entry per (type, specialization).

    The order is the application layer's and is preserved rather than re-sorted here — it sorts so the
    answer is stable, and a second sort at the edge would be a second opinion about it.
    """
    return {
        "drawn": offers.drawn,
        "shared": [
            {"attribute": _attribute_to_dict(offer.attribute), "on_rows": list(offer.on_rows)}
            for offer in offers.shared
        ],
        "disputed": list(offers.disputed),
        "can_explain_notation": can_explain,
        "restyles_by_attribute": restyles,
        "gradients": _offered_gradients(),
        "types": [
            {
                "entity_type": offer.entity_type,
                "specialization": offer.specialization,
                "drawn": offer.drawn,
                "attributes": [_attribute_to_dict(attribute) for attribute in offer.attributes],
            }
            for offer in offers.types
        ],
    }


def _can_explain(diag_rec: Any, repo_root: Path, catalogs: RuntimeCatalogs) -> bool:
    """Whether a legend for this diagram would say anything.

    Asked here so the surface can withhold the control rather than offer one that does nothing: a
    diagram whose type draws nothing it explains has no notation to explain, and a reader cannot tell
    a legend that says nothing from one that failed.

    Asked of the diagram's type with the same assembly the picture's legend is drawn from
    (`reading_legend`), over the stored body as no reading restyles it.
    """
    from src.application.viewpoints.diagram_reading_lens import ReadingLens  # noqa: PLC0415
    from src.infrastructure.picture_reading.reading_legend import drawn_diagram, legend_of  # noqa: PLC0415
    from src.infrastructure.write.artifact_write.parse_existing import parse_diagram_file  # noqa: PLC0415

    if not diag_rec.path.exists():
        return False
    _, registry, _ = s.get_write_deps(catalogs)
    body = parse_diagram_file(diag_rec.path).puml_body
    drawn = drawn_diagram(
        dict(diag_rec.extra), authored=body, shown=body, lens=ReadingLens(legend=True), registry=registry,
        catalogs=catalogs, repo_root=repo_root,
    )
    return legend_of(diag_rec.diagram_type or "", drawn, catalogs).explains_anything


def register_attribute_panel_route(router: APIRouter) -> None:
    @router.get("/api/diagrams/{artifact_id}/attribute-panel", tags=[TAG_VIEWPOINTS],
        summary="What a diagram's entities can be coloured by and print", response_model=DiagramAttributePanelResponse,
        responses=READ_RESPONSES)
    def get_diagram_attribute_panel(
        artifact_id: str,
        catalogs: RuntimeCatalogs = Depends(fresh_viewpoints_runtime_catalogs_dependency),
    ) -> dict[str, object]:
        """The reading panel for one diagram: its types, and what their attributes allow.

        Assembled by the application layer, not here. This resolves the diagram, hands over the entities
        it places and the catalogues that know what a type declares, and serialises the answer — the same
        division the projection route keeps, and for the reason cycle 3's survey gives: a domain rule
        assembled in a router is a second assembly of it.
        """
        from src.application.viewpoints.diagram_attribute_panel import offers_for_diagram  # noqa: PLC0415
        from src.application.viewpoints.placed_occurrences import resolve_placed_entities  # noqa: PLC0415

        repo = s.get_repo()
        diag_rec = repo.get_diagram(artifact_id)
        if diag_rec is None:
            raise HTTPException(404, f"Diagram not found: {artifact_id!r}")
        repo_root = s.maybe_engagement_root()
        if repo_root is None:
            raise HTTPException(500, "Repository not initialized")
        _, registry, _ = s.get_write_deps(catalogs)
        placed = resolve_placed_entities(dict(diag_rec.extra), registry)
        # A type whose body a reading cannot restyle is offered no attribute: colouring and printing would
        # change nothing in its picture (`DiagramTypeModule.restyles_by_attribute`). What it draws is still
        # counted, so the panel does not say it draws nothing.
        restyles = catalogs.ontology.restyles_by_attribute(diag_rec.diagram_type or "")
        offers = offers_for_diagram(
            placed,
            repo_root,
            specialization_catalog=catalogs.specializations,
            profile_registry=catalogs.profiles,
        ) if restyles else DiagramAttributeOffers(shared=(), types=(), drawn=len(placed))
        return attribute_panel_to_dict(
            offers, can_explain=_can_explain(diag_rec, repo_root, catalogs), restyles=restyles,
        )
