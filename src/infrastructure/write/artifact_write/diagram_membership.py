"""Changing which artifacts a diagram draws, as one operation with one meaning.

``entity_ids`` meant two different things on the two tools. On ``artifact_create_diagram`` it is the
membership: the PUML body is generated from it. On ``artifact_edit_diagram`` it only rewrote
``entity-ids-used`` and left the body alone — so removing an entity produced a diagram that *looked*
updated, still drew the entity, and still blocked its deletion; and the next ``puml="auto-sync"`` put
the reference back, because a reconcile unions the body's entities with the frontmatter's. The REST
replace route had it right all along: it resolves the selection and regenerates.

So membership is now one named operation, and it is honoured only where ``entity-ids-used`` *is* the
membership. Three kinds of diagram own their picture differently, and for those the request is refused
with the way to do it rather than half-performed:

* **model-backed** — a projector draws it from a scope binding; membership follows the model;
* **standalone** — ``diagram-entities`` is the membership, and the body is rendered from it;
* **manual-layout** — the author has ruled their body better than any regeneration, and sync keeps it
  verbatim, so a frontmatter-only change would be undone by the next reconcile.

Passing ``puml`` alongside ``entity_ids`` is a different request and stays as it was: the caller is
supplying both the picture and the membership, and reference inference reconciles them.
"""

from __future__ import annotations

from pathlib import Path
from typing import NamedTuple

from src.application.verification.artifact_verifier import ArtifactVerifier
from src.domain.diagrams.bindings import SCOPE_KEYS, scope_entity_ids
from src.domain.diagrams.diagram_type_field import stated_diagram_type
from src.domain.diagrams.rendering_options import options_as_stored, stated_options
from src.infrastructure.rendering.diagram_selection import connections_among, resolve_diagram_selection

from .coerce import as_optional_str_list
from .diagram_edit import declared_rendering_options
from .diagram_generated_body import generated_body, instance_statements
from .diagram_references import diagram_entities_are_authoritative, full_entity_spellings
from .parse_existing import ParsedDiagram


def is_scope_bound(parsed: ParsedDiagram) -> bool:
    """True when the diagram is owned by a projector (has a scoped-by binding or the shorthand)."""
    if scope_entity_ids(parsed.bindings):
        return True
    diagram_entities = parsed.frontmatter.get("diagram-entities")
    return isinstance(diagram_entities, dict) and any(
        diagram_entities.get(key) for key in SCOPE_KEYS
    )


def is_standalone(parsed: ParsedDiagram, verifier: ArtifactVerifier) -> bool:
    """True when the diagram's body is rendered from its own ``diagram-entities`` and it is not scope-bound.

    Standalone diagrams store their full entity/connection set in frontmatter (without a projector
    binding). They must be re-rendered, not reconciled via entity-ids-used, so deletion on empty
    inference is never correct for them.

    **Asked of the diagram type**, through `diagram_entities_are_authoritative`, never read off the
    shape of the key. The same key means two things: for a C4, activity, sequence, datatype or GSN
    diagram it is the membership; for an ArchiMate diagram it holds only statements about instances the
    model supplies — ``display_labels``, ``occurrence``, ``display_icons``, ``type_icons``. Reading "any
    dict" as standalone made the first label or icon on an ArchiMate diagram change who owned it: a
    membership edit was refused, and a sync kept references the model had dropped (B96).
    """
    de = parsed.frontmatter.get("diagram-entities")
    return (
        isinstance(de, dict)
        and not is_scope_bound(parsed)
        and diagram_entities_are_authoritative(verifier, stated_diagram_type(parsed.frontmatter))
    )


