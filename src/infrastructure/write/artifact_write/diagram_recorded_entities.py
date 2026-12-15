"""What a diagram records that it draws, as a write that replaces its body leaves the record.

A new body used to be merged into the stored entity list: what it drew was added and nothing was
ever taken away, so a body that stopped drawing an entity left it recorded, and the write was then
refused for recording an entity the picture does not draw (E309) unless the caller restated the whole
list. Connections were already reconciled against a new body; entities were not.

The judgement is the domain's (`recorded_entities_not_drawn`), the one verification applies, so the
write removes exactly what verification would have refused and nothing else. The groupings and the
connection references that only a removed entity kept go with it, and every removal is named.

What the diagram states about its drawings of a removed entity goes with it too
(`instance_statements_without`): a further drawing of it, and the label and the icon of each of its
instances. Left behind, a further drawing kept its `represents` binding, so the diagram went on naming
an entity it had stopped drawing.

A relation the diagram stops drawing takes the label the diagram states for it (`labels_whose_relation_left`).
Left behind, the label named no drawn relation, and the write was refused for it (E410) — on a canvas save
that removed both ends of a labelled relation, among others.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from src.application.artifacts.parsing import extract_declared_puml_aliases
from src.application.diagram_occurrences import statements_without_the_drawings_of
from src.application.modeling.diagram_identities import aliases_stated_in, drawn_relation_ends
from src.domain.artifact_id import stable_conn_id, stable_id
from src.domain.diagrams.recorded_references import (
    entities_bound_to_parts,
    pruned_groupings,
    recorded_entities_not_drawn,
)
from src.domain.diagrams.relation_key import MalformedRelationKey, read_relation_key

from .coerce import as_optional_str_list
from .diagram_body_drawing import DrawnBody
from .diagram_references import reconcile_recorded_connections
from .types import WriteResult

if TYPE_CHECKING:
    from src.application.verification.artifact_verifier_registry import ArtifactRegistry

    from .parse_existing import ParsedDiagram


@dataclass(frozen=True)
class CarriedReferences:
    """The reference lists a diagram had stored, as a write carries them across: not a caller's statement.

    A refresh reads the stored lists and brings their spellings up to date before the edit. Handed to
    the edit as the caller's own lists they read as stated, and a stated list is kept whole; handed
    over as this, they are what was stored and are reconciled against the body the edit draws.
    """

    entity_ids: list[str] | None
    connection_ids: list[str] | None

    @classmethod
    def stored_in(cls, frontmatter: Mapping[str, object]) -> CarriedReferences:
        """The lists as the diagram's own file holds them."""
        return cls(
            as_optional_str_list(frontmatter.get("entity-ids-used")),
            as_optional_str_list(frontmatter.get("connection-ids-used")),
        )


def stated_or_carried(
    entity_ids: list[str] | None, connection_ids: list[str] | None, carried: CarriedReferences | None
) -> dict[str, list[str] | None]:
    """Each list as the caller stated it, else as carried: what a recorded change is handed, which
    reconciles against no body and so has no use for the difference."""
    return {
        "entity_ids_used": entity_ids if entity_ids is not None or carried is None else carried.entity_ids,
        "connection_ids_used": (
            connection_ids if connection_ids is not None or carried is None else carried.connection_ids
        ),
    }


@dataclass(frozen=True)
class ReconciledDiagramWrite(WriteResult):
    """A diagram write, with what it took off the diagram's record because the new body does not draw it."""

    removed_entity_ids: list[str] = field(default_factory=list)
    removed_connection_ids: list[str] = field(default_factory=list)


def recorded_entities_a_body_draws(
    stored: list[str] | None,
    *,
    puml_body: str,
    raw_bindings: list[dict[str, object]],
    registry: ArtifactRegistry | None,
) -> tuple[list[str] | None, list[str]]:
    """*stored* without the entities *puml_body* neither declares nor binds a part to, and those entities.

    Without a registry no alias is known, so nothing is judged and the list is carried whole.
    """
    if not stored or registry is None:
        return stored, []
    undrawn = {
        entity for entity, _ in recorded_entities_not_drawn(
            stored,
            declared_aliases=extract_declared_puml_aliases(puml_body),
            bound_entities=entities_bound_to_parts(raw_bindings),
            display_alias_of=aliases_stated_in(registry),
        )
    }
    return [entity for entity in stored if entity not in undrawn], [e for e in stored if e in undrawn]


