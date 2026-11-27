"""The one mapping between a `Scratchpad` and a plain document.

There is exactly one, because the two consumers want the same thing. The file on disk and the REST
payload were designed to speak the same kebab-case vocabulary on purpose — so a person reading a
response and a person reading the file are reading one document — and writing that mapping twice
would have made the deliberate sameness a coincidence maintained by hand, with two places to drift
and no test able to see the drift until a round trip through the wrong one lost a field.

So: `to_document` and `from_document` here, `yaml.safe_dump` in the repository, and — in
`response` — what a read adds that the file has no business storing.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import TYPE_CHECKING, Any

from src.application.response_shaping import page_body
from src.application.scratchpad.ports import ScratchpadSummary
from src.domain.paging import PageRequest, page_in_order

if TYPE_CHECKING:
    from src.application.scratchpad.lift import LiftPlan, LiftReceipt

from src.domain.scratchpad import (
    Area,
    Group,
    Layout,
    Link,
    ModelRef,
    ModelRefKind,
    Note,
    Point,
    Rect,
    Scratchpad,
    parse_destination,
    scratchpad_from_parts,
)


def drop_empty(mapping: dict[str, Any]) -> dict[str, Any]:
    """Omit what carries no information. A document full of `null`s reads as a document full of
    decisions, and an untyped note should look untyped."""
    return {key: value for key, value in mapping.items() if value not in (None, "", (), [], {})}


def _ref_document(ref: ModelRef | None) -> dict[str, Any] | None:
    return {"artifact-id": ref.artifact_id, "kind": ref.kind} if ref else None


def _ref(raw: object) -> ModelRef | None:
    """An unrecognised `kind` reads as `bound`, the weaker claim: `realized` asserts that a lift
    created the content, which is not something to infer from a typo."""
    if not isinstance(raw, dict) or not raw.get("artifact-id"):
        return None
    kind: ModelRefKind = "realized" if str(raw.get("kind")) == "realized" else "bound"
    return ModelRef(artifact_id=str(raw["artifact-id"]), kind=kind)


def to_document(scratchpad: Scratchpad) -> dict[str, Any]:
    """The aggregate as a plain document, collections in stable id order, layout last.

    Stable order is what makes a no-op save produce no diff; layout last is what keeps an
    afternoon of tidying and an afternoon of thinking in different parts of the file.
    """
    document = drop_empty({
        "artifact-id": scratchpad.artifact_id,
        "artifact-type": "scratchpad",
        "name": scratchpad.name,
        "description": scratchpad.description,
        "version": scratchpad.version,
        "status": scratchpad.status,
        "meta-ontology": scratchpad.meta_ontology,
        "attributes": dict(scratchpad.attributes),
        "areas": [
            drop_empty({
                "id": area.id,
                "label": area.label,
                "permits": drop_empty({
                    "domains": list(area.permitted_domains),
                    "elements": list(area.permitted_element_types),
                    "documents": list(area.permitted_document_types),
                }),
            })
            for area in sorted(scratchpad.areas, key=lambda item: item.id)
        ],
        "notes": [
            drop_empty({
                "id": note.id,
                "title": note.title,
                "body": note.body,
                "destination": note.destination if note.destination != "undecided" else "",
                "domain": note.domain,
                "element-type": note.element_type,
                "specialization": note.specialization,
                "document-type": note.document_type,
                "model-ref": _ref_document(note.model_ref),
                "attributes": dict(note.attributes),
            })
            for note in sorted(scratchpad.notes, key=lambda item: item.id)
        ],
        "groups": [
            drop_empty({"id": group.id, "label": group.label, "members": sorted(group.members)})
            for group in sorted(scratchpad.groups, key=lambda item: item.id)
        ],
        "links": [
            drop_empty({
                "id": link.id,
                "source": link.source,
                "target": link.target,
                "connection-type": link.connection_type,
                "model-ref": _ref_document(link.model_ref),
            })
            for link in sorted(scratchpad.links, key=lambda item: item.id)
        ],
    })
    layout = drop_empty({
        "areas": {key: [rect.x, rect.y, rect.width, rect.height]
                  for key, rect in sorted(scratchpad.layout.areas.items())},
        "notes": {key: [point.x, point.y] for key, point in sorted(scratchpad.layout.notes.items())},
        "groups": {key: [rect.x, rect.y, rect.width, rect.height]
                   for key, rect in sorted(scratchpad.layout.groups.items())},
    })
    if layout:
        document["layout"] = layout
    return document


def from_document(raw: Mapping[str, Any], *, artifact_id: str | None = None) -> Scratchpad:
    """Rebuild and validate. `artifact_id` overrides the document's, so an address in a URL wins
    over one a client put in a body — the two disagreeing is a client bug, not a rename."""

    def rows(key: str) -> list[dict[str, Any]]:
        value = raw.get(key)
        return [row for row in value if isinstance(row, dict)] if isinstance(value, list) else []

    raw_layout = raw.get("layout")
    layout_raw: dict[str, Any] = raw_layout if isinstance(raw_layout, dict) else {}

    def rects(key: str) -> dict[str, Rect]:
        block = layout_raw.get(key)
        return {str(k): Rect(*(float(n) for n in v)) for k, v in block.items()} if isinstance(block, dict) else {}

    points_block = layout_raw.get("notes")
    points = (
        {str(k): Point(float(v[0]), float(v[1])) for k, v in points_block.items()}
        if isinstance(points_block, dict) else {}
    )

    return scratchpad_from_parts(
        artifact_id=artifact_id or str(raw.get("artifact-id") or ""),
        name=str(raw.get("name") or ""),
        description=str(raw.get("description") or ""),
        version=str(raw.get("version") or "0.1.0"),
        status=str(raw.get("status") or "draft"),
        meta_ontology=str(raw.get("meta-ontology") or "archimate-4"),
        attributes=dict(raw.get("attributes") or {}),
        areas=[
            Area(
                id=str(row.get("id") or ""),
                label=str(row.get("label") or ""),
                permitted_domains=tuple(str(v) for v in (row.get("permits") or {}).get("domains") or ()),
                permitted_element_types=tuple(str(v) for v in (row.get("permits") or {}).get("elements") or ()),
                permitted_document_types=tuple(str(v) for v in (row.get("permits") or {}).get("documents") or ()),
            )
            for row in rows("areas")
        ],
        notes=[
            Note(
                id=str(row.get("id") or ""),
                title=str(row.get("title") or ""),
                body=str(row.get("body") or ""),
                destination=parse_destination(row.get("destination")),
                # Ignored when a type is present, because the type implies it and the served value
                # is derived from it — storing both would let the file disagree with the ontology
                # the moment a type moved domain, and the round trip would carry the stale one back.
                domain=None if row.get("element-type") else row.get("domain"),
                element_type=row.get("element-type"),
                specialization=row.get("specialization"),
                document_type=row.get("document-type"),
                model_ref=_ref(row.get("model-ref")),
                attributes=dict(row.get("attributes") or {}),
            )
            for row in rows("notes")
        ],
        links=[
            Link(
                id=str(row.get("id") or ""),
                source=str(row.get("source") or ""),
                target=str(row.get("target") or ""),
                connection_type=row.get("connection-type"),
                model_ref=_ref(row.get("model-ref")),
            )
            for row in rows("links")
        ],
        groups=[
            Group(
                id=str(row.get("id") or ""),
                label=str(row.get("label") or ""),
                members=tuple(str(v) for v in row.get("members") or ()),
            )
            for row in rows("groups")
        ],
        layout=Layout(areas=rects("areas"), notes=points, groups=rects("groups")),
    )


def scratchpads_page(summaries: Iterable[ScratchpadSummary], request: PageRequest) -> dict[str, Any]:
    """One page of list rows, by artifact id: what both surfaces answer for a listing."""
    cut = page_in_order(summaries, key=lambda summary: (summary.artifact_id,), request=request)
    return {**page_body(cut), "items": [summary_to_document(summary) for summary in cut.items]}


def summary_to_document(summary: ScratchpadSummary) -> dict[str, Any]:
    """One list row. Both surfaces render the same keys, so they render them from here — the
    alternative is two copies of a field list, and the one nobody edits is the one that goes stale.
    """
    return {
        "artifact-id": summary.artifact_id,
        "name": summary.name,
        "description": summary.description,
        "status": summary.status,
        "version": summary.version,
        "group": summary.group,
        "meta-ontology": summary.meta_ontology,
        "note-count": summary.note_count,
    }


def lift_to_document(
    plan: "LiftPlan", receipt: "LiftReceipt", *, dry_run: bool
) -> dict[str, Any]:
    """A preflight and its execution as one document, in the same kebab-case vocabulary.

    Here rather than in either adapter, for the reason the aggregate's mapping is here: both
    surfaces answer a lift, and two copies of this field list would drift with nothing able to see
    it until one of them lost a refusal.
    """
    return {
        "targets": [
            {"group": target.group, "meta-ontology": target.meta_ontology, "exists": target.exists}
            for target in plan.targets
        ],
        # Not `_drop_empty`, unlike the aggregate above: an *item* is a row in a report, and every
        # field of it is declared on the wire with an empty default. Dropping the empties would
        # leave the two surfaces disagreeing — FastAPI refills them from the response model, and MCP
        # answers this dict directly — so an agent would see a shape the contract says is impossible.
        "items": [
            {
                "kind": item.kind,
                "id": item.id,
                "outcome": item.outcome,
                "label": item.label,
                "artifact-type": item.artifact_type,
                "artifact-id": item.artifact_id,
                "code": item.code,
                "reason": item.reason,
                "warning": item.warning,
                "target": item.target,
            }
            for item in plan.items
        ],
        "outside-selection": [
            {"link-id": stranded.link_id, "note-id": stranded.note_id,
             "note-title": stranded.note_title}
            for stranded in plan.outside_selection
        ],
        "refusal": plan.refusal,
        "blocks": plan.blocks,
        "dry-run": dry_run,
        "committed": receipt.committed,
        "realized": dict(receipt.realized),
        "errors": list(receipt.errors),
        "operation-id": receipt.operation_id,
    }
