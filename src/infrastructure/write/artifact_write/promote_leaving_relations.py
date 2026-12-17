"""The relations a promoted entity owns whose other end stays in the engagement, and what becomes of each.

A promoted entity is replaced in the engagement by a reference, and a reference is never the source of a
directed relation: the enterprise tier does not depend on engagement content. So a relation the entity owns
to an entity that is not promoted with it cannot go along, and it cannot stay where it is either. A plan
names every such relation and gives each one outcome:

* its target is added to the selection, which is the caller's to do — the relation then goes along;
* `rehome`: a relation that says the same of both ends is stored with the engagement entity instead,
  unchanged, without being asked for;
* `downgrade`: a directed relation is replaced by an association the engagement entity owns, where the
  ontology permits one between the two types — stated per relation;
* `leave_behind`: nothing live stands for the relation — stated per relation.

A directed relation nobody stated an outcome for refuses the plan. The original of every relation that did
not go along is recorded on the reference (`promotion_provenance`), which is what taking a promotion back
reads to restore it.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path

from src.application.artifacts.query import ArtifactRepository
from src.application.global_reference_endpoints import effective_endpoint
from src.application.modeling.promotion_provenance import (
    RelationChoice,
    RelationOriginal,
    RelationOutcome,
    relation_choice,
)
from src.application.runtime_catalogs import RuntimeCatalogs
from src.application.verification.artifact_verifier import ArtifactRegistry
from src.domain.artifact_id import connection_id, stable_conn_id, stable_id
from src.domain.modules.catalogs import ConnectionSemantics
from src.domain.repository.connection_declaration import ConnectionDeclaration
from src.infrastructure.write.artifact_write.parse_existing import parse_outgoing_file
from src.infrastructure.write.artifact_write.relation_carry import CarriedRelation, carry_relations
from src.infrastructure.write.artifact_write.relation_ownership import OUTGOING_SUFFIX

#: How the refusal of a plan with undecided relations opens, so a surface that lists them does not repeat it.
UNDECIDED_PREFIX = "Undecided relations:"


class RelationLeftUndecided(ValueError):
    """A promotion met an owned relation leaving the set that its plan gave no outcome: nothing is written."""


@dataclass(frozen=True, slots=True)
class LeavingRelation:
    """One owned relation that leaves the promoted set, with what a caller may state and what will happen."""

    connection_id: str
    source_id: str
    source_name: str
    target_id: str
    target_name: str
    connection_type: str
    #: What a caller may state for it; empty where the outcome follows from the relation's type.
    choices: tuple[RelationChoice, ...]
    #: What will happen. None: a choice is owed, and the plan is refused until it is stated.
    outcome: RelationOutcome | None
    #: The association a downgrade writes from the engagement entity; empty where none is permitted.
    stand_in: str
    #: The relation as its file states it, which is what the reference records.
    section: Mapping[str, object]

    def original(self) -> RelationOriginal:
        """What the reference records of this relation. Only a relation with an outcome is recorded."""
        if self.outcome is None:
            raise ValueError(f"No outcome is stated for {self.connection_id}")
        return RelationOriginal(
            outcome=self.outcome, section=dict(self.section),
            stand_in=self.stand_in if self.outcome == "downgrade" else "",
        )


@dataclass(frozen=True, slots=True)
class EngagementEntities:
    """What planning reads of the engagement: an entity's file, its name, and its type as relations judge it."""

    file_of: Callable[[str], Path | None]
    name_of: Callable[[str], str]
    type_of: Callable[[str], str | None]


def relations_of(entity_file: Path) -> list[dict[str, object]]:
    """The relations an entity owns, each as the write path reads a section; none where it has no file."""
    outgoing = entity_file.with_suffix(OUTGOING_SUFFIX)
    return list(parse_outgoing_file(outgoing).connections) if outgoing.is_file() else []


def leaving_relations(
    promoted_ids: Iterable[str],
    *,
    entities: EngagementEntities,
    goes_along: Callable[[str], bool],
    semantics: ConnectionSemantics,
    stated: Mapping[str, str],
) -> list[LeavingRelation]:
    """Every relation the promoted entities own whose target does not go along, with its outcome."""
    choices = {stable_conn_id(key): relation_choice(value) for key, value in stated.items()}
    return [
        _leaving(source, section, entities=entities, semantics=semantics, choices=choices)
        for source in promoted_ids
        if (source_file := entities.file_of(source)) is not None
        for section in relations_of(source_file)
        if not goes_along(str(section["target_entity"]))
    ]


