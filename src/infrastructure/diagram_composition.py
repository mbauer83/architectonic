"""A diagram composition — what a diagram draws — rendered, and a diagram replaced with it: one save.

What the REST diagram routes (preview, create, replace) and the MCP canvas save share: the body that
states a composition, the one rendering of it, the layout a replacement stores (its whole block, or a
patch reconciled with the new membership, D12), and the replacement itself, with any model commands in
the same staged write. Here, below both transports, so the two cannot come to save a canvas differently.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from pathlib import Path
from typing import TYPE_CHECKING, Any, Self, TypedDict

from pydantic import BaseModel, ConfigDict, Field, PrivateAttr, model_validator

from src.application.modeling.diagram_layout_statement import DeclaresElementKinds
from src.application.runtime_catalogs import RuntimeCatalogs
from src.domain.artifact_id import stable_conn_id
from src.domain.diagrams.grouping_intents import DeleteGrouping, Nest, Unnest, regrouped
from src.domain.diagrams.layout.arrange_intents import read_intents
from src.domain.diagrams.layout.layout_block import LAYOUT_KEY, read_layout
from src.domain.diagrams.rendering_options import stated_options
from src.domain.ontology_representation.artifact_types import ConnectionRecord, EntityRecord
from src.infrastructure.artifact_home_wire import Rehomeable
from src.infrastructure.composition_box_switching import composition_switching
from src.infrastructure.diagram_layout_reconciliation import LayoutChange, reconciled_source_and_layout
from src.infrastructure.diagram_layout_wire import LayoutPatch, RegroupIntent, stated_intents
from src.infrastructure.diagram_part_wire import DiagramPartCommand
from src.infrastructure.diagram_transport_rows import extract_conn_bindings, split_diagram_entities
from src.infrastructure.purpose_lines_wire import StatesPurposeLines, entries_as_stated
from src.infrastructure.rendering.diagram_selection import resolve_diagram_selection
from src.infrastructure.rendering.layout.box_switching import BoxSwitching
from src.infrastructure.write.artifact_write.boundary import assert_engagement_write_root
from src.infrastructure.write.artifact_write.canvas_commands import CanvasCommand
from src.infrastructure.write.artifact_write.diagram_recorded_entities import left_by_a_restated_member_list
from src.infrastructure.write.artifact_write.parse_existing import ParsedDiagram, parse_diagram_file
from src.infrastructure.write.artifact_write.types import WriteResult

if TYPE_CHECKING:
    from src.domain.modules.catalogs import DiagramTypeCatalog


class CompositionRefused(ValueError):
    """A composition the caller has to correct, naming the field at fault."""

    def __init__(self, message: str, *, field: str) -> None:
        super().__init__(message)
        self.field = field


class DiagramNotStored(ValueError):
    """The diagram a replacement names is not stored."""


class _Body(BaseModel):
    """`extra="forbid"`, and no identity field: identity is in the path, and a body that also
    accepted it would give the caller two places to say which diagram they meant."""

    model_config = ConfigDict(extra="forbid")


class DiagramComposition(BaseModel):
    """What a diagram draws, declared once for every surface that renders one.

    Preview, create and replace all render the *same* picture, so the fields describing it belong in
    one place. They were declared three times, and the cost showed: `authored_groupings` reached
    create and replace while preview kept its own copy of the field list, so a diagram's custom boxes
    appeared in the written diagram and never in the preview of it. A preview missing a field is a
    picture of a diagram the write will not make, which is worse than no preview at all.

    Fields the *operation* decides — a version, a status, whether it is a dry run — stay on the body
    that decides them. This carries only what ends up in the picture.
    """

    diagram_type: str
    name: str
    entity_ids: list[str]
    connection_ids: list[str]
    diagram_entities: dict[str, Any] | None = None
    authored_groupings: list[dict[str, Any]] | None = None
    #: Nest, unnest and delete-grouping intents (as the arrange route takes them), applied to
    #: `authored_groupings` as the body is read: what an editor kept of moving elements into and out of the
    #: diagram's own boxes and of deleting one,
    #: compiled by the one grouping compiler (`grouping_intents.regrouped`). Applied here, every surface
    #: that renders or writes a composition reads the same groupings, and none can forget the intents.
    grouping_intents: list[RegroupIntent] | None = None
    rendering_options: dict[str, str] | None = Field(default=None, description=(
        "Values for the rendering options the diagram type offers (served with its structure), by option name. "
        "Absent keeps a stored diagram's own; on a replacement, values are laid over the stored ones. An option "
        "whose values are `automatic` and `own` is a box switch: `own` hands the boxes of that kind drawn now "
        "over to the diagram as its own groupings — none is removed and the picture does not change — so that "
        "they can be renamed, deleted and nested; `automatic` replaces those groupings with computed boxes and "
        "keeps every box an author drew. The answer names them "
        "(boxes_written_down, boxes_replaced), and a dry run or a preview answers the same without writing."))
    switches_from: dict[str, str] | None = Field(default=None, description=(
        "The rendering options the stated groupings were written under, where those are not the stored "
        "diagram's: an editor that turned a box switch off, took the boxes a preview or dry run answered "
        "(authored_groupings) and changed them states the switch as it left it here, so the write does not write "
        "the computed boxes down a second time over a box the editor deleted. Laid over the stored diagram's "
        "options, or a new diagram's defaults. A box switch turned off between these and rendering_options writes "
        "the boxes drawn now down as the diagram's own; one turned on gives them back (answered as "
        "boxes_written_down and boxes_replaced)."))
    #: The boxes the grouping intents changed the members of: their stored placement no longer fits, so a
    #: replacement fits them again round their members, as the arrange route does.
    _refit: frozenset[str] = PrivateAttr(default_factory=frozenset)

    @model_validator(mode="after")
    def _regrouped(self) -> Self:
        """The groupings after the intents, in order; refuses one that cannot apply, saying why.

        Moving instances between groupings and deleting a grouping are taken here, in the order an editing
        session made them; creating a grouping, and any intent that states geometry, is the arrange route's.
        """
        if not self.grouping_intents:
            return self
        groupings: list[object] = list(self.authored_groupings or [])
        refit: set[str] = set()
        for intent in read_intents(stated_intents(self.grouping_intents)):
            if not isinstance(intent, Nest | Unnest | DeleteGrouping):
                kind = type(intent).__name__
                raise ValueError(
                    f"A composition takes nest, unnest and delete_grouping intents only; {kind} is the arrange "
                    "route's."
                )
            # No grouping is created here, so no grouping id is seeded from the diagram's. A box the session
            # empties stays in the composition: its editor draws it, and the write leaves it out.
            result = regrouped(intent, groupings, diagram_id="", keeps_emptied=True)
            groupings, refit = [*result.groupings], refit | result.refit | result.removed
        self.authored_groupings = [dict(grouping) for grouping in groupings if isinstance(grouping, dict)]
        self.grouping_intents = None
        self._refit = frozenset(refit)
        return self

    @property
    def refit(self) -> frozenset[str]:
        """The boxes whose members the grouping intents changed."""
        return self._refit

    def identified(self, *, catalog: DiagramTypeCatalog, stored_frontmatter: Mapping[str, object] | None) -> Self:
        """This composition with each new workspace-scoped element given its id, before anything is drawn.

        The write identifies what it stores in any case; a composition is identified first because it is
        *drawn* first, and a body drawn from a temporary id names the element by an alias the stored
        frontmatter no longer has. *stored_frontmatter* is the diagram being replaced (None for a new one):
        the ids it holds are kept. References in the transport-only `_connections` follow the allocation.
        """
        from src.infrastructure.write.artifact_write.diagram_elements import identified_elements  # noqa: PLC0415

        if self.diagram_entities is None:
            return self
        try:
            stated = identified_elements(
                diagram_type=self.diagram_type, entities=self.diagram_entities, connections=None, bindings=None,
                catalog=catalog, stored_frontmatter=stored_frontmatter,
            )
        except ValueError as exc:  # an upload the normaliser refuses is the caller's to correct
            raise CompositionRefused(str(exc), field="diagram_entities") from exc
        return self.model_copy(update={"diagram_entities": stated.entities})


#: What `layout_automatic` says, on the replacement and on the patch that saves a session as one.
LAYOUT_AUTOMATIC = (
    "true sets the stored layout aside first: the diagram returns to automatic layout, and a layout_patch "
    "stated beside it applies to the picture PlantUML draws, taken over whole."
)


def each_path(changed: Callable[[Path], None]) -> Callable[[Path | list[Path]], None]:
    """*changed* told of one file, or of every file a staged commit published: what `replace_diagram` reports to."""
    def told(paths: Path | list[Path]) -> None:
        for path in paths if isinstance(paths, list) else [paths]:
            changed(path)

    return told


class DiagramReplacement(DiagramComposition, _Body, Rehomeable, StatesPurposeLines):
    """A diagram replaced whole: its composition, its layout, and the model commands saved with it."""

    commands: list[CanvasCommand | DiagramPartCommand] = Field(
        default_factory=list,
        description=(
            "Edits saved in the same write as the diagram. Model edits: model.element.create / rename / edit / "
            "delete, model.relation.create / edit. Edits of the diagram's own content: diagram.part.create / "
            "edit / remove / move / connect / disconnect and diagram.subpart.create / edit / remove / move, "
            "applied in order to diagram_entities as stated (the stored diagram's where it is absent), each "
            "under the diagram type's declared rules. All land or none do."
        ),
    )
    #: The whole layout block to store. Absent keeps the diagram's own; an empty object removes it
    #: and returns the diagram to PlantUML's arrangement with nothing else changed.
    layout: dict[str, Any] | None = None
    #: Instead of a whole block: entries of the layout patch (as `PATCH …/layout` takes them), applied to
    #: the stored layout in the same write that changes the membership, which then drops whatever names
    #: what the diagram no longer holds (D12). So the stored layout always matches the body written.
    layout_patch: LayoutPatch | None = None
    layout_automatic: bool = Field(default=False, description=LAYOUT_AUTOMATIC)
    manual_layout: bool | None = Field(
        default=None,
        description=(
            "false gives a manual-layout diagram's hand-written body up: the body is generated from the "
            "composition from then on, and the diagram can be laid out. Absent keeps the diagram's own."
        ),
    )
    base_revision: str | None = Field(default=None, description=(
        "The diagram's `revision` as read. One changed since is not written over: the replacement is refused "
        "(409), naming what changed. Absent writes over whatever the diagram holds now."))
    version: str | None = None
    status: str | None = None
    tlp: str | None = None
    viewpoint: dict[str, Any] | None = None
    dry_run: bool = True

    def stated_viewpoint(self) -> StatedViewpoint:
        """The viewpoint as an edit argument: omitted keeps the diagram's own, a stated null clears it."""
        return {"viewpoint": self.viewpoint} if "viewpoint" in self.model_fields_set else {}


