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
- **How it is drawn.** `rendering_options`, for the options the type offers. On an ArchiMate view,
  `type_boxes` and `layer_boxes` are each `automatic` (the renderer draws a box round two or more
  elements of one type, or round each layer) or `own` (only the diagram's own groupings are drawn).
  A new ArchiMate view draws no type boxes: its `type_boxes` is `own` unless stated
  `{"type_boxes": "automatic"}`. A composition, aggregation or assignment drawn as nesting wins over
  an automatic type box. A candidate's generated view and a viewpoint's diagram draw type boxes.
- **Whole, with model edits.** `artifact_replace_diagram` saves composition, layout and model
  commands in one write.

## Arranging

Read first: `artifact_query_diagram_layout(artifact_id=…)` answers one row per element, box and
relation with its layout key and extent (where the picture draws it now, in the units a patch
states positions in), and the stored layout entries of those rows. It is a page:
follow `next_cursor` until it is null to see the whole diagram. Then one of:

- `artifact_arrange_diagram(artifact_id=…, intents=[…])` with intents applied in order: `align`,
  `distribute`, `straighten`, `nest`, `unnest`, `create_grouping`, `delete_grouping`, and
  `return_to_automatic` to give elements, or the whole diagram, back to automatic arrangement;
- `artifact_arrange_diagram(artifact_id=…, patch={…})` with entries by layout key, each stating
  the value it becomes and, as `based_on`, the value you read. A `based_on` that no longer holds
  refuses the whole patch.

Both are dry runs until `dry_run=false`. Arranging never changes which elements a diagram draws.
`artifact_patch_diagram(…, layout_patch={…})` takes the same patch beside a change of members or parts.

**What an entry holds.** The patch has four sections, each keyed by the layout key the layout read
answers. Positions and sizes are whole numbers in the picture's units, from its top-left corner.

| Section | Key | Value |
|---|---|---|
| `elements` | an entity id, or an occurrence id | `{"x": …, "y": …}` for its top-left corner; add `"w"` and `"h"` only to resize it |
| `boxes` | a grouping's id (`g-…`), or an automatic box's rule key (`rule:domain=business`) | `{"x", "y", "w", "h"}` |
| `relations` | the drawn-relation key of the relation row | a route, every part optional (below) |
| `z` | any element or box key | a whole number; higher is drawn over lower |

A route states only what it fixes; what it leaves out the router decides, and `{}` leaves all of it:

- `"from"` and `"to"`: where each end attaches, as a side of its element (`top`, `right`, `bottom`,
  `left`) and `"at"`, a fraction along that side from its top or left end:
  `{"side": "right", "at": 0.5}`. A fraction keeps its meaning when the element is resized.
- `"via"`: the bends, in order from source to target, as points `[[x, y], …]`. Keep each leg
  horizontal or vertical where the type draws right-angled lines.
- `"label"`: where the relation's label sits: `"at"`, a fraction along the route, and `"dx"`, `"dy"`,
  an offset from that point.
- `"from_text"` and `"to_text"`: an offset `{"dx", "dy"}` for the text at an end, such as a
  multiplicity, from where that end puts it.

Each entry is `{"value": …, "based_on": …}`, `based_on` being the stored entry you read for that key
(`null` where none was stored), or `null` to remove the entry. A worked example, from reading the
keys to the route written, is in `diagram-layout-example.md`.

**Nesting.** A part is drawn inside a whole only through a relation the diagram draws between them:
a composition or an aggregation, and the assignment of an artifact to a node, device or system
software. The whole is then fitted round its parts: it takes in the corner and the size its entry
states, and grows to hold its parts and its title, so a stated size smaller than they need is not
kept. The layout read lists such a whole as a box of kind `element` whose `section` is `elements`:
its entry goes under `elements`, by its element id. Placing an element over another without such a relation does not
nest it; if a relation joins the two, the verifier reports them as overlapping (W378). To show
membership without a relation, draw a box (`authored_groupings`, or `create_grouping`).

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

## Reading a diagram

`artifact_help` answers each diagram type's `reading`: what selecting an element reaches, in a
sentence, whether its flow can be shown, and which kinds of relation it follows. In the GUI the
Reading note offers "Show flow on the whole diagram" where the type's reading offers flow; it is off
by default, and not offered where the reader has asked for reduced motion. The portable file
(`GET /api/diagrams/{id}/portable`) reads the same way.

A connection read (`artifact_query_find_connections_for`) carries `relationship_standing`: `direct`
where the ontology holds the relationship directly, `derived` where it follows from a chain of
direct ones. A derived relation drawn on a diagram says less than a direct one; prefer drawing the
chain where the reader needs to see how.

## On REST and in the GUI

The same operations are served as `POST /api/diagrams`, `PUT /api/diagrams/{id}`,
`PATCH /api/diagrams/{id}` (the patch), `PATCH /api/diagrams/{id}/layout` and
`POST /api/diagrams/{id}/layout/arrange`. The rendered picture is `GET /api/diagrams/{id}/svg` and
the interactive export `GET /api/diagrams/{id}/portable`; MCP serves neither. In the GUI a diagram
is created from the sidebar and edited on its canvas.
