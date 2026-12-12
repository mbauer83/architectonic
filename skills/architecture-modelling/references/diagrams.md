# Making and changing diagrams

A diagram is one of four kinds, and the kind decides how its content changes:

| Kind | What decides its content | Change what it draws by |
|---|---|---|
| drawn from the model (ArchiMate views) | the listed elements and the model's relations among them | `entity_ids` and `connection_ids` |
| projected from the model (C4 views bound to a scope) | the model beneath the scope it is bound to | changing the model, then `puml="auto-sync"` |
| owning its content (activity, sequence, datatype) | its `diagram_entities` | `diagram_entities` |
| kept as written (`manual_layout`) | the PlantUML body its author wrote | `puml` in the same call |

`artifact_help` lists the diagram types. `artifact_authoring_guidance(diagram_type="c4-container")`
answers when a type fits, the shape of its `diagram_entities` and the rendering options it offers.

## Choosing

- By the question: an ArchiMate view of one domain or `archimate-layered` for structure across
  domains; the C4 types for software structure shown to developers; `activity` and `sequence` for
  behaviour below the level of the model's processes; `datatype` for data contracts; a matrix
  (`artifact_create_matrix`) for dense many-to-many relations. Assurance diagrams belong to
  `assurance`.
- A viewpoint may be applied (`viewpoint` on the create). List those written for a role with
  `artifact_query_viewpoint(action="list", stakeholder="…")` and read one before applying it. The
  diagram then shows the viewpoint's stakeholders and concerns wherever it states none of its own.
- Every diagram states at least one stakeholder and one concern, in words (`"Operations team"`) or
  as a reference (`{"ref": "<id>"}`) to a stakeholder element, or to a motivation element for a
  concern. A reference to a missing element is refused (E186), to an unsuitable type too (E187).

## Creating

```
artifact_create_diagram(diagram_type="archimate-application", name="Checkout components", entity_ids=[…], stakeholders=["Operations team"], concerns=["What checkout depends on"])
```

The body is generated from the relations the model holds among the listed elements, so write the
relations first. A relation missing from the picture is usually missing from the model.
`artifact_diagram_scaffold(entity_ids=[…])` previews the generated body. `group` files the diagram.

## Changing

- **One part, the rest kept.** `artifact_patch_diagram(artifact_id=…, parts=[…])` changes part of
  a diagram and leaves everything it does not name as stored: `parts` for a diagram that owns its
  content (one message label, one note, one step), `add_entity_ids` and `remove_entity_ids` (and
  the same for connections) for one drawn from the model, `layout_patch` for positions. The other
  calls below state a whole set; prefer the patch for a small change.
- **Members.** `artifact_edit_diagram(artifact_id=…, entity_ids=[…])` sets exactly what is drawn
  and regenerates the body; leaving an id out removes that element and the relations that lose an
  end.
- **Labels.** `edge_labels` sets a label for one relation in this diagram only, keyed by the
  connection's id; a null value removes it. `diagram_connections` chooses whether a relation shows
  its description or multiplicity.
- **An element drawn twice** is an occurrence:
  `diagram_entities={"occurrence": [{"id": "…", "backing_entity_id": "…"}]}`.
- **Boxes.** `authored_groupings` draws labelled boxes the model does not hold, listed by member or
  by a rule (`{"domain": "…"}` or `{"type": "…"}`). It replaces the diagram's boxes as a whole;
  send back the id of a box you read to keep it.
- **How it is drawn.** `rendering_options`, for the options the type offers.
- **Whole, with model edits.** `artifact_replace_diagram` saves composition, layout and model
  commands in one write.

## Arranging

Read first: `artifact_query_diagram_layout(artifact_id=…)` answers one row per element, box and
relation with its layout key and extent, and the stored layout entries of those rows. It is a page:
follow `next_cursor` until it is null to see the whole diagram. Then one of:

- `artifact_arrange_diagram(artifact_id=…, intents=[…])` with intents applied in order: `align`,
  `distribute`, `straighten`, `nest`, `unnest`, `create_grouping`, `delete_grouping`, and
  `return_to_automatic` to give elements, or the whole diagram, back to automatic arrangement;
- `artifact_arrange_diagram(artifact_id=…, patch={…})` with entries by layout key, each stating
  the value it becomes and, as `based_on`, the value you read. A `based_on` that no longer holds
  refuses the whole patch.

Both are dry runs until `dry_run=false`. Arranging never changes which elements a diagram draws.

## Bodies written by hand

Prefer a generated body and a stored arrangement. A body is written by hand only where the
generated one cannot show what is needed; pass `puml` and `manual_layout=true`. Such a diagram
keeps its body through later edits: its members change only with a new `puml`, or by returning it
to a generated body with `manual_layout=false`, which discards what was drawn by hand. Ask before
doing that.

Rules for a hand-written body: use the aliases the element reads give (`display_alias`); draw only
relations the model holds; keep labels on one line; state the direction (`left to right direction`
for wide diagrams); and do not use `together {}` or hidden arrows between boxes, which break the
layout engine in ways that render as an error picture instead of an error.

## Refreshing after the model changed

`artifact_edit_diagram(artifact_id=…, puml="auto-sync")` reconciles a generated body with the
model and re-runs the projection of a projected diagram. It does not add relations created since;
the answer names those it leaves undrawn, and adding them is a membership edit. A body kept as
written is left as it is. `auto_sync_diagrams=true` on a bulk write does the same for the diagrams
a batch affects.

## Checking

- `artifact_verify(path=…)` on the diagram: members that left the model, labels on relations it
  no longer draws, recorded references that the body contradicts (W307).
- `artifact_query_read_artifact(artifact_id=…, detail="full")` names what the diagram draws
  (`puml` is its body, `extra` its record); compare it with what was intended. A large diagram
  is read one part at a time with `section=` (`puml`, `diagram-entities`, `connections`, …; the
  read lists them under `sections`).
- Look at the picture. A layout failure can render as an error image while every check passes.
  Without sight of it, give the person the address (`<deployment>/diagrams/<id>`) and ask.

## On REST and in the GUI

The same operations are served as `POST /api/diagrams`, `PUT /api/diagrams/{id}`,
`PATCH /api/diagrams/{id}` (the patch), `PATCH /api/diagrams/{id}/layout` and
`POST /api/diagrams/{id}/layout/arrange`. The rendered picture is `GET /api/diagrams/{id}/svg` and
the interactive export `GET /api/diagrams/{id}/portable`; MCP serves neither. In the GUI a diagram
is created from the sidebar and edited on its canvas.