def _leaving(
    source: str, section: dict[str, object], *, entities: EngagementEntities, semantics: ConnectionSemantics,
    choices: Mapping[str, RelationChoice | None],
) -> LeavingRelation:
    conn_type, target = str(section["connection_type"]), str(section["target_entity"])
    cid = connection_id(source, target, conn_type)
    taken = _types_stated(target, source, entities=entities)
    if semantics.is_symmetric(conn_type) and conn_type not in taken:
        offered: tuple[RelationChoice, ...] = ()
        outcome: RelationOutcome | None = "rehome"
        stand_in = ""
    else:
        stand_in = _stand_in(source, target, entities=entities, semantics=semantics, taken=taken)
        offered = ("downgrade", "leave_behind") if stand_in else ("leave_behind",)
        chosen = choices.get(stable_conn_id(cid))
        outcome = chosen if chosen in offered else None
    return LeavingRelation(
        connection_id=cid, source_id=source, source_name=entities.name_of(source), target_id=target,
        target_name=entities.name_of(target), connection_type=conn_type, choices=offered, outcome=outcome,
        stand_in=stand_in, section=section,
    )


def _types_stated(owner: str, other: str, *, entities: EngagementEntities) -> frozenset[str]:
    """The relation types `owner` already states to `other`: a file states one relation of a type to a target,
    so a second of the same type cannot be written there."""
    owner_file = entities.file_of(owner)
    return frozenset(
        str(section["connection_type"]) for section in (relations_of(owner_file) if owner_file else [])
        if stable_id(str(section["target_entity"])) == stable_id(other)
    )


def _stand_in(
    source: str, target: str, *, entities: EngagementEntities, semantics: ConnectionSemantics,
    taken: frozenset[str],
) -> str:
    """The association the engagement entity `target` may own to the promoted `source`, or none.

    Asked of the rule the verifier and the write path judge a relation by: a type that says the same of
    both ends, permitted from the engagement entity's type to the promoted one's."""
    owner_type, promoted_type = entities.type_of(target), entities.type_of(source)
    if owner_type is None or promoted_type is None:
        return ""
    permitted = semantics.permissible_connection_types(owner_type, promoted_type)
    return next((one for one in permitted if semantics.is_symmetric(one) and one not in taken), "")


def undecided_error(relations: Iterable[LeavingRelation]) -> str | None:
    """Why a plan with relations nobody decided is refused, naming each; None where every one is decided."""
    owed = [one for one in relations if one.outcome is None]
    if not owed:
        return None
    named = "; ".join(
        f"{one.connection_id} ({one.source_name} → {one.target_name}: {' or '.join(one.choices)})" for one in owed
    )
    return (
        f"{UNDECIDED_PREFIX} {len(owed)} relation(s) of the promoted entities end at entities that stay in the "
        "engagement, and no outcome is stated for them. A reference cannot be the source of a directed "
        "relation, so state one per relation in relation_outcomes — 'downgrade' (an association the engagement "
        "entity owns, where offered) or 'leave_behind' — or add the target to the selection: " + named
    )


def stand_in_section(relation: LeavingRelation, reference_id: str) -> dict[str, object] | None:
    """The section the engagement entity gains for `relation`, naming the reference; None where it gains none.

    A re-homed relation is the relation itself seen from its other end, so its multiplicities change sides.
    A stand-in carries the original's description and nothing else of it: the original is on the reference."""
    match relation.outcome:
        case "rehome":
            moved = {
                key: value for key, value in relation.section.items()
                if key not in ("target_entity", "src_multiplicity", "tgt_multiplicity")
            }
            sides = (("src_multiplicity", "tgt_multiplicity"), ("tgt_multiplicity", "src_multiplicity"))
            swapped = {to: relation.section[of] for to, of in sides if relation.section.get(of)}
            return {**moved, **swapped, "target_entity": reference_id}
        case "downgrade":
            return {
                "connection_type": relation.stand_in, "target_entity": reference_id,
                "description": relation.section.get("description", ""),
            }
        case _:
            return None


def unknown_outcome_keys(stated: Mapping[str, str], relations: Iterable[LeavingRelation]) -> list[str]:
    """The stated outcomes that name no relation leaving the set, as the caller spelled them."""
    leaving = {stable_conn_id(one.connection_id) for one in relations}
    return [key for key in stated if stable_conn_id(key) not in leaving]