def groupings_without(
    groupings: list[dict[str, object]], removed_entity_ids: list[str], warnings: list[str]
) -> list[dict[str, object]]:
    """*groupings* without the members a write removed from the record; *warnings* gains a sentence for
    each member dropped and each box that kept none."""
    if not removed_entity_ids or not groupings:
        return groupings
    gone = {stable_id(entity) for entity in removed_entity_ids}
    pruned = pruned_groupings(groupings, lambda member: stable_id(member) not in gone)
    warnings.extend(
        f"authored grouping '{label}': member {member} is no longer drawn and was dropped"
        for label, member in pruned.dropped_members
    )
    warnings.extend(
        f"authored grouping '{label}' removed — the new body draws none of its members"
        for label in pruned.emptied_labels
    )
    return pruned.groupings


def instance_statements_without(
    statements: Mapping[str, object], removed_entity_ids: list[str], warnings: list[str]
) -> tuple[dict[str, object], list[str]]:
    """*statements* without what they state of the entities a write removed, and the further drawings that
    went: the ids a box may still name.

    *statements* is what a diagram states about its drawings of model elements, with the element of each
    further drawing on its item (`instance_statements`); what goes is the one reading's to say
    (`statements_without_the_drawings_of`). An icon the diagram holds for itself that nothing shows any more
    is the write's to drop (`prepared_local_icons`), as on every write. *warnings* gains a sentence for each
    further drawing removed.
    """
    kept, went = statements_without_the_drawings_of(statements, removed_entity_ids)
    warnings.extend(f"further drawing {occurrence} of an element no longer drawn was removed" for occurrence in went)
    return kept, went


def without_the_drawings_of(
    gone: list[str], *, statements: dict[str, object] | None, groupings: list[dict[str, object]] | None,
    warnings: list[str],
) -> tuple[dict[str, object] | None, list[dict[str, object]] | None]:
    """What a diagram states of its drawings and its boxes, once the entities *gone* have left it.

    The one answer to "an entity leaves a diagram", whichever way it leaves — a membership delta, a member
    list restated without it, a composition replaced without it, a reconcile against a model that lost it:
    its further drawings go, the label and the icon of each of its drawings go, and every box loses its
    drawings as members and goes itself where it keeps none. *statements* are the diagram's with each
    further drawing's element on its item (`instance_statements`). The binding of a further drawing, its
    place in the layout and an icon nothing shows any more then go by the edit's own rules, which read
    what these two no longer state. *warnings* gains a sentence for each thing that went.
    """
    if not gone:
        return statements, groupings
    further: list[str] = []
    if statements:
        statements, further = instance_statements_without(statements, gone, warnings)
    if groupings:
        groupings = groupings_without(groupings, [*gone, *further], warnings)
    return statements, groupings


def labels_whose_relation_left(
    labels: Mapping[str, str] | None, *, stored: Mapping[str, object], written: Mapping[str, object],
    stated: Mapping[str, str | None] | None, warnings: list[str],
) -> dict[str, str] | None:
    """*labels* without those whose relation the stored diagram drew and the write no longer draws.

    *labels* are the arrows' labels a write leaves; *stored* and *written* are what the diagram states as stored
    and as the write leaves it, each read for the relations it draws as the verifier reads them for a label
    (`drawn_relation_ends`, E410). However the relation stopped being drawn — an end left, the relation was
    taken off the drawing, the model lost it — its label goes with it, and *warnings* says so. A label the
    write itself states (*stated*) is the caller's, and is kept for verification to judge; so is one whose
    relation the stored diagram did not draw either.
    """
    if not labels:
        return None
    drew, drawn = _relations_drawn(stored), _relations_drawn(written)
    named_by_the_write = {_relation_named(key) for key in stated or {}}
    kept: dict[str, str] = {}
    for key, label in labels.items():
        relation = _relation_named(key)
        if relation in drew and relation not in drawn and relation not in named_by_the_write:
            warnings.append(f"relation {key} is no longer drawn and took its label '{label}' with it")
            continue
        kept[key] = label
    return kept or None


def _relations_drawn(statements: Mapping[str, object]) -> Mapping[str, tuple[str, str]]:
    return drawn_relation_ends(
        as_optional_str_list(statements.get("connection-ids-used")), statements.get("diagram-entities"),
        statements.get("connections"), statements.get("bindings"),
    )


def _relation_named(key: str) -> str | None:
    """The drawn relation a label's key names, in its one spelling; None for a key the verifier refuses."""
    try:
        return read_relation_key(key).text
    except MalformedRelationKey:
        return None


