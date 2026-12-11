"""A diagram patched: the parts, members and bindings a caller names changed, everything else as stored.

What the REST route (`PATCH /api/diagrams/{id}`) and the MCP tool (`artifact_patch_diagram`) share: the body
that states a patch and its one application. Every field of the body is a delta over the stored diagram —
there is none that states a whole set, which is what `artifact_edit_diagram` and a replacement are for — so
changing one message label is a request naming one message, and a dry run shows nothing else leaving.

A patch that also changes the layout (`layout_patch`, `layout_automatic`) is what an edit session of the
canvas saves: its part commands and where it put things, in one write. That write is the replacement's — the
layout is reconciled with what the diagram then holds, which only the composition rendered whole can say — so
it is made as one: the stored composition restated (`stored_composition`, what a replacement changing nothing
would send) with the patch's parts and layout laid over it.

Nothing is read or written here that another module owns. A diagram's own parts are changed by the part
commands a canvas save carries (`diagram_part_save.with_parts_applied`, the domain's one application of
them, with its refusals); a membership is drawn by the membership edit (`drawn_for_edit`); bindings are laid
over the stored ones by id (`diagram_binding_patch`); and the result is written by the diagram edit, which
verifies and draws it as it does every other.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import TYPE_CHECKING, Any

from pydantic import BaseModel, ConfigDict, Field

from src.application.modeling.diagram_revision import refuse_a_stale_write
from src.application.runtime_catalogs import RuntimeCatalogs
from src.domain.artifact_id import stable_conn_id, stable_id
from src.infrastructure.diagram_composition import (
    LAYOUT_AUTOMATIC,
    DiagramNotStored,
    DiagramReplacement,
    each_path,
    replace_diagram,
)
from src.infrastructure.diagram_layout_wire import LayoutPatch
from src.infrastructure.diagram_part_save import PartsApplied, with_parts_applied
from src.infrastructure.diagram_part_wire import DiagramPartCommand
from src.infrastructure.diagram_transport_rows import split_diagram_entities
from src.infrastructure.write.artifact_write.boundary import assert_engagement_write_root
from src.infrastructure.write.artifact_write.coerce import as_optional_str_list, mapping_entries
from src.infrastructure.write.artifact_write.diagram_binding_patch import (
    bindings_of_elements_kept,
    bindings_restated,
    bindings_without,
    recorded_without_the_unbound,
)
from src.infrastructure.write.artifact_write.parse_existing import parse_diagram_file
from src.infrastructure.write.artifact_write.types import WriteResult

if TYPE_CHECKING:
    from src.application.verification.artifact_verifier import ArtifactVerifier


class DiagramPatch(BaseModel):
    """What to change of a stored diagram. Each field is a delta; what none of them names stays as stored."""

    model_config = ConfigDict(extra="forbid")

    parts: list[DiagramPartCommand] = Field(default_factory=list, description=(
        "Changes to the diagram's own content, for a type drawn from its elements (sequence, activity, data-type, "
        "…), applied in order to the stored content, each under the type's declared rules: diagram.part.create "
        "{node, kind, fields, ends, at} / edit {node, fields — a field given as null is removed} / remove {node, "
        "resolution?} / move {node, at?, ends?} / connect {link, connection, source, target, fields} / disconnect "
        "{link}, and diagram.subpart.create / edit / remove / move for a part inside a node (an attribute, a "
        "literal). `node` is the id of an element or, for edit, of a connection. An id the diagram does not hold, "
        "or a removal that would leave a reference to nothing, is refused naming the ids."))
    add_entity_ids: list[str] = Field(default_factory=list, description=(
        "Model elements to draw as well, on a diagram drawn from the model. Full or short ids."))
    remove_entity_ids: list[str] = Field(default_factory=list, description=(
        "Model elements to stop drawing. Each takes with it the relations it was an end of, its place in the "
        "diagram's boxes — a box left without a member goes too — and what the diagram states of its drawings: "
        "its further drawings (occurrence), their labels and icons. One the diagram does not draw is refused."))
    add_connection_ids: list[str] = Field(default_factory=list, description=(
        "Model relations to draw as well. Both ends must be drawn, by the diagram or by this patch."))
    remove_connection_ids: list[str] = Field(default_factory=list, description=(
        "Model relations to stop drawing; their ends stay. One the diagram does not draw is refused."))
    set_bindings: list[dict[str, Any]] = Field(default_factory=list, description=(
        "Bindings to store: one whose id the diagram holds replaces that binding, any other is added."))
    remove_binding_ids: list[str] = Field(default_factory=list, description=(
        "Bindings to take away, by id. One the diagram does not hold is refused."))
    layout_patch: LayoutPatch | None = Field(default=None, description=(
        "Entries of the diagram's layout to change in the same write, as `PATCH …/layout` takes them, for a type "
        "arranged on the canvas: applied to the stored layout, which then drops what names something the diagram "
        "no longer holds and places what the parts added. Stated with parts or alone, not with members or "
        "bindings. An entry whose based_on no longer holds refuses the whole patch (409)."))
    layout_automatic: bool = Field(default=False, description=LAYOUT_AUTOMATIC)
    base_revision: str | None = Field(default=None, description=(
        "The diagram's `revision` as read. One changed since is not patched: the patch is refused (409), naming "
        "what changed, on a dry run too. Absent patches whatever the diagram holds now."))
    dry_run: bool = True

    def states_nothing(self) -> bool:
        return not any(getattr(self, name) for name in type(self).model_fields if name not in _NOT_A_CHANGE)

    def states_layout(self) -> bool:
        return self.layout_patch is not None or self.layout_automatic

    def states_members(self) -> bool:
        return bool(
            self.add_entity_ids or self.remove_entity_ids or self.add_connection_ids or self.remove_connection_ids
        )


#: The fields of a patch that say how it is applied, not what it changes.
_NOT_A_CHANGE = frozenset({"base_revision", "dry_run"})


class DiagramPatchRefused(ValueError):
    """A patch the caller has to correct, naming the field at fault and the ids in it that are not there."""

    def __init__(self, message: str, *, field: str) -> None:
        super().__init__(message)
        self.field = field


@dataclass(frozen=True)
class PatchedDiagram:
    """What a patch wrote, with what it took off the diagram beside what it was asked to."""

    written: WriteResult
    removed_connection_ids: list[str] = field(default_factory=list)


def _named(ids: Sequence[str]) -> str:
    return ", ".join(ids)


def _members(
    stored: list[str], add: list[str], remove: list[str], *, known: Callable[[str], bool], what: str,
    same: Callable[[str], str], field: str,
) -> list[str]:
    """*stored* without *remove*, then with *add*, each compared by its stable id; refuses, naming the ids, a
    removal of what is not stored and an addition of what the model does not hold."""
    held = {same(one) for one in stored}
    if absent := [one for one in remove if same(one) not in held]:
        raise DiagramPatchRefused(
            f"The diagram draws no {what} {_named(absent)}; nothing was removed.", field=f"remove_{field}")
    if unknown := [one for one in add if not known(one)]:
        raise DiagramPatchRefused(
            f"The model holds no {what} {_named(unknown)}; nothing was added.", field=f"add_{field}")
    gone = {same(one) for one in remove}
    kept = [one for one in stored if same(one) not in gone]
    return [*kept, *(one for one in dict.fromkeys(add) if same(one) not in held - gone)]


def _membership(patch: DiagramPatch, frontmatter: dict[str, Any], store: Any, verifier: ArtifactVerifier) -> tuple[
    list[str], list[str], list[str],
]:
    """The entity and connection ids the patched diagram draws, and the connections that left with an end."""
    from src.infrastructure.write.artifact_write.diagram_references import full_entity_spellings  # noqa: PLC0415

    def spelled(ids: list[str]) -> list[str]:
        return full_entity_spellings(ids, verifier.registry) or []

    entities = _members(
        as_optional_str_list(frontmatter.get("entity-ids-used")) or [], spelled(patch.add_entity_ids),
        spelled(patch.remove_entity_ids), known=lambda one: store.get_entity(one) is not None, what="element",
        same=stable_id, field="entity_ids",
    )
    connections = _members(
        as_optional_str_list(frontmatter.get("connection-ids-used")) or [], patch.add_connection_ids,
        patch.remove_connection_ids, known=lambda one: store.get_connection(one) is not None, what="relation",
        same=stable_conn_id, field="connection_ids",
    )
    drawn = {stable_id(one) for one in entities}

    def ends_drawn(connection_id: str) -> bool:
        record = store.get_connection(connection_id)
        return record is None or {stable_id(record.source), stable_id(record.target)} <= drawn

    added = {stable_conn_id(one) for one in patch.add_connection_ids}
    if loose := [one for one in connections if stable_conn_id(one) in added and not ends_drawn(one)]:
        raise DiagramPatchRefused(
            f"The diagram would not draw both ends of {_named(loose)}; add the missing element in the same patch.",
            field="add_connection_ids",
        )
    return entities, [one for one in connections if ends_drawn(one)], [
        one for one in connections if not ends_drawn(one)
    ]


def _refuse_members_the_diagram_does_not_list(parsed: Any, verifier: ArtifactVerifier) -> None:
    """Refuse a membership delta on a diagram whose members are not a list, naming what changes them here."""
    from src.infrastructure.write.artifact_write.diagram_membership import (  # noqa: PLC0415
        is_scope_bound,
        is_standalone,
    )

    if is_scope_bound(parsed):
        raise DiagramPatchRefused(
            "This diagram is drawn from its scoped-by binding, so its members follow the model. Change the "
            "binding's target with set_bindings.", field="add_entity_ids")
    if is_standalone(parsed, verifier):
        raise DiagramPatchRefused(
            "This diagram draws its own elements, and records the model elements they are bound to. Change "
            "its elements with parts and what they are bound to with set_bindings.", field="add_entity_ids")


def _members_stated(
    patch: DiagramPatch, parsed: Any, *, root: Path, store: Any, verifier: ArtifactVerifier,
    diagram_entities: dict[str, object] | None, notices: list[str],
) -> tuple[dict[str, Any], list[str]]:
    """What the diagram edit is told for the patch's membership delta — the body drawn for the new members,
    the two lists, and the boxes and the statements about drawings without the members that left — and the
    relations that left with an end."""
    from src.infrastructure.write.artifact_write.diagram_generated_body import instance_statements  # noqa: PLC0415
    from src.infrastructure.write.artifact_write.diagram_membership import drawn_for_edit  # noqa: PLC0415
    from src.infrastructure.write.artifact_write.diagram_recorded_entities import (  # noqa: PLC0415
        groupings_without,
        instance_statements_without,
    )

    _refuse_members_the_diagram_does_not_list(parsed, verifier)
    frontmatter = parsed.frontmatter
    entity_ids, connection_ids, removed_connections = _membership(patch, frontmatter, store, verifier)
    drawn = {stable_id(one) for one in entity_ids}
    recorded = as_optional_str_list(frontmatter.get("entity-ids-used")) or []
    gone = [one for one in recorded if stable_id(one) not in drawn]
    # What the diagram states of a member that left leaves with it: its further drawings, labels and icons.
    instances, further_gone = instance_statements(parsed, diagram_entities), []
    if gone and instances:
        instances, further_gone = instance_statements_without(instances, gone, notices)
        diagram_entities = instances
    boxes = mapping_entries(frontmatter.get("authored-groupings"))
    drawing = drawn_for_edit(
        repo_root=root, store=store, verifier=verifier, artifact_id=str(frontmatter.get("artifact-id")), puml=None,
        entity_ids=entity_ids, connection_ids=connection_ids, manual_layout=None, diagram_entities=diagram_entities,
        authored_groupings=groupings_without(boxes, [*gone, *further_gone], notices) if gone and boxes else None,
        rendering_options=None,
    )
    return {
        "puml": drawing.puml, "entity_ids_used": drawing.entity_ids_used,
        "connection_ids_used": drawing.connection_ids_used, "authored_groupings": drawing.authored_groupings,
        "diagram_entities": diagram_entities,
    }, removed_connections


def _bindings_stated(
    patch: DiagramPatch, frontmatter: dict[str, Any], verifier: ArtifactVerifier, *, drawn_entities: object | None,
) -> dict[str, Any]:
    """What the diagram edit is told for the patch's bindings: the whole list they leave, and the record
    without the entities only a removed binding recorded (where the record follows the bindings)."""
    stored = mapping_entries(frontmatter.get("bindings"))
    # A part the patch removed takes its binding with it, as a replacement of the elements does.
    remaining, absent = bindings_without(
        bindings_of_elements_kept(frontmatter, drawn_entities), patch.remove_binding_ids)
    if absent:
        raise DiagramPatchRefused(
            f"The diagram holds no binding {_named(absent)}; nothing was removed.", field="remove_binding_ids")
    after = bindings_restated(remaining, patch.set_bindings)
    recorded = recorded_without_the_unbound(frontmatter, stored, after, verifier)
    return {"bindings": after, "replace_bindings": True, **({} if recorded is None else {"entity_ids_used": recorded})}


def _saved_with_its_layout(
    patch: DiagramPatch, parsed: Any, *, root: Path, catalogs: RuntimeCatalogs, store: Any,
    verifier: ArtifactVerifier, clear_repo_caches: Callable[[Path], None],
) -> WriteResult:
    """The patch's parts and its layout change, written as the replacement of the stored composition they are."""
    from src.infrastructure.diagram_body_ownership import stored_composition  # noqa: PLC0415
    from src.infrastructure.write.artifact_write.diagram_layout_patch import stored_diagram  # noqa: PLC0415

    if patch.states_members() or patch.set_bindings or patch.remove_binding_ids:
        raise DiagramPatchRefused(
            "A layout change is stated with parts or alone. State members and bindings in a patch of their own, "
            "and arrange the diagram after it.", field="layout_patch")
    artifact_id = str(parsed.frontmatter.get("artifact-id"))
    stored_diagram(root, verifier, artifact_id)  # refuses a type that is not arranged on the canvas, naming them

    body = DiagramReplacement(
        **stored_composition(parsed.frontmatter).model_dump(exclude_unset=True), commands=list(patch.parts),
        layout_patch=patch.layout_patch, layout_automatic=patch.layout_automatic,
        base_revision=patch.base_revision, dry_run=patch.dry_run,
    )
    return replace_diagram(
        artifact_id, body, root=root, catalogs=catalogs, live_repo=store, live_verifier=verifier,
        clear_caches=each_path(clear_repo_caches),
    )


