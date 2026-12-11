"""The one step every image path takes after PlantUML has drawn a diagram: finish the picture as the diagram states.

PlantUML stays the notation, and three things are done to its picture after it, in this order:

* **The type's own notation.** A diagram whose type finishes PlantUML's picture in a notation of its own
  (`picture_finish`) has that done first — the data-type type sets a card's header clear of its spot — and
  it may change only what the type's step names.
* **Relation notation.** A diagram whose type draws its relations in their declared notation
  (`finishes_relation_notation`) has each relation PlantUML drew otherwise corrected from the one notation
  declaration (`notation_correction`): its line ends and its dash style, and nothing else. This is the one
  exception to "an automatic diagram is PlantUML's picture byte for byte", and it is narrow by decision:
  PlantUML omits or conflates notation the ArchiMate standard defines — serving and triggering share an
  arrowhead, flow and influence share one, assignment has no ball — and a picture may be corrected there.
  No route, position, box or label is changed, and a picture none of whose relations needed it is handed
  back unchanged.
* **Layout.** A diagram with a layout is that picture composed again from the layout (`layout.composer`),
  which carries each relation's decorations, corrected or not, to where its line now ends.

Every path that produces an image of a stored diagram — the stored SVG and PNG, the lensed view, the
download, the canvas — asks here, so none of them can draw a diagram some other way, or forget to.
PlantUML's own picture is what the drawn-picture cache keeps (`plantuml_pictures`), so a picture recalled
from it is finished like one just drawn.

A PNG of a finished picture is rasterised from its SVG, at the density PlantUML's own PNG would have, since
PlantUML never draws the finished picture. A diagram type that draws its own SVG is rasterised the same
way, and for the same reason.

A picture that cannot be finished is drawn as PlantUML drew it, with a warning saying why: a diagram drawn
in its automatic arrangement, in PlantUML's notation, is still a true picture of it.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

from defusedxml.ElementTree import fromstring

from src.application.modeling.diagram_identities import StatedAlias
from src.application.modeling.diagram_layout_statement import DeclaresElementKinds, laid_out_diagram
from src.application.modeling.diagram_relation_notation import notated_relations
from src.application.repo_path_helpers import repository_drawn_in
from src.application.verification._verifier_rules_rendered_picture import DrawnForSource
from src.config.settings import plantuml_limit_size, render_dpi
from src.domain.diagrams.diagram_type_field import diagram_type_of
from src.domain.diagrams.layout.drawn_notation import NotatedRelation
from src.domain.diagrams.layout.laid_out_diagram import LaidOutDiagram
from src.domain.diagrams.layout.relation_without_route import said_of
from src.domain.ontology_representation.ontology_protocol import PictureFinish
from src.infrastructure.rendering.layout.composer import NotComposed, compose
from src.infrastructure.rendering.layout.notation_correction import with_declared_notation
from src.infrastructure.rendering.stated_aliases import aliases_stated_for
from src.infrastructure.rendering.svg_extent import declared_extent
from src.infrastructure.rendering.svg_to_png import draw_svg_to_png

if TYPE_CHECKING:
    from src.application.runtime_catalogs import RuntimeCatalogs

#: An opaque page, as every PlantUML PNG has: a transparent diagram PNG shows its black text on black in
#: any dark viewer, and the GSN legend disappeared that way.
PNG_BACKGROUND = "#FFFFFF"

#: The density PlantUML's SVG is drawn at.
_SVG_DPI = 96


#: What a picture of a laid-out diagram is told last, overriding whatever line routing came before.
_UNROUTED = "skinparam linetype polyline\n"

#: What a caller is told when a diagram that states a layout was drawn by the fallback.
DRAWN_WITHOUT_ORTHO = (
    "GraphViz could not route this diagram's lines at right angles, so it was drawn without them: "
    "the lines its layout does not state are squared from unrouted ones"
)


def without_ortho(prepared: str) -> str:
    """*prepared*, PlantUML told last to draw its lines unrouted: the fallback for a diagram drawn for a layout.

    GraphViz's orthogonal router crashes on nested clusters, shape-dependently, and PlantUML then draws
    its stack trace in place of the diagram, exiting 0. A diagram that states a layout needs PlantUML's
    picture for where its boxes are and how large each is, and the layout's own routes for its lines, so
    where the orthogonal draw crashes it is drawn again without ortho rather than not drawn at all. Only
    then: a line nothing moved keeps the course PlantUML drew (`routing.kept`), and an orthogonal course
    is the one worth keeping.
    """
    end = prepared.rfind("@enduml")
    return prepared + _UNROUTED if end < 0 else prepared[:end] + _UNROUTED + prepared[end:]


class NoCanvasSizeError(ValueError):
    """An SVG that states no size to rasterise it at."""


@dataclass(frozen=True)
class Finishing:
    """How a diagram's picture is finished after PlantUML: its type's own finishing, where it has one; the
    layout it is composed from, if it states one; and the declared notation of each relation it draws, where
    its type draws relations in theirs."""

    laid_out: LaidOutDiagram | None = None
    notated: Mapping[str, NotatedRelation] = field(default_factory=dict)
    own: PictureFinish | None = None

    @property
    def redraws(self) -> bool:
        """Whether the picture may be other than PlantUML's, so that a PNG of it is rasterised from its SVG."""
        return self.laid_out is not None or bool(self.notated) or self.own is not None

    def in_its_own_notation(self, plantuml_svg: str) -> tuple[str, list[str]]:
        """*plantuml_svg* finished by its type's own step, and its warnings; as drawn where the type has none."""
        return (plantuml_svg, []) if self.own is None else self.own(plantuml_svg)