def membership_refusal(
    parsed: ParsedDiagram, verifier: ArtifactVerifier, *, manual_layout: bool | None = None,
) -> str | None:
    """Why this diagram's membership cannot be set through ``entity_ids``, or None if it can.

    Each message names the operation that *does* change what the diagram draws, because a refusal
    whose only content is "no" leaves the caller to guess — and guessing is what produced the
    delete-and-recreate workaround this operation exists to remove.

    ``manual_layout`` is what the same edit states about the body's ownership, None where it states
    nothing. False hands the body back to the generator, so an edit that says so and names the
    members is one request; read against the stored flag alone it was refused with the advice to do
    what it was doing.
    """
    if is_scope_bound(parsed):
        return (
            "This diagram is model-backed: a projector draws it from its scoped-by binding, so its "
            "membership follows the model rather than a list. Change the binding's target, or the "
            "model beneath it, and refresh with puml='auto-sync'."
        )
    if is_standalone(parsed, verifier):
        return (
            "This diagram's membership is its diagram-entities, which the body is rendered from — "
            "entity-ids-used only records what those entities reference. Pass diagram_entities to "
            "change what it draws."
        )
    if parsed.frontmatter.get("manual-layout") is True and manual_layout is not False:
        return (
            "This diagram is manual-layout: its body is kept verbatim, so a membership change alone "
            "would leave the removed entity drawn and the next sync would record it again. Pass puml "
            "with the new body alongside entity_ids, or set manual_layout=false to let the body be "
            "generated."
        )
    return None


class RenderedMembership(NamedTuple):
    """What an edit must write so the diagram draws exactly the members it was given.

    Named *and* unpackable: the caller folds all three into the edit it is already making, and reading
    `puml, entity_ids, connection_ids = …` at that call site says what arrives.
    """

    puml: str
    entity_ids_used: list[str]
    connection_ids_used: list[str]
    authored_groupings: list[dict[str, object]]


def rendered_membership(
    *,
    repo_root: Path,
    store: object,
    verifier: ArtifactVerifier,
    artifact_id: str,
    entity_ids: list[str] | None,
    connection_ids: list[str] | None,
    authored_groupings: list[dict[str, object]] | None = None,
    manual_layout: bool | None = None,
    diagram_entities: dict[str, object] | None = None,
    rendering_options: dict[str, str] | None = None,
) -> RenderedMembership:
    """Resolve a stated membership into a body and the references that match it.

    Returns the fields rather than performing the write, so a membership change composes with
    everything else one edit call may carry — a rename, a status change, a group move — instead of
    being a separate write that silently drops them.

    ``connection_ids`` omitted beside stated ``entity_ids`` means "whatever the model connects these
    members with", the rule ``artifact_create_diagram`` already applies — not "keep the old list",
    which would retain connections to entities that just left. Where ``entity_ids`` is omitted too,
    the edit states nothing about what is drawn — it is regrouping the same picture — and both stored
    lists are kept: read as "whatever the model connects", a new box adopted every relation the
    author had chosen not to draw. Raises ``ValueError`` with the alternative when the
    diagram's body is not the generator's to rewrite; ``manual_layout=False`` in the same edit hands
    it back.

    ``diagram_entities`` is what the same edit states about the diagram's drawings, None where it
    states nothing and the stored statements stand. Either way the body draws them (`generated_body`), and
    with the rendering options the diagram stores, *rendering_options* laid over them.
    """
    parsed = _stored_diagram(repo_root, verifier, artifact_id)
    refusal = membership_refusal(parsed, verifier, manual_layout=manual_layout)
    if refusal is not None:
        raise ValueError(refusal)

    fm = parsed.frontmatter
    # In full, where the caller's statement enters: the model's connections are found by the ids their
    # endpoints are recorded under, so members named in the short form drew no relation between them.
    stated = full_entity_spellings(entity_ids, verifier.registry)
    members = stated if stated is not None else (as_optional_str_list(fm.get("entity-ids-used")) or [])
    if connection_ids is not None:
        wanted_connections = connection_ids
    elif stated is None:
        wanted_connections = as_optional_str_list(fm.get("connection-ids-used")) or []
    else:
        wanted_connections = connections_among(store, members)
    entities, connections, entity_ids_used, connection_ids_used = resolve_diagram_selection(
        store, members, wanted_connections
    )

    raw_groupings = fm.get("authored-groupings")
    stored = [g for g in raw_groupings if isinstance(g, dict)] if isinstance(raw_groupings, list) else []
    # Supplied groupings replace the stored ones wholesale, as membership does: a caller listing the
    # boxes it wants is stating them all, and merging would make a group impossible to delete.
    groupings = stored if authored_groupings is None else authored_groupings
    return RenderedMembership(
        puml=generated_body(
            parsed, entities, connections, repo_root=repo_root, verifier=verifier, groupings=groupings,
            instances=instance_statements(parsed, diagram_entities),
            rendering_options=options_as_stored(
                declared_rendering_options(verifier, stated_diagram_type(fm)), stated_options(fm), rendering_options,
            ),
        ),
        entity_ids_used=entity_ids_used,
        connection_ids_used=connection_ids_used,
        authored_groupings=groupings,
    )