class StatedViewpoint(TypedDict, total=False):
    viewpoint: dict[str, Any] | None


@dataclass(frozen=True)
class RenderedComposition:
    """One composition, resolved and rendered — the same way for every surface that shows it."""

    entities: list[Any]
    connections: list[Any]
    entity_ids_used: list[str]
    connection_ids_used: list[str]
    diagram_entities: dict[str, Any] | None
    diagram_connections: list[dict[str, Any]] | None
    conn_bindings: list[dict[str, Any]]
    puml: str
    #: The groupings the picture draws and a write stores: the composition's, with its box switches applied.
    boxes: BoxSwitching = BoxSwitching([])
    #: Whether the composition states its groupings at all: a write stores None as "keep the stored ones".
    states_groupings: bool = False

    @property
    def authored_groupings(self) -> list[dict[str, object]] | None:
        return self.boxes.groupings if self.states_groupings or self.boxes.groupings else None

    def statements(self, body: DiagramComposition) -> dict[str, Any]:
        """The membership and grouping declarations that key the rendered picture."""
        return {
            "name": body.name, "diagram-type": body.diagram_type,
            "entity-ids-used": self.entity_ids_used, "connection-ids-used": self.connection_ids_used,
            "diagram-entities": self.diagram_entities, "connections": self.diagram_connections,
            "authored-groupings": self.authored_groupings, "bindings": self.conn_bindings,
        }


