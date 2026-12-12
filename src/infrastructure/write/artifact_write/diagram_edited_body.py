"""The body an edit of a diagram stores, and what the diagram records as drawn by it.

An edit arrives at a body one of three ways: drawn again from the diagram's elements, where they are its
body and the edit states something the picture is drawn from; supplied by the caller; or kept as stored,
with only what the renderer states in it brought up to date. Whichever it is, the two reference lists then
follow it by the same rules: a list the caller states is kept whole, a stored one loses what the new body
no longer draws, and neither keeps a reference that resolves to nothing.

`edit_diagram` decides everything the edit states and hands it here; this decides the body and its record,
and nothing else of the file.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from src.application.modeling.artifact_write_layout import ensure_puml_layout, rebuild_puml_layout
from src.application.verification.artifact_verifier import ArtifactVerifier
from src.application.verification.artifact_verifier_registry import ArtifactRegistry
from src.domain.diagrams.bindings import scope_entity_ids

from .diagram_body_drawing import DiagramElements, DrawnBody, body_drawn_from_elements, body_from_supplied_puml
from .diagram_body_preparation import _restate_generated_declarations, _with_instances_restated
from .diagram_recorded_entities import connections_a_body_draws, recorded_entities_a_body_draws
from .diagram_references import (
    _merge_reference_ids,
    _prune_unknown_references,
    diagram_entities_are_authoritative,
)


@dataclass(frozen=True, slots=True)
class RecordedReferences:
    """The diagram's two reference lists as an edit arrives at its body with them."""

    #: The caller's entity list in full spellings, kept whole; None where the edit states none.
    stated_entity_ids: list[str] | None
    #: The stated list, else the one carried from the stored diagram.
    entity_ids: list[str] | None
    #: The caller's connection list; None where the edit states none.
    stated_connection_ids: list[str] | None
    #: The list carried from the stored diagram. Kept apart from the caller's on purpose: merging a caller's
    #: own argument with what a new body draws is right, and carrying the stored value across a body
    #: replacement is the defect — a connection the new body stopped drawing kept its reference.
    stored_connection_ids: list[str] | None
    #: The stated list, else the stored one.
    connection_ids: list[str] | None


@dataclass(frozen=True, slots=True)
class EditedBody:
    """The body to store, the lists that record what it draws, and what left them with this edit."""

    puml_body: str
    entity_ids_used: list[str] | None
    connection_ids_used: list[str] | None
    removed_entity_ids: list[str]
    removed_connection_ids: list[str]


def body_an_edit_stores(
    *,
    puml: str | None,
    rebuild_layout: bool,
    redraws: bool,
    stored_body: str,
    elements: DiagramElements | None,
    diagram_entities: object,
    raw_bindings: list[dict[str, object]],
    references: RecordedReferences,
    name: str,
    edge_labels: dict[str, str] | None,
    diagram_type: str,
    repo_root: Path,
    verifier: ArtifactVerifier,
    registry: ArtifactRegistry | None,
) -> EditedBody:
    """The body of an edit that supplies *puml*, or — where *redraws* says it states something the picture is
    drawn from — draws *elements* again, or keeps *stored_body*; with *references* brought into line with it.

    *elements* is None for a diagram whose elements are not a mapping; *diagram_entities* is what the diagram
    states of its instances, restated in a body this edit did not render, and *raw_bindings* what binds its
    parts to the model. *registry* is the repository as the writer reads it.
    """
    entity_ids, stored_connection_ids = references.entity_ids, references.stored_connection_ids
    # Determine PUML body: drawn from the elements, where they are the diagram's body; else the one supplied.
    drawn: DrawnBody | None = None
    if (
        elements is not None
        and puml is None
        and redraws
        and diagram_entities_are_authoritative(verifier, diagram_type)
    ):
        drawn = body_drawn_from_elements(
            elements, diagram_type=diagram_type, name=name, repo_root=repo_root, verifier=verifier,
            edge_labels=edge_labels,
        )
        if scope_entity_ids(elements.bindings):
            # A projection of a scope decides what the diagram draws, and so what it records: what was
            # stored is what an earlier projection drew. Carried, an entity the model has since moved
            # out of the scope stayed recorded on a picture that no longer drew it.
            entity_ids, stored_connection_ids = references.stated_entity_ids, None
    elif puml is not None:
        drawn = body_from_supplied_puml(
            puml, diagram_type=diagram_type, repo_root=repo_root,
            arrange=rebuild_puml_layout if rebuild_layout else ensure_puml_layout,
        )
    removed_entity_ids: list[str] = []
    if drawn is not None:
        puml_body = drawn.puml_body
        if references.stated_entity_ids is None:  # a stored list follows the new body; a stated one is kept
            entity_ids, removed_entity_ids = recorded_entities_a_body_draws(
                entity_ids, puml_body=puml_body, raw_bindings=raw_bindings, registry=registry)
        entity_ids = _merge_reference_ids(entity_ids, drawn.entity_ids)
    else:
        # No body supplied. A sync asked for the picture to be rebuilt, so its generated
        # ranking is recomputed; every other edit — a rename, a binding, a status change —
        # leaves the stored body exactly as the author last left it.
        puml_body = rebuild_puml_layout(stored_body) if rebuild_layout else stored_body
        # Except the generated declarations it inlines, which the author never wrote: a palette or
        # a line style is the ontology's, and a body that keeps its own copy had no way of hearing
        # about a change to one. The only route by which a manual-layout diagram hears at all.
        puml_body = _restate_generated_declarations(puml_body, repo_root, diagram_type)

    # What the *diagram* states about its instances (labels, icons) reaches a rendered body through the
    # renderer, and a body that arrived already written — supplied, or kept as laid out — only here.
    puml_body = _with_instances_restated(puml_body, diagram_entities, diagram_type, verifier, entity_ids)

    # One reconcile, above both ways a body arrives. They differ only in how the fresh reference set
    # was obtained — rendered from `diagram-entities`, or read off a supplied `puml` — and both end
    # by handing it to the same question, so the answer is stated once.
    connection_ids, removed_connection_ids = connections_a_body_draws(
        drawn, references.connection_ids, caller_supplied=references.stated_connection_ids,
        stored=stored_connection_ids, recorded_entities=entity_ids if removed_entity_ids else None)

    # Drop references to entities/connections that no longer exist (e.g. after a rename or
    # delete) so a stale cached reference cannot leave the diagram permanently unwritable.
    entity_ids, connection_ids = _prune_unknown_references(registry, entity_ids, connection_ids)
    return EditedBody(puml_body, entity_ids, connection_ids, removed_entity_ids, removed_connection_ids)