def refusing_what_was_not_decided(
    source: str, relations: Iterable[LeavingRelation],
) -> Callable[[ConnectionDeclaration], None]:
    """What a rewrite of `source`'s relations calls for each one it leaves out: raises unless the plan
    decided that relation, so a relation is never dropped because nothing asked about it."""
    decided = {stable_conn_id(one.connection_id) for one in relations if one.outcome is not None}

    def refuse(declaration: ConnectionDeclaration) -> None:
        cid = connection_id(source, declaration.target_id, declaration.conn_type)
        if stable_conn_id(cid) not in decided:
            raise RelationLeftUndecided(
                f"The relation {cid} ends at an entity that stays in the engagement and the plan states no "
                "outcome for it — nothing was promoted. Plan again and state one in relation_outcomes."
            )

    return refuse


def write_stand_ins(
    relations: Iterable[LeavingRelation], reference_id: str, *, file_of: Callable[[str], Path | None],
    changed: Callable[[Path], None] = lambda _path: None,
) -> list[str]:
    """Give each engagement entity the relation that stands for one its promoted neighbour owned: the
    re-homed relation itself, or the association it was downgraded to. Answers the ids written, and tells
    *changed* each relations file it wrote."""
    written: list[str] = []
    for relation in relations:
        section = stand_in_section(relation, reference_id)
        owner_file = file_of(relation.target_id)
        if section is None or owner_file is None:
            continue
        cid = connection_id(relation.target_id, reference_id, str(section["connection_type"]))
        carry_relations(
            owner_file.with_suffix(OUTGOING_SUFFIX), source_entity=relation.target_id,
            carried=[CarriedRelation(cid, section)],
        )
        changed(owner_file.with_suffix(OUTGOING_SUFFIX))
        written.append(cid)
    return written


def _what_goes_along(
    promoted_ids: Iterable[str], registry: ArtifactRegistry, reference_ids: Iterable[str],
) -> frozenset[str]:
    """The ends a promoted entity's relation may have and go along: what is promoted with it, what the
    enterprise holds, and what the engagement refers to there."""
    return frozenset(
        stable_id(one) for one in (*promoted_ids, *registry.enterprise_entity_ids(), *reference_ids)
    )


def relations_going_along(
    promoted_ids: list[str], *, registry: ArtifactRegistry, reference_ids: Iterable[str],
) -> list[str]:
    """Every relation the promoted entities own that is promoted with them, by its id in the engagement:
    all of them but the leaving ones. Not a selection — a promoted entity is replaced by a reference, which
    owns no directed relation, so none of its relations can be kept back."""
    goes_along = _what_goes_along(promoted_ids, registry, reference_ids)
    return [
        connection_id(source, str(section["target_entity"]), str(section["connection_type"]))
        for source in promoted_ids
        if (source_file := registry.find_file_by_id(source)) is not None
        for section in relations_of(source_file)
        if stable_id(str(section["target_entity"])) in goes_along
    ]


def plan_leaving_relations(
    promoted_ids: list[str],
    *,
    registry: ArtifactRegistry,
    repo: ArtifactRepository,
    reference_ids: Iterable[str],
    stated: Mapping[str, str],
    catalogs: RuntimeCatalogs | None,
    schema_errors: list[str],
    warnings: list[str],
) -> list[LeavingRelation]:
    """The leaving relations of a plan, read from the repositories it is planned over. Adds the refusal for
    relations nobody decided to `schema_errors`, and a warning for each stated outcome that names none."""
    from src.infrastructure.app_bootstrap import process_runtime_catalogs  # noqa: PLC0415

    goes_along = _what_goes_along(promoted_ids, registry, reference_ids)

    def name_of(entity_id: str) -> str:
        record = repo.get_entity(entity_id)
        return record.name if record is not None else entity_id

    relations = leaving_relations(
        promoted_ids,
        entities=EngagementEntities(
            file_of=registry.find_file_by_id, name_of=name_of,
            type_of=lambda entity_id: effective_endpoint(registry, entity_id).entity_type,
        ),
        goes_along=lambda target: stable_id(target) in goes_along,
        semantics=(catalogs or process_runtime_catalogs()).connections,
        stated=stated,
    )
    if (refusal := undecided_error(relations)) is not None:
        schema_errors.append(refusal)
    warnings.extend(
        f"relation_outcomes names {key}, which is not a relation leaving the promoted set — ignored"
        for key in unknown_outcome_keys(stated, relations)
    )
    return relations


def leaving_relation_rows(relations: Iterable[LeavingRelation]) -> list[dict[str, object]]:
    """The leaving relations of a plan as every surface answers them."""
    return [
        {
            "connection_id": one.connection_id, "source_id": one.source_id, "source_name": one.source_name,
            "target_id": one.target_id, "target_name": one.target_name, "connection_type": one.connection_type,
            "choices": list(one.choices), "outcome": one.outcome, "stand_in": one.stand_in or None,
        }
        for one in relations
    ]