def patch_diagram(
    artifact_id: str, patch: DiagramPatch, *, root: Path, catalogs: RuntimeCatalogs, store: Any,
    verifier: ArtifactVerifier, clear_repo_caches: Callable[[Path], None], served: Any = None,
) -> PatchedDiagram:
    """Apply *patch* to the stored diagram *artifact_id* in one write (or one dry run).

    Raises `DiagramPatchRefused` for an id the patch names that is not there, `LayoutConflict` for a layout
    entry whose `based_on` no longer holds, `DiagramChanged` for a patch
    stated against a revision the diagram no longer has (asked of the file as it is when the write queue reaches
    the patch, as a replacement is), and `ValueError` for anything else the membership edit or the diagram edit
    refuses. A part command the type's rules refuse is answered
    as the write result that wrote nothing, naming the command, as a canvas save answers it.
    """
    from src.application.candidate_repository import committed_repository  # noqa: PLC0415
    from src.infrastructure.write.artifact_write.diagram_edit import edit_diagram  # noqa: PLC0415

    record = store.get_diagram(artifact_id)
    if record is None or not Path(record.path).exists():
        raise DiagramNotStored(f"Diagram '{artifact_id}' not found")
    if patch.states_nothing():
        raise DiagramPatchRefused("The patch states nothing to change.", field="parts")
    parsed = parse_diagram_file(Path(record.path))
    if patch.base_revision is not None:
        refuse_a_stale_write(artifact_id, read=patch.base_revision, source=parsed.raw_text)
    if patch.states_layout():
        return PatchedDiagram(_saved_with_its_layout(
            patch, parsed, root=root, catalogs=catalogs, store=store, verifier=verifier,
            clear_repo_caches=clear_repo_caches,
        ))
    stated: dict[str, Any] = {}
    notices: list[str] = []
    removed_connections: list[str] = []

    parts = with_parts_applied(
        record.artifact_id, record.diagram_type, patch.parts, None, repo=store, catalogs=catalogs,
    )
    if isinstance(parts, WriteResult):
        return PatchedDiagram(parts)
    if isinstance(parts, PartsApplied):
        stated["diagram_entities"], stated["diagram_connections"] = split_diagram_entities(parts.diagram_entities)
        notices += parts.notices
    if patch.states_members():
        members, removed_connections = _members_stated(
            patch, parsed, root=root, store=store, verifier=verifier,
            diagram_entities=stated.get("diagram_entities"), notices=notices,
        )
        stated |= members
    if patch.set_bindings or patch.remove_binding_ids:
        # The record a membership states is the one written; a binding of a drawing that left goes with it.
        stated = _bindings_stated(
            patch, parsed.frontmatter, verifier, drawn_entities=stated.get("diagram_entities")) | stated

    written = edit_diagram(
        assert_write_root=assert_engagement_write_root, repo_root=root, verifier=verifier,
        clear_repo_caches=clear_repo_caches, artifact_id=record.artifact_id, repo=served,
        committed_repo=committed_repository(store), dry_run=patch.dry_run,
        **{name: value for name, value in stated.items() if value is not None},
    )
    noticed = replace(written, warnings=[*notices, *written.warnings]) if notices else written
    return PatchedDiagram(noticed, removed_connections)
