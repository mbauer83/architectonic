"""Candidate operations shared by the HTTP and MCP transports.

A stress analysis is started in `analysis_start` and read in `analysis_reads`, over these candidates.

**The model is read as the principal the service acts for reads it** (`reader_scope()`, bound by the
transport before the service is built): what a candidate is drawn on, compared with and saved as is what
that reader may see. An entity, relation or diagram outside it is absent, as one that does not exist is,
and nothing counts it (`application.artifacts.scoped_store`). The candidates themselves, and the version
of the model a change is recorded against, are not content a reader is narrowed in — **but what a candidate
names in the model is** (`candidate_reach`): its record is answered without what its reader may not see,
with a count of it (`outside_reach`); their edit keeps it, and an edit naming it is refused.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import replace
from itertools import chain
from pathlib import Path
from typing import Any

from src.application.artifacts.repository import ArtifactRepository
from src.application.artifacts.scoped_store import read_through
from src.application.artifacts.store_reach import StoreReach
from src.application.artifacts.visibility import reader_scope
from src.application.change_sets.base import record_revision
from src.application.change_sets.candidate_apply import TERMINAL, application_of
from src.application.change_sets.candidate_architecture import CandidateArchitecture
from src.application.change_sets.candidate_reach import (
    kept_outside_reach,
    names_of,
    operations_naming,
    refuse_what_is_not_read,
    within_reach,
)
from src.application.change_sets.candidate_reads import (
    answered_record,
    comparison,
    created_beneath,
    reading_beneath,
    reading_with,
    rebase,
    standing_report,
    wire_standing,
)
from src.application.change_sets.candidate_recorded_form import from_mapping, to_mapping
from src.application.change_sets.candidate_work import conflicts_between
from src.application.change_sets.change_set import ChangeSet
from src.application.change_sets.created_names import chosen_ids, named_by_id, named_in_sentence
from src.application.change_sets.recorded_form import from_mapping as set_from_mapping
from src.application.change_sets.recorded_form import operation_to_mapping
from src.application.change_sets.recorded_form import to_mapping as set_to_mapping
from src.application.change_sets.recording import recorded
from src.application.change_sets.stacking import drawn_on, stack_of
from src.application.identifier_allocator import get_default_allocator
from src.application.modeling.artifact_write import generate_entity_id
from src.application.modeling.diagram_layout_statement import DeclaresElementKinds
from src.application.response_shaping import page_body
from src.application.verification.artifact_verifier_registry import ArtifactRegistry
from src.application.viewpoints.placed_occurrences import resolve_placed_entities
from src.domain.artifact_id import canonical_entity_key
from src.domain.modules.module_types import EntityTypeName
from src.domain.ontology_representation.artifact_types import DiagramRecord
from src.domain.paging import PageRequest, SortKey, page_in_order
from src.domain.repository.repo_default_stress_analysis import STRESS_ANALYSIS
from src.infrastructure.app_bootstrap import get_module_registry
from src.infrastructure.artifact_index import shared_artifact_index
from src.infrastructure.candidates.apply import write_operations
from src.infrastructure.candidates.hosting import refuse_unless_it_hosts
from src.infrastructure.candidates.record_checks import refuse_what_the_write_refuses
from src.infrastructure.candidates.references import held_by
from src.infrastructure.candidates.repository import (
    KIND,
    CandidateArchitectureStore,
    CandidateConflict,
    NotStored,
)
from src.infrastructure.candidates.scope_drawing import drawing as scope_drawing


class CandidateService:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.store = CandidateArchitectureStore(root)
        self.index = shared_artifact_index(root)
        scope = reader_scope()
        #: The model as this service's principal reads it: what candidates are drawn on and read against.
        self.model = ArtifactRepository(self.index, scope=scope)
        self.registry = ArtifactRegistry(read_through(self.index, scope))
        #: What this principal reaches of the model, for what a candidate names in it.
        self.reach = StoreReach.of(self.index, scope)

    def list(self) -> list[dict[str, Any]]:
        return [{"id": c.id, "name": c.name, "description": c.description, "state": c.state, "parent": c.parent_id,
                 "scope": list(c.scope), "diagram": c.diagram, "operations": len(c.changes.operations),
                 "outside_reach": seen.outside}
                for seen in (within_reach(stored, self.reach) for stored in self.store.list())
                for c in (seen.candidate,)]

    def list_page(self, request: PageRequest) -> dict[str, Any]:
        """One page of the candidates, by id: what both surfaces answer for a listing."""
        return page_body(page_in_order(self.list(), key=_candidate_position, request=request))

    def resolved(self, ref: str) -> str:
        """The id the candidate is stored under, for *ref* in either spelling; refused as not found."""
        return self.store.require(ref).id

    def read(self, ref: str) -> dict[str, Any]:
        """The candidate as its reader is answered it (`_answered`), and the version of its stored record."""
        candidate = self.store.require(ref)
        return {**self._answered(candidate), "version": record_revision(to_mapping(candidate))}

    def _answered(self, candidate: CandidateArchitecture) -> dict[str, Any]:
        """What the reader may see of *candidate* (`answered_record`), and how many of its items they may not."""
        seen = within_reach(candidate, self.reach)
        return {"record": answered_record(seen.candidate, self.store), "outside_reach": seen.outside}

    def save(
        self, record: Mapping[str, Any], based_on: str | None, *, ref: str | None = None, applied: bool = False,
    ) -> dict[str, Any]:
        body = dict(record)
        if ref and canonical_entity_key(str(body.get("id", ref))) != canonical_entity_key(ref):
            raise ValueError("The addressed candidate and record id must agree.")
        body["id"] = ref or body.get("id") or generate_entity_id(str(KIND.id_prefix), str(body.get("name") or ""))
        if (parent := body.get("parent")) and (beneath := self.store.find(str(parent))) is not None:
            body["parent"] = beneath.id  # a parent is held under the id it is stored by, however it was named
        candidate = from_mapping(body)
        answered = self._answered(candidate)  # before the write: an answer that fails must not follow one
        version = self.store.save(candidate, based_on, applied=applied)
        return {**answered, "version": version}

    def create(self, record: Mapping[str, Any], edits: Sequence[Mapping[str, Any]] = ()) -> dict[str, Any]:
        """A new candidate from its header, with *edits* recorded, in one write.

        A header that names the diagram it is drawn on and states no scope is scoped by what the diagram draws;
        a diagram whose type does not host candidates is refused (`hosting`).
        """
        body = {key: value for key, value in record.items() if value is not None}
        refuse_what_is_not_read(_header_names(body), frozenset(), self.reach)
        body.setdefault("state", "draft")
        body.setdefault("changes", set_to_mapping(ChangeSet((), self.index.read_model_version().etag)))
        if diagram := body.get("diagram"):
            drawing = self.hosting(str(diagram))
            body["diagram"] = drawing.artifact_id
            if "scope" not in body:
                # A diagram may draw one entity more than once; the scope is the entities, each once.
                placed = resolve_placed_entities(dict(drawing.extra), self.registry)
                body["scope"] = list(dict.fromkeys(canonical_entity_key(e.artifact_id) for e in placed))
        if edits:
            body["id"] = body.get("id") or generate_entity_id(str(KIND.id_prefix), str(body.get("name") or ""))
            body = to_mapping(self._recorded_all(from_mapping(body), edits))
        return self.save(body, None)

    def delete(self, ref: str, *, based_on: str | None = None, dry_run: bool = False) -> dict[str, Any]:
        """Delete a candidate nothing refers to, or say what refers to it.

        Refused (409) while a candidate stacks on it, an analysis starts from it, an analysis's verdicts
        or adaptations name it, or it is integrated — an integrated candidate is the record of what was
        written to the model. *based_on*, when given, is the version the caller read: a candidate changed
        since is not deleted unseen. A dry run answers what a deletion would do and deletes nothing.
        """
        candidate = self.store.require(ref)
        ref = candidate.id
        version = record_revision(to_mapping(candidate))
        if based_on is not None and based_on != version:
            raise CandidateConflict(
                f"The candidate changed: its current version is {version}. Read it before deleting it."
            )
        if candidate.target_state is not None:
            raise CandidateConflict(
                f"{ref} is in the model as a target state, which names it. Move it into the baseline first."
            )
        if candidate.state == "integrated":
            raise CandidateConflict(
                f"{ref} is integrated, and is kept as the record of what was written to the model. "
                "An integrated candidate is not deleted."
            )
        refusal = self._held_by(ref)
        if refusal:
            raise CandidateConflict(f"{ref} cannot be deleted: {refusal}")
        if not dry_run:
            self.discard(ref, version)
        return {"candidate": ref, "dry_run": dry_run, "deleted": not dry_run, "version": version}

    def _held_by(self, ref: str) -> str | None:
        """What still refers to the candidate *ref*, naming only the analyses this reader may read (`held_by`)."""
        analyses = self.index.list_documents(doc_type=STRESS_ANALYSIS)
        return held_by(ref, self.store.list(), analyses, self.root, self.reach.finds)

    def discard(self, ref: str, based_on: str | None = None) -> None:
        """Take the candidate *ref* away without the checks a deletion makes: for taking back a candidate the
        same operation has just created, when the rest of that operation is refused."""
        self.store.delete(ref, based_on)

    def rebase(self, ref: str, based_on: str) -> dict[str, Any]:
        """Write each drifted operation again against the model as it stands now. Nothing drifted, nothing changes."""
        found = self.store.require(ref)
        # A candidate in the model as a target state is re-based too: the move applies its operations.
        candidate = found if found.target_state else _a_draft(found, "re-based")
        ref = candidate.id
        moved = rebase(candidate, self.store, self.registry, self.index.read_model_version().etag)
        return self.save(to_mapping(moved), based_on, ref=ref)

    def apply(self, ref: str, *, dry_run: bool) -> dict[str, Any]:
        """Write the candidate's operations onto the model in one transaction, then mark it integrated.

        A dry run answers what would be written and the refusal, if any. A real apply that is refused
        raises it, and leaves both the model and the candidate as they were.
        """
        candidate = self.store.require(ref)
        ref = candidate.id
        application = application_of(candidate, self.store, self.registry)
        written = None if application.refusal else write_operations(application, self.root, dry_run=dry_run)
        refusal = application.refusal or (written.refusal if written else None)
        if refusal and not dry_run:
            raise CandidateConflict(refusal)
        integrated = bool(written and written.committed) and self._mark_integrated(candidate)
        return {
            "candidate": ref, "dry_run": dry_run, "integrated": integrated, "refusal": refusal,
            "operation_id": written.operation_id if written else None,
            "standing": wire_standing(application.standing, application.ids),
        }

    def _mark_integrated(self, applied: CandidateArchitecture) -> bool:
        """Record that *applied*'s operations are in the model, once they are.

        The write has committed by now, so a header edit made meanwhile (a rename, say) is no reason to
        answer as if nothing happened: the candidate is read again and marked over its current version.
        Only operations changed since the apply read them leave it unmarked, since the model then holds
        what the candidate no longer says; a retried apply finds them written and marks it.
        """
        for _attempt in range(3):
            current = self.store.require(applied.id)
            if current.state == "integrated":
                return True
            if current.changes != applied.changes:
                return False
            try:
                self.store.save(
                    replace(current, state="integrated"), record_revision(to_mapping(current)), applied=True,
                )
            except CandidateConflict:
                continue
            return True
        return False

    def edit(self, ref: str, based_on: str, patch: Mapping[str, Any]) -> dict[str, Any]:
        """*patch* over *ref*'s header, written over *based_on*; a diagram it names must host candidates."""
        if diagram := patch.get("diagram"):
            self.hosting(str(diagram))
        stored = self.store.require(ref)
        seen = within_reach(stored, self.reach).candidate
        changes = set_from_mapping(patch["changes"]).operations if patch.get("changes") else ()
        refuse_what_is_not_read(
            (*_header_names(patch), *operations_naming(changes)), self._answerable(seen), self.reach,
        )
        edited = kept_outside_reach(stored, from_mapping(to_mapping(seen) | dict(patch)), self.reach)
        return self.save(to_mapping(edited), based_on, ref=stored.id)

    def _answerable(self, seen: CandidateArchitecture) -> frozenset[str]:
        """What a reader answered *seen* may name back: what it names, and the ids its stack's creates chose."""
        chosen = chosen_ids(layer.changes for layer in stack_of(seen, self.store.find)).values()
        return names_of(seen) | {canonical_entity_key(one) for one in chosen}

    def record(self, ref: str, based_on: str, edits: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
        """Record *edits* among the candidate's operations, in order, as one write over *based_on*.

        Each edit's base is read from the stack beneath it, with the edits before it in the list laid
        over: the list reads as the same edits recorded one call each, and all of it is written or none.
        A create that names no id is given one, minted from its type and name.
        """
        candidate = _a_draft(self.store.require(ref), "given new operations")
        # Recorded over what the reader sees, so a drop finds nothing of what they cannot; the rest is laid back.
        seen = within_reach(candidate, self.reach).candidate
        recorded_all = kept_outside_reach(candidate, self._recorded_all(seen, edits), self.reach)
        return self.save(to_mapping(recorded_all), based_on, ref=candidate.id)

    def _recorded_all(
        self, candidate: CandidateArchitecture, edits: Sequence[Mapping[str, Any]],
    ) -> CandidateArchitecture:
        created = created_beneath(candidate, self.store)
        answerable = self._answerable(candidate)
        before = candidate.changes.operations
        for edit in edits:
            intent = _with_minted_id(edit)
            named = [
                str(intent[part]) for part in ("artifact_id", "source_entity", "target_entity") if intent.get(part)
            ]
            chosen = {canonical_entity_key(one) for one in chosen_ids([candidate.changes]).values()}
            refuse_what_is_not_read(
                named if intent.get("op") not in _NAMING_NOTHING else (), answerable | chosen, self.reach,
            )
            beneath = reading_beneath(candidate, self.store, self.registry, named)
            candidate = recorded(candidate, intent, beneath, created)
        # Judged once the whole list is laid over: an edit may name what a later one of the same call creates.
        changed = [operation for operation in candidate.changes.operations if operation not in before]
        refuse_what_the_write_refuses(
            changed, reading_with(candidate, self.store, self.registry), self.registry, self.root,
        )
        return candidate

    def compare(
        self, ref: str, base: str, naive: str | None, diagram: str | None, ontology: DeclaresElementKinds,
    ) -> dict[str, Any]:
        """*ref* against *base*, with the drawing it is read on: *diagram*, else what its stack is drawn on."""
        candidate = self.store.require(ref)
        if diagram:
            self.hosting(diagram)
        result = comparison(candidate, self.store, self.registry, base=base, naive=naive)
        stack = stack_of(candidate, self.store.find)
        drawing = self.drawing(diagram or drawn_on(stack), [ref for layer in stack for ref in layer.scope],
                               candidate.name, ontology)
        return result | ({"drawing": drawing} if drawing else {})

    def hosting(self, diagram: str) -> DiagramRecord:
        """The stored diagram *diagram* names, refused where none is stored or its type hosts no candidate."""
        drawing = self.model.get_diagram(diagram)
        if drawing is None:
            raise NotStored(f"No diagram {diagram} is stored.")
        return refuse_unless_it_hosts(drawing)

    def drawing(
        self, diagram: str | None, scope: Sequence[str], name: str, ontology: DeclaresElementKinds,
    ) -> dict[str, Any] | None:
        """The stored *diagram*'s geometry, else a view generated from *scope*; None where there is neither."""
        return scope_drawing(self.model, diagram, scope, name, self.root, ontology)

    def check(self, ids: Sequence[str]) -> dict[str, Any]:
        selected = [self.store.require(ref) for ref in ids]
        if not selected or len({candidate.id for candidate in selected}) != len(selected):
            raise ValueError("Select one or more distinct candidates.")
        layers = {}
        for candidate in selected:
            # A draft may be applied, so it may be checked: the check is how an applier sees what else
            # touches the same things. A terminal candidate has nothing left to integrate.
            if candidate.state in TERMINAL:
                raise ValueError(
                    f"{candidate.id} is {candidate.state}; only a draft or an offered candidate is checked."
                )
            layers.update((c.id, within_reach(c, self.reach).candidate) for c in stack_of(candidate, self.store.find))
        # Answered as a caller names what the layers create: by the id each create chose (`created_names`).
        chosen = chosen_ids(layer.changes for layer in layers.values())
        return {"candidates": [candidate.id for candidate in selected], "overlaps": [
            {"kind": overlap.kind, "subject": named_in_sentence(overlap.subject, chosen), "parties": [
                {"set_id": p.set_id, "operation": operation_to_mapping(named_by_id(p.operation, chosen))}
                for p in overlap.parties
            ]} for overlap in conflicts_between(tuple(layers.values()))
        ]}

    def standing(self, ref: str) -> dict[str, Any]:
        candidate = within_reach(self.store.require(ref), self.reach).candidate
        return {"candidate": candidate.id, "standing": standing_report(candidate, self.store, self.registry)}


def _a_draft(candidate: CandidateArchitecture, done: str) -> CandidateArchitecture:
    """*candidate*, refused (409, a state conflict) unless it is a draft, saying how to make it one."""
    if candidate.state == "draft":
        return candidate
    if candidate.state == "candidate":
        raise CandidateConflict(
            f"{candidate.id} is offered (state candidate); only a draft is {done}. Return it to draft first "
            "(candidate_edit, or PATCH, with state draft)."
        )
    raise CandidateConflict(f"{candidate.id} is {candidate.state}, which is final; only a draft is {done}.")


def _with_minted_id(edit: Mapping[str, Any]) -> Mapping[str, Any]:
    """*edit*, or for a create that names no id, the create with one minted as the write path mints one."""
    if edit.get("op") != "create_entity" or edit.get("artifact_id"):
        return edit
    fields: Mapping[str, Any] = edit.get("fields") or {}
    minted = minted_entity_id(str(fields.get("artifact_type") or ""), str(fields.get("name") or ""))
    return {**edit, "artifact_id": minted}


def minted_entity_id(artifact_type: str, name: str) -> str:
    """A new id for an entity of *artifact_type* named *name*, minted as the write path mints one."""
    info = get_module_registry().find_entity_type(EntityTypeName(artifact_type))
    if info is None:
        raise ValueError(
            f"A new entity names its artifact_type, and {artifact_type!r} is not one: see the "
            "entity types `artifact_help` lists."
        )
    return str(get_default_allocator().allocate(prefix=info.prefix, name_hint=name))


def _header_names(header: Mapping[str, Any]) -> tuple[str, ...]:
    """What a candidate header or patch names in the model by reference: its scope, answers and satisfies. The
    diagram it names is the hosting check's to refuse (`_hosting`), which answers a hidden one as one not stored."""
    return tuple(str(one) for one in chain.from_iterable(header.get(part) or () for part in _REFERENCES))


#: Edits that name nothing in the model a reader could probe: a create names the id it chooses, and a drop
#: names what the candidate records, which is read as the reader sees it.
_NAMING_NOTHING = frozenset({"create_entity", "drop"})

#: The header fields that name the model by reference.
_REFERENCES = ("scope", "answers", "satisfies")


def _candidate_position(row: dict[str, Any]) -> SortKey:
    """A listed candidate's place: its id, the total order a page of candidates is cut in."""
    return (str(row["id"]),)