def render_composition(
    body: DiagramComposition, *, repo: Any, repo_root: Path,
    proposed_entities: tuple[EntityRecord, ...] = (), proposed_connections: tuple[ConnectionRecord, ...] = (),
    stored_options: Mapping[str, str] | None = None, switches_from: Mapping[str, str] | None = None,
) -> RenderedComposition:
    """Resolve a composition and render it, once, for preview and for both writes.

    The three surfaces used to assemble this themselves, and drifted twice over: preview never passed
    `authored_groupings`, so custom boxes were invisible until the write; and preview rendered with
    connection *bindings* still attached while the writes stripped them first, so the two were not
    rendering the same input either. A preview is only worth having if it is the write's own picture.

    Drawn with the rendering options the composition states, laid over *stored_options* — those of the diagram
    it replaces. *switches_from* are the options a write changes from — the stored diagram's, or none for a new
    one, with those the composition says its groupings were written under laid over them — and the box switches
    it turns are applied to the groupings (`box_switching`); None draws the composition as it states its
    groupings, switching nothing.
    """
    from src.infrastructure.icons.diagram_icons import DiagramIconSource  # noqa: PLC0415
    from src.infrastructure.icons.library_source import LibraryIconSource  # noqa: PLC0415
    from src.infrastructure.rendering.diagram_builder import generate_puml_body  # noqa: PLC0415
    from src.infrastructure.write.artifact_write.diagram_body_preparation import with_icons_prepared  # noqa: PLC0415

    entities, connections, entity_ids_used, connection_ids_used = resolve_diagram_selection(
        repo, body.entity_ids, body.connection_ids
    )
    entities.extend(proposed_entities)
    # A draft can change the annotations on an already selected model relation.
    # Preserve its position and its identity in the drawing, as in the eventual write.
    proposals = {stable_conn_id(c.artifact_id): c for c in proposed_connections}
    connections = [proposals.pop(stable_conn_id(c.artifact_id), c) for c in connections]
    connections.extend(proposals.values())
    entity_ids_used.extend(entity.artifact_id for entity in proposed_entities)
    connection_ids_used.extend(connection.artifact_id for connection in proposals.values())
    de, dc = split_diagram_entities(body.diagram_entities)
    try:
        de = with_icons_prepared(de) if de is not None else None
    except ValueError as exc:  # an upload the normaliser refuses is the caller's to correct
        raise CompositionRefused(str(exc), field="diagram_entities") from exc
    dc, conn_bindings = extract_conn_bindings(dc)

    def drawn(groupings: list[dict[str, object]] | None, options: Mapping[str, str]) -> str:
        return generate_puml_body(
            body.name, entities, connections, diagram_type=body.diagram_type, repo_root=repo_root,
            diagram_entities=de, diagram_connections=dc, authored_groupings=groupings or None,
            # The diagram's own icons first, uploads not yet saved included, so a preview draws what the save will.
            icon_source=DiagramIconSource(de, LibraryIconSource(repo)), rendering_options=options,
        )

    composed = RenderedComposition(
        entities=entities, connections=connections,
        entity_ids_used=entity_ids_used, connection_ids_used=connection_ids_used,
        diagram_entities=de, diagram_connections=dc, conn_bindings=conn_bindings, puml="",
        boxes=BoxSwitching([dict(one) for one in body.authored_groupings or []]),
        states_groupings=body.authored_groupings is not None,
    )
    options = {**(stored_options or {}), **(body.rendering_options or {})}
    if switches_from is not None:
        boxes = composition_switching(
            body.diagram_type, {**switches_from, **(body.switches_from or {})}, options, composed.boxes.groupings,
            drawn=drawn, statements=lambda groupings: {**composed.statements(body), "authored-groupings": groupings},
            repo_root=repo_root, proposed=(*entities,),
        )
        composed = replace(composed, boxes=boxes)
    return replace(composed, puml=drawn(composed.authored_groupings, options))