def rendering_options_redraw_the_body(repo_root: Path, verifier: ArtifactVerifier, artifact_id: str) -> bool:
    """Whether a change of the stored diagram's rendering options is drawn by regenerating its body from the
    model, as a membership change is — true exactly where its body is the generator's to rewrite. A body drawn
    from the diagram's own elements is redrawn by the edit itself, and one kept as written is not redrawn."""
    return membership_refusal(_stored_diagram(repo_root, verifier, artifact_id), verifier) is None


class EditDrawing(NamedTuple):
    """The body and membership an edit writes: as stated, or regenerated where the edit asks for that."""

    puml: str | None
    entity_ids_used: list[str] | None
    connection_ids_used: list[str] | None
    authored_groupings: list[dict[str, object]] | None


def drawn_for_edit(
    *,
    repo_root: Path,
    store: object,
    verifier: ArtifactVerifier,
    artifact_id: str,
    puml: str | None,
    entity_ids: list[str] | None,
    connection_ids: list[str] | None,
    authored_groupings: list[dict[str, object]] | None,
    manual_layout: bool | None,
    diagram_entities: dict[str, object] | None,
    rendering_options: dict[str, str] | None,
) -> EditDrawing:
    """What one diagram edit draws, for every surface that edits a diagram.

    An edit that states a membership or groupings without a body has the picture regenerated from them,
    so a removal is a removal and a box appears; a diagram whose body is not the generator's to rewrite is
    refused (`rendered_membership`). An edit that states only rendering options redraws a body the model
    generates, as a membership change does. Anything else is written as stated.
    """
    states_membership = entity_ids is not None or connection_ids is not None or authored_groupings is not None
    redraws_for_options = rendering_options is not None and not states_membership and puml is None and (
        rendering_options_redraw_the_body(repo_root, verifier, artifact_id))
    if puml is None and (states_membership or redraws_for_options):
        drawn = rendered_membership(
            repo_root=repo_root, store=store, verifier=verifier, artifact_id=artifact_id,
            entity_ids=entity_ids, connection_ids=connection_ids, authored_groupings=authored_groupings,
            manual_layout=manual_layout, diagram_entities=diagram_entities, rendering_options=rendering_options,
        )
        return EditDrawing(*drawn)
    return EditDrawing(puml, entity_ids, connection_ids, authored_groupings)


def _stored_diagram(repo_root: Path, verifier: ArtifactVerifier, artifact_id: str) -> ParsedDiagram:
    from src.application.repo_path_helpers import diagram_source_root  # noqa: PLC0415

    from .named_diagram import diagram_a_write_names  # noqa: PLC0415
    from .parse_existing import parse_diagram_file  # noqa: PLC0415

    _find = verifier.registry.find_file_by_id if verifier.registry is not None else None
    diagram_path = diagram_a_write_names(repo_root, artifact_id, _find)
    if diagram_path is None:
        raise ValueError(f"Diagram '{artifact_id}' not found under {diagram_source_root(repo_root)}")
    return parse_diagram_file(diagram_path)