def entities_that_left(recorded: object, now: list[str] | None) -> list[str]:
    """The entities of a diagram's stored record (*recorded*, its ``entity-ids-used``) that *now*, the list
    a write leaves, no longer holds."""
    held = {stable_id(entity) for entity in now or []}
    return [entity for entity in as_optional_str_list(recorded) or [] if stable_id(entity) not in held]


def left_by_a_restated_member_list(
    parsed: ParsedDiagram, *, entity_ids: list[str], diagram_entities: dict[str, object] | None,
    authored_groupings: list[dict[str, object]] | None, warnings: list[str],
) -> tuple[dict[str, object] | None, list[dict[str, object]] | None]:
    """What a write stating the whole member list *entity_ids* over the stored diagram *parsed* states of
    its drawings and its boxes: as the caller states them, and where a member leaves, those — or the stored
    ones the caller left unstated — without that member's (`without_the_drawings_of`)."""
    from .diagram_generated_body import instance_statements  # noqa: PLC0415 — imports the renderers

    gone = entities_that_left(parsed.frontmatter.get("entity-ids-used"), entity_ids)
    if not gone:
        return diagram_entities, authored_groupings
    stored = parsed.frontmatter.get("authored-groupings")
    groupings = authored_groupings if authored_groupings is not None else [
        dict(one) for one in (stored if isinstance(stored, list) else []) if isinstance(one, dict)]
    # A list of boxes the caller states is a statement where it is empty too: the boxes it leaves are none.
    return without_the_drawings_of(
        gone, statements=instance_statements(parsed, diagram_entities),
        groupings=groupings if authored_groupings is not None else groupings or None, warnings=warnings)


def connections_a_body_draws(
    drawn: DrawnBody | None,
    current: list[str] | None,
    *,
    caller_supplied: list[str] | None,
    stored: list[str] | None,
    recorded_entities: list[str] | None,
) -> tuple[list[str] | None, list[str]]:
    """`connection-ids-used` after a body replacement, and the stored references it no longer holds.

    One reconcile, above both ways a body arrives: they differ only in how the fresh reference set was
    obtained — rendered from `diagram-entities`, or read off a supplied `puml`. *recorded_entities* is
    given only where the same write took an entity off the record: a reference that names it has no
    endpoint left on the diagram, which the body's silence alone would not show. A list the caller
    states is a statement, and nothing is reported as removed from it. A write that arrived at no body,
    or at one that cannot say what it draws, leaves *current* as it is.
    """
    if drawn is None or (drawn.connection_ids is None and drawn.entity_ids is None):
        return current, []
    kept = reconcile_recorded_connections(
        caller_supplied=caller_supplied, stored=stored, drawn=drawn.connection_ids,
        drawn_entity_ids=drawn.entity_ids, undecided_pairs=drawn.undecided_pairs,
        recorded_entities=recorded_entities,
    )
    if caller_supplied is not None:
        return kept, []
    still = {stable_conn_id(reference) for reference in kept or []}
    return kept, [reference for reference in stored or [] if stable_conn_id(reference) not in still]


def naming_what_was_removed(
    written: WriteResult, *, entity_ids: list[str], connection_ids: list[str]
) -> WriteResult:
    """*written*, answering which entities and connections the write took off the diagram's record;
    *written* itself where it took none."""
    if not (entity_ids or connection_ids):
        return written
    said = [
        *(
            [f"no longer drawn by the body, so removed from entity-ids-used: {', '.join(entity_ids)}"]
            if entity_ids else []
        ),
        *(
            [f"no longer drawn by the body, so removed from connection-ids-used: {', '.join(connection_ids)}"]
            if connection_ids else []
        ),
    ]
    return ReconciledDiagramWrite(
        wrote=written.wrote, path=written.path, artifact_id=written.artifact_id, content=written.content,
        warnings=[*written.warnings, *said], verification=written.verification,
        content_is_the_file=written.content_is_the_file,
        removed_entity_ids=entity_ids, removed_connection_ids=connection_ids,
    )


def removed_from_the_record(written: WriteResult) -> tuple[list[str], list[str]]:
    """The entities and connections *written* took off the diagram's record; none for any other write."""
    match written:
        case ReconciledDiagramWrite(removed_entity_ids=entities, removed_connection_ids=connections):
            return list(entities), list(connections)
        case _:
            return [], []