def source_and_layout_to_store(
    artifact_id: str, body: DiagramReplacement, composed: RenderedComposition,
    repo_root: Path, ontology: DeclaresElementKinds, repo: Any, warnings: list[str],
) -> tuple[str, dict[str, object] | None]:
    """*body*'s whole layout, or its patch applied to the stored one and pruned to the new membership, with
    what the pruning took named in *warnings*."""
    if body.layout_patch is not None and body.layout is not None:
        raise ValueError("State either layout or layout_patch, not both.")
    if body.layout_patch is None and not body.layout_automatic and (body.layout is not None or not body.refit):
        return composed.puml, body.layout
    record = repo.get_diagram(artifact_id)
    if record is None or not Path(record.path).exists():
        raise DiagramNotStored(f"Diagram '{artifact_id}' not found")
    before = parse_diagram_file(Path(record.path)).frontmatter
    patch = body.layout_patch.stated() if body.layout_patch is not None else {}
    # A stored box whose members a grouping intent changed is fitted again, unless the patch places it.
    stored_boxes = read_layout(before[LAYOUT_KEY]).boxes if before.get(LAYOUT_KEY) else {}
    placed = (body.layout_patch.boxes if body.layout_patch is not None else None) or {}
    if refit := [key for key in body.refit if key in stored_boxes and key not in placed]:
        patch["boxes"] = {**patch["boxes"], **dict.fromkeys(refit)} if placed else dict.fromkeys(refit)
    return reconciled_source_and_layout(
        before, composed.statements(body), composed.puml, LayoutChange(patch, automatic=body.layout_automatic),
        repo_root=repo_root, ontology=ontology, warnings=warnings,
    )


