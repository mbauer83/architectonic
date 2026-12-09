"""An unsaved composition drawn into the geometry an editor arranges, over the picture it starts from.

A diagram's editor and a candidate's both draw the same thing: a composition (`DiagramComposition`) with the
elements and relations an edit session proposes, laid over the frontmatter of the picture the session opened
on. For a diagram that is the stored diagram; for a candidate it is where the candidate's picture starts
(`candidates.picture`). One drawing, so the two editors cannot come to draw a session differently.

A composition that draws nothing is the empty picture, not a refusal: PlantUML has no picture of nothing to
read, and an editor opening on a candidate that holds nothing yet still needs a canvas to start on.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

from src.application.runtime_catalogs import RuntimeCatalogs
from src.domain.artifact_id import stable_id
from src.domain.diagrams.authored_groupings import with_grouping_ids
from src.domain.diagrams.rendering_options import stated_options
from src.infrastructure.diagram_composition import render_composition
from src.infrastructure.picture_reading.proposals import GeometryPreviewBody
from src.infrastructure.rendering.layout.diagram_geometry import empty_geometry, geometry_response
from src.infrastructure.rendering.layout.empty_boxes import with_empty_boxes


def draws_nothing(body: GeometryPreviewBody) -> bool:
    """Whether *body* draws no element at all, the model's or a proposed one."""
    return not body.entity_ids and not body.proposed_elements


def previewed_geometry(
    body: GeometryPreviewBody, base: Mapping[str, object], *, artifact_id: str, repo: Any, root: Path,
    catalogs: RuntimeCatalogs, previous: frozenset[str] = frozenset(),
    lensed: Callable[[str], str] | None = None, restyle: Callable[[str], str] | None = None,
) -> dict[str, Any]:
    """*body* drawn over the frontmatter *base*; *previous* are the instances the picture already placed.

    *lensed* turns the composed body into the one a reader's lens draws, *restyle* restyles it as drawn.
    Raises ValueError where a proposal or the picture cannot be drawn.
    """
    if draws_nothing(body):
        return empty_geometry(artifact_id, body.name)
    elements, relations = body.proposals(catalogs, repo)
    # Drawn with the diagram's options and the session's laid over them; a box switch the session turned is
    # applied to its groupings, which the answer carries back so the session edits the boxes the save writes.
    # A session that adopted them states the options they were written under (`switches_from`), and a switch
    # turns from those.
    stored = stated_options(base)
    composed = render_composition(
        body, repo=repo, repo_root=root, proposed_entities=elements, proposed_connections=relations,
        stored_options=stored, switches_from=stored,
    )
    # Identified as the save identifies them, so that every box the picture draws is addressed by the id its
    # grouping will have: one not identified leaves every box of the picture without its key.
    groupings = composed.authored_groupings
    if groupings is not None:
        groupings = with_grouping_ids(groupings, diagram_id=stable_id(artifact_id))
    frontmatter = {**base, **composed.statements(body), "authored-groupings": groupings}
    puml = lensed(composed.puml) if lensed else composed.puml
    # A box the session keeps though it holds nothing is drawn for its editor; the save leaves it out.
    geometry = with_empty_boxes(geometry_response(
        puml, artifact_id, frontmatter, root, catalogs.ontology, generated=True,
        arrangement=body.arrangement, previous=previous, restyle_prepared=restyle, proposed=elements,
    ), groupings, body.arrangement)
    switched = composed.boxes.written_down or composed.boxes.replaced
    return {**geometry, "authored_groupings": groupings, **composed.boxes.answer()} if switched else geometry