#: The finishing of a picture no stored diagram states anything about: PlantUML's, as drawn.
AS_DRAWN = Finishing()


def stored_layout(diagram_path: Path, ontology: DeclaresElementKinds) -> LaidOutDiagram | None:
    """What the diagram stored at *diagram_path* is drawn from, or None for PlantUML's own arrangement."""
    from src.infrastructure.write.artifact_write.parse_existing import parse_diagram_file  # noqa: PLC0415

    return laid_out_diagram(
        parse_diagram_file(diagram_path).frontmatter, ontology, aliases_stated_for(diagram_path),
        repo_root=repository_drawn_in(diagram_path),
    )


def finishing_of(
    frontmatter: Mapping[str, object], catalogs: RuntimeCatalogs, stated_alias: StatedAlias, *,
    repo_root: Path | None = None,
) -> Finishing:
    """How the picture of the diagram *frontmatter* states is finished; its elements drawn under the aliases
    their records state (*stated_alias*)."""
    return Finishing(
        laid_out=laid_out_diagram(frontmatter, catalogs.ontology, stated_alias, repo_root=repo_root),
        notated=notated_relations(
            frontmatter, catalogs.ontology, catalogs.connections.relation_notation, stated_alias,
        ),
        own=catalogs.ontology.picture_finish(diagram_type_of(frontmatter)),
    )


def stored_finishing(diagram_path: Path, catalogs: RuntimeCatalogs) -> Finishing:
    """How the picture of the diagram stored at *diagram_path* is finished."""
    from src.infrastructure.write.artifact_write.parse_existing import parse_diagram_file  # noqa: PLC0415

    return finishing_of(
        parse_diagram_file(diagram_path).frontmatter, catalogs, aliases_stated_for(diagram_path),
        repo_root=repository_drawn_in(diagram_path),
    )


def _not_applied(composed: NotComposed) -> str:
    return f"Drawn in its automatic arrangement: its layout could not be applied ({composed.met})"


def composed_from(plantuml_svg: str, laid_out: LaidOutDiagram) -> tuple[str, list[str], bool]:
    """*plantuml_svg* composed from *laid_out*; a warning for what could not be done as the layout says;
    and whether the layout was applied — which it is where a relation alone was left without a route."""
    composed = compose(plantuml_svg, laid_out)
    if isinstance(composed, NotComposed):
        return plantuml_svg, [_not_applied(composed)], False
    return composed.svg, [said_of(composed.without_route)] if composed.without_route else [], True


def _composed(plantuml_svg: str, laid_out: LaidOutDiagram | None) -> tuple[str, list[str]]:
    if laid_out is None:
        return plantuml_svg, []
    composed, said, _applied = composed_from(plantuml_svg, laid_out)
    return composed, said


def finished_picture(plantuml_svg: str, finishing: Finishing) -> tuple[str, list[str]]:
    """*plantuml_svg* finished as *finishing* says — its relation notation corrected, then composed from its
    layout — or as much of that as can be done; and a warning for each step that could not."""
    own, unfinished = finishing.in_its_own_notation(plantuml_svg)
    corrected, uncorrected = with_declared_notation(own, finishing.notated)
    composed, uncomposed = _composed(corrected, finishing.laid_out)
    return composed, [*unfinished, *uncorrected, *uncomposed]


def png_like_plantuml(svg: str) -> bytes:
    """*svg* rasterised at the size PlantUML's PNG of it would have. Raises `RasteriseFailedError`.

    PlantUML renders at `render_dpi()` over its 96-dpi base (measured: PNG / SVG = 1.56 at 150 dpi),
    so the same scale gives the same picture density; the canvas is capped at PlantUML's own size limit.
    """
    extent = declared_extent(dict(fromstring(svg).attrib))
    if extent is None or extent[0] <= 0 or extent[1] <= 0:
        raise NoCanvasSizeError("the diagram's SVG declares no canvas size")
    scale, limit = render_dpi() / _SVG_DPI, plantuml_limit_size()
    width, height = (min(limit, max(1, round(edge * scale))) for edge in extent)
    return draw_svg_to_png(svg, width=width, height=height, background=PNG_BACKGROUND)


def drawn_for_source(plantuml_svg: str, loc: str) -> DrawnForSource:
    """What is drawn for the diagram stored at *loc*, given PlantUML's picture of it, and whether it is laid out.

    For the verifier, which judges the picture a reader sees: its relation notation finished, and a laid-out
    diagram's composed. A source that cannot be read as a diagram is PlantUML's; one whose layout cannot be
    applied is the corrected picture in its automatic arrangement, with what stood in the way.
    """
    from src.infrastructure.app_bootstrap import process_runtime_catalogs  # noqa: PLC0415

    try:
        finishing = stored_finishing(Path(loc), process_runtime_catalogs())
    except (OSError, UnicodeDecodeError, ValueError):
        return DrawnForSource(plantuml_svg)
    own, _unfinished = finishing.in_its_own_notation(plantuml_svg)
    corrected, _uncorrected = with_declared_notation(own, finishing.notated)
    if finishing.laid_out is None:
        return DrawnForSource(corrected)
    composed = compose(corrected, finishing.laid_out)
    if isinstance(composed, NotComposed):
        return DrawnForSource(corrected, layout_not_applied=composed.met)
    return DrawnForSource(composed.svg, laid_out=True, without_route=composed.without_route)