#: How a replacement is written once its model commands are staged: over the staged repo, by its verifier.
type SaveInto = Callable[[Path, Any, Any, Callable[[Path], None], bool], WriteResult]


def replace_diagram(
    artifact_id: str, body: DiagramReplacement, *, root: Path, catalogs: RuntimeCatalogs, live_repo: Any,
    live_verifier: Any, clear_caches: Callable[[Path | list[Path]], None],
) -> WriteResult:
    """Replace *artifact_id* with *body*, and its model commands with it, in one write (or one dry run).

    Called inside the transport's authorized write. Raises `LayoutConflict` for a stale layout entry, and
    `ValueError` for anything else it refuses — `refuse_an_unsafe_replacement` says which are checked first.
    """
    from src.application.candidate_repository import committed_repository  # noqa: PLC0415
    from src.infrastructure.write.artifact_write.canvas_commands import canvas_save  # noqa: PLC0415
    from src.infrastructure.write.artifact_write.diagram_edit import edit_diagram  # noqa: PLC0415
    from src.infrastructure.write.artifact_write.enterprise_edit_arguments import KEYWORDS_UNSET  # noqa: PLC0415

    def save(repo_root: Path, repo: Any, verifier: Any, clear: Callable[[Path], None], dry_run: bool) -> WriteResult:
        parsed, left = _stored(artifact_id, repo), []
        stored = parsed.frontmatter if parsed is not None else None
        # A member the composition leaves out takes what the diagram states of its drawings with it.
        stating = body if parsed is None else body.model_copy(update=dict(zip(
            ("diagram_entities", "authored_groupings"), left_by_a_restated_member_list(
                parsed, entity_ids=body.entity_ids, diagram_entities=body.diagram_entities,
                authored_groupings=body.authored_groupings, warnings=left), strict=True)))
        identified = stating.identified(catalog=verifier.runtime_catalogs.diagram_types, stored_frontmatter=stored)
        stored_options = stated_options(stored or {})
        composed = render_composition(
            identified, repo=repo, repo_root=repo_root, stored_options=stored_options, switches_from=stored_options,
        )
        source, layout = source_and_layout_to_store(
            artifact_id, identified, composed, root, catalogs.ontology, live_repo, left,
        )
        written = edit_diagram(
            assert_write_root=assert_engagement_write_root, repo_root=repo_root, verifier=verifier,
            clear_repo_caches=clear, artifact_id=artifact_id, repo=live_repo, puml=source,
            name=body.name, group=body.group, keywords=KEYWORDS_UNSET, diagram_entities=composed.diagram_entities,
            diagram_connections=composed.diagram_connections, entity_ids_used=composed.entity_ids_used,
            connection_ids_used=composed.connection_ids_used, authored_groupings=composed.authored_groupings,
            layout=layout, version=body.version, status=body.status, tlp=body.tlp,
            bindings=composed.conn_bindings or None, dry_run=dry_run,
            **body.stated_viewpoint(),
            stakeholders=entries_as_stated(body.stakeholders), concerns=entries_as_stated(body.concerns),
            committed_repo=committed_repository(repo), manual_layout=body.manual_layout,
            rendering_options=body.rendering_options,
        )
        return replace(written, warnings=[*written.warnings, *left]) if left else written

    from src.infrastructure.diagram_part_save import model_commands_of, with_parts_applied  # noqa: PLC0415
    from src.infrastructure.diagram_replacement_guard import refuse_an_unsafe_replacement  # noqa: PLC0415

    refuse_an_unsafe_replacement(artifact_id, body, repo=live_repo, repo_root=root, catalogs=catalogs)
    parts = with_parts_applied(
        artifact_id, body.diagram_type, body.commands, body.diagram_entities, repo=live_repo, catalogs=catalogs,
    )
    if isinstance(parts, WriteResult):
        return parts
    notices = parts.notices if parts is not None else ()
    if parts is not None:
        body = body.model_copy(update={"diagram_entities": parts.diagram_entities})
    if model_commands := model_commands_of(body.commands):
        result = canvas_save(model_commands, root, catalogs, body.dry_run, live_repo, save, clear_caches)
    else:
        result = save(root, live_repo, live_verifier, clear_caches, body.dry_run)
    return replace(result, warnings=[*notices, *result.warnings]) if notices else result


def _stored(artifact_id: str, repo: Any) -> ParsedDiagram | None:
    record = repo.get_diagram(artifact_id)
    if record is None or not Path(record.path).exists():
        return None
    return parse_diagram_file(Path(record.path))
