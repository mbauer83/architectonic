# Diagramming

Diagrams are views over the model. A **diagram type module** declares which entity and
connection types a view accepts and how it renders. Most ArchiMate views are config-only and
share the `GenericPumlRenderer`; families with their own notation (activity, sequence,
matrix, C4) bring a custom renderer. The full extension contract lives in
[`src/diagram_types/README.md`](../../src/diagram_types/README.md) and is summarized for
authors in [Diagram-type modules](../05-extensibility/diagram-type-modules.md).

Two kinds of content can appear in a view:

- **Model entities** — real entities from the store, referenced by `entity_id`. Editing the
  diagram never mutates them.
- **Diagram-only entities** — types that live only inside a diagram's `diagram-entities:`
  frontmatter (swimlanes, sequence participants, C4 boundaries). They are never written to
  the model store.

&nbsp;

## ArchiMate views

One view per domain — **motivation, strategy, business, application, technology,
implementation** — plus a **layered** view that spans all domains. These are config-backed:
each `config.yaml` sets the domain filter, grouping, and layout hints, and the shared
ArchiMate renderer handles stereotypes, glyphs, nesting, and flow arrows. Connection
descriptions stay hidden unless a diagram explicitly opts in per connection.

![Rendered ArchiMate diagram with entity labels](../media/diagram-archimate.png)

**Containment is drawn by nesting**, which is what the ArchiMate notation means by it: a composed
or aggregated element is drawn inside its container rather than beside it on a line. Nesting is a
tree, so an element is drawn inside exactly one container — where the model gives it more than one
(two groupings aggregating one environment, say), the first is nested and **the rest are drawn as
arrows carrying the containment's own notation**: a hollow diamond at the aggregating end, a filled
one for composition. The same fallback draws the containment of a member an
[authored group](#grouping-what-a-diagram-draws) has claimed. A containment the picture cannot nest
is never silently dropped, and `artifact_verify` refuses a body that declares one element twice
(**E318**) — PlantUML reads the second declaration as a reference, which would empty the second
container without any error.

**In ArchiMate views, colour says which domain an element belongs to and corner shape says what
kind of thing it is** — square for structure elements, rounded for behaviour, cut corners for
motivation. The ArchiMate meta-ontology declares one colour per domain and assigns each corner
style to the element classes its types already carry; borders and container tints are derived from
the declared colour rather than listed beside it. A meta-ontology that declares neither renders
plainly, and one that declares its own brings its own palette and categories with no code change —
this is a property of the declaration mechanism, not of ArchiMate. `GET
/api/ontology/element-appearance` serves the resolved answer for whichever meta-ontology governs:
colour per domain, corner style per entity type.

**An element can be drawn more than once.** A further drawing is an **occurrence**: an item
`{id, backing_entity_id}` in the diagram's `diagram-entities.occurrence` list, where `id` is the
occurrence's own id and `backing_entity_id` names the element, by its id in either spelling. The
occurrence id is used wherever an instance is named: in `display_labels`, in a layout entry, and in a
relation key that attaches an arrow to that drawing.

Diagram families with their own renderer (activity, sequence, matrix, C4, datatype, GSN) draw in
their own notation and are unaffected by the domain palette.

**An element can be labelled differently on one diagram.** An element is called what its record says on every
view, and a name that is right for the model is often too long for one crowded box. The diagram's
`diagram-entities.display_labels` maps an instance to the label it carries there — the entity's id for
its base instance, the [occurrence](#archimate-views) id for a further one — and the element keeps
its name everywhere else. In the diagram editor each included element shows the label its box
carries and offers to change it; a hand-laid body that already calls an element something shorter
shows that label too, and keeps it across a save. Through MCP the same statement is
`diagram_entities={"display_labels": {"<entity id or occurrence id>": "Label"}}` on
`artifact_create_diagram` or `artifact_edit_diagram`; on a `manual-layout` diagram it is written into
the declaration in place, and the rest of the body is untouched.

**A relationship's line and end markers are declared the same way.** Each connection type states
its notation structurally — `dashed`, `hollow-triangle at the target` — and its PlantUML spelling
is derived from that statement. Where PlantUML has no form for the declared notation, an ArchiMate
view is corrected after PlantUML has drawn it: serving, access and influence get an open arrowhead, so
they no longer look like triggering and flow, and assignment gets its ball at the source. Only line ends
and dash style change; every line keeps its route, and elements and labels stay where PlantUML put
them. The correction applies to every ArchiMate view, with or without a stored layout, and to its SVG,
PNG and lensed display alike, so a rendered diagram and the graph explorer draw each relationship the
same way. A PNG of an ArchiMate view is drawn from the corrected SVG. ArchiMate itself assigns no formal meaning to colour and defines no
palette; the values here are this product's declaration.

**Some relationships are drawn by nesting.** An ArchiMate view draws a composition or an aggregation by
placing the part inside the whole, and does the same for an artifact assigned to the node, device, system
software, equipment or facility it is deployed on: the artifact appears inside its host, with no arrow.
Where nesting is not possible (a second parent, or an authored group that claims the element), the
relationship is drawn as its arrow. The repository upgrade retypes a node's aggregation of an artifact,
which releases before 0.14.0 accepted, to assignment, together with every diagram that records it.

A diagram connection's frontmatter entry can opt in to an inline **multiplicity** annotation
(`include_multiplicity`) rendering its source/target cardinality on the arrow — the ArchiMate
4.0 term for what earlier releases of this project called "cardinality" (the annotation key
itself was renamed for the same reason; there is no dual-key support, see
[CLI & Backend → Deprecations](../reference/cli-and-backend.md#deprecations)). Entities and
connections carrying a [specialization](../05-extensibility/ontology-modules.md#specializations)
render an additional guillemet stereotype (`«Business Collaboration»`) alongside the type
stereotype, with the specialization's own icon/color/line-style notation overriding the
parent type's where declared.

&nbsp;

## Applying a viewpoint

Any diagram or matrix can be pinned to a [viewpoint](viewpoints.md) definition via its
`viewpoint:` frontmatter, non-destructively flagging placed entities/connections that fall
outside the definition's scope or query — ghosted, warned, or ignored depending on the
effective enforcement setting. See [Viewpoints](viewpoints.md) for the full model.

A viewpoint lists the diagram types it is intended for (`representation_types`). Applying it to a
diagram of another type is allowed and reported as a warning (`W183`) naming the viewpoint, the
diagram's type and the types it declares. The viewpoint picker lists the viewpoints intended for the
diagram's type first and marks the rest. A viewpoint that declares no types suits any diagram.

&nbsp;

## Who a diagram is for, and what it answers

A diagram can state its audience and the questions it answers in two frontmatter lists, the same
shape a viewpoint uses for its own:

```yaml
stakeholders:
- Warehouse staff                     # in words
- ref: STK@1712870400.aB3dEf          # a Stakeholder element
concerns:
- How does an order reach the warehouse?
- ref: GOL@1712870400.x9YzQw          # the motivation element that states the concern
```

Each entry is prose, or a reference to an element: a stakeholder for `stakeholders`, and for
`concerns` any motivation element (a driver, goal, assessment, requirement and so on). A reference to
an element the repository does not hold is refused (`E186`), as is one to an element of an unsuitable
type (`E187`); a list that cannot be read is `E185`. Both lists are optional.

A diagram that applies a viewpoint shows the viewpoint's lists wherever it states none of its own,
list by list. The diagram page shows the result under the title as "For … · Answers …", with each
referenced element linked; the diagrams list filters by stakeholder; and an element's page lists the
views that address it. Over MCP, `artifact_create_diagram` and `artifact_edit_diagram` take
`stakeholders` and `concerns`; on edit, an omitted list is kept and `[]` clears it.

&nbsp;

## Matrix

A free-ontology view that accepts every entity type and renders as a Markdown table rather
than PlantUML. Use it for relationship matrices — for example, requirements against the
components that realise them, or stakeholders against concerns. Authored and edited through
the dedicated matrix create/edit flow.

![Matrix view](../media/diagram-matrix.png)

&nbsp;

## Activity (UML)

A UML activity view with **swimlanes** as diagram-only entities. Actions are placed in lanes,
lanes map to model roles or actors, and notes attach to steps. Structural relationships
(step-in-lane, note-of) are stored in the diagram's `connections:` list, not as properties,
and the custom renderer builds the swimlane layout from them.

A flow that returns to an earlier step is drawn as a repetition. A decision whose branch leads back
to a step already reached becomes a loop with the condition at its foot, and the other branch is the
one that leaves it. A decision inside the loop may leave it too, where that branch ends on every
path: it is drawn in the loop with its end. Where the returning flow runs through more than one step
on its way back, the drawing cannot carry it and verification says so (**W049**) rather than drawing a
picture that claims the flow falls through.

A decision branch that goes straight to an end in another lane is drawn below the decision, in the
end's lane, where every other branch ends as well. Where another branch runs on, the end is drawn in
the lane of the decision. A note on a decision is drawn at its diamond; where a branch of the decision
changes lane, it is drawn beside the step above the decision, without a pointer.

![Activity diagram](../media/diagram-activity.png)

&nbsp;

## Sequence (UML)

A UML sequence view with lifelines and ordered messages, linked by stable local ids, with
activations, fragments (`alt`, `opt`, `loop`, `par` and the other operators), notes, dividers, delays
and references to other sequence diagrams. It is edited on its canvas; see
[Sequence, activity and data-type diagrams](editing-diagrams.md#sequence-activity-and-data-type-diagrams).
A reply that answers no earlier call is reported as an advice (**A450**).

![Sequence diagram](../media/diagram-sequence.png)

&nbsp;

## Datatype (UML class)

A restricted UML class diagram for modeling data structures and their relationships. The
diagram owns six **diagram-only relation types** (`dt-association`, `dt-aggregation`,
`dt-composition`, `dt-generalization`, `dt-realization`, `dt-dependency`) and five
**classifier kinds** (`class`, `datatype`, `enumeration`, `primitive`, `interface`). A class or a
data type realizes an interface. Packages, generalization sets and n-ary associations are parts of
the diagram as well.

![Datatype diagram of the artifact persistence model with the `Artifact.artifact_id` attribute selected, its identity role and type shown in the sidebar](../media/diagram-datatype-attribute.png)

Attributes are addressable, not just drawn. Clicking a row inside a classifier selects that
attribute and opens its record — its type, multiplicity, key membership, role and provenance —
so the structural picture and the field-level detail are the same artifact rather than a
diagram plus a spreadsheet. Above, `Artifact.artifact_id` carries the identity role that every
artifact id in the repository obeys: `PREFIX@epoch.random.slug`, immutable and rename-free.

Each classifier may be **bound** to a Data Object entity in the model store, recording that
the diagram's structural depiction corresponds to a specific model element. When both ends of
a `dt-*` edge are bound, the system enforces **§3.2 consistency**: the edge must have a
**backing model connection** whose `relationship_kind` matches the `dt-*` type:

| dt-* type | Relationship kind | Compatible backing types (examples) |
|---|---|---|
| `dt-association` | association | `archimate-association` |
| `dt-aggregation` | containment | `archimate-aggregation` |
| `dt-composition` | containment | `archimate-composition` |
| `dt-generalization` | generalization | `archimate-specialization` |
| `dt-dependency` | dependency | `archimate-association` |

Two error codes enforce this invariant:

- **E330** (forward) — a `dt-*` edge between two bound classifiers has no backing connection.
  The GUI editor shows an inline "Create & bind" quick-fix: clicking it creates the preferred
  backing connection between the two Data Objects and records the binding automatically.
- **E331** (reverse) — a recorded backing connection has the wrong `relationship_kind` or
  points the wrong direction.

Both errors surface through the standard verification flow (inline in the GUI, structured
`details` and `actions` fields in the MCP/REST response) and clear as soon as a correct
binding is in place.

Authoring via MCP: pass `diagram-type: datatype` to `artifact_create_diagram` or
`artifact_edit_diagram`. Use `artifact_authoring_guidance(filter=["classifier"])` to see the
accepted vocabulary. The legacy `er-*` connection types are deprecated; new diagrams should
use the `dt-*` family.

&nbsp;

## Structure rules of activity, sequence and data-type diagrams

Activity, sequence and data-type diagrams each declare the structure of their own content: which
kinds a diagram holds, what each lives in, which ends a connection joins, and what a deletion
takes with it. `GET /api/diagram-types/{diagram_type}/structure` and
`artifact_authoring_guidance(diagram_type=…)` answer the declaration of one type.

Every rule has one number and is reported under two letters. A write that would introduce a breach
is refused with the **E** code: a canvas save, `artifact_edit_diagram`, `artifact_replace_diagram`
and the REST writes alike. Verification reports a breach that a stored diagram already holds with
the **W** code, so content stored before a rule existed never makes a repository invalid, and a
later write of that diagram is refused only for what the write itself adds. A rule that a type
declares as a warning is **W** on both paths; the table gives such a rule its **W** code alone where
the shipped types declare it only so.

| Code | Rule | Example |
|---|---|---|
| E430 / W430 | A part is not placed in what its kind lives in | An activity step in no lane; a message without a sender |
| E431 / W431 | A part carries too few or too many of a connection | A fork with one branch; a step with two outgoing flows |
| E432 / W432 | A connection joins kinds it does not permit | A flow that starts or ends at an activity partition |
| E433 / W433 | A kind holds parts it does not admit | Fields on an enumeration |
| W434 | The diagram holds fewer of a kind than it should | An activity with fewer than two lanes |
| E435 / W435 | A field holds too few or too many items | An `opt` fragment with two operands |
| E436 / W436 | A span does not run forward, or two spans overlap without nesting | Two sequence fragments that cross |
| E437 / W437 | A field refers to a part the diagram does not hold | A note over a lifeline that was removed |
| E438 / W438 | An occurrence is not first or last where it must be | A message to a lifeline after the message that destroys it |
| E439 / W439 | A closing marker has nothing open to close | A message that closes an activation its sender does not have open |
| E440 / W440 | A connection forms a cycle | A classifier that generalizes itself, directly or through others |
| E441 / W441 | The kinds at the two ends of a connection do not go together | A primitive that realizes an interface |
| E442 / W442 | A target is claimed by more than one source | A classifier that is the part of two compositions |
| E443 / W443 | A multiplicity's upper bound is above what the connection allows | A composition whose whole end allows more than one |
| E444 / W444 | A value is not written in the form its field takes | A multiplicity that does not read as one |
| E445 / W445 | Two parts share what must be unique | Two fields of one classifier with the same name; two lifelines with the same name, which is a warning |
| W446 | A flow has more than one place it begins | An activity with two steps that nothing leads to |
| E447 | A deletion would leave something that depends on the deleted part | A lane deleted while it holds steps |
| W448 | A part does not state a field its kind requires | A decision without a condition |
| E449 / W449 | A kind or value the type declares and its renderer does not draw | No shipped type declares one |

The examples illustrate each rule; which rules a type declares, and how hard each speaks, is in the
type's declaration. Rules that a type's own module checks keep the codes they have always had:
**W047**, **W049** and **W050** on activity diagrams, **E330**–**E339** on data-type diagrams, and the
advice **A450** on sequence diagrams.

&nbsp;

## C4

A progressive zoom across four levels — **system landscape** (L0), **system context** (L1),
**container** (L2) and **component** (L3) — plus a **deployment** view beside them. C4 views are
**model-backed**: a projection engine derives view content from the ArchiMate graph (a software
system, its containers, its components), so the diagram stays consistent with the model.
Parent/child navigation moves between levels, and a preview/refresh path shows what a projection
will include before it is saved.

**System landscape** is the portfolio altitude: several systems drawn together with the people and
third-party systems around all of them. It is the one C4 type whose scope is a *set* — set
`_scope_entity_ids` to the systems it covers rather than `_scope_entity_id`, because no one of them
is the subject. Drilling down from a landscape opens the system context of whichever system you
click.

**Deployment** shows where one system's containers run. It is a second axis rather than a fourth
level: it draws the same containers a container view draws, placed on the technology that hosts
them, so it sits beside the zoom rather than below it — the navigation offers it as a lookup from a
logical view, and the logical views as a lookup back. Hosting is derived along ArchiMate's own
path, `host --assignment--> artifact --realization--> application-component`, where a host is any
technology-internal active-structure element: a node, a device, system software, equipment or a
facility. Assignment is the only hosting relation: ArchiMate permits no aggregation from a node to
an artifact, and neither does the catalogue. There is no relation from a host directly to an application component, so a
container with no artifact is left out rather than given an invented host.

C4 nodes render their name, and their technology where the element declares one. The description
line is drawn only where the diagram's **Descriptions** option says so (see
[How a diagram is drawn](#how-a-diagram-is-drawn)); otherwise it is shown in the sidebar when you select
the element.

C4 containers and components support a **shape** property that maps to C4 PlantUML macros:

| Shape value | Rendered as | Best for |
|---|---|---|
| *(empty / default)* | `Container` / `Component` | Generic box |
| `Container/ComponentDb` | `ContainerDb` / `ComponentDb` | Databases, file stores |
| `Container/ComponentQueue` | `ContainerQueue` / `ComponentQueue` | Message queues, event buses |

The `shape` field is a dropdown in the create view. Setting `external: true` on any entity
appends the `_Ext` suffix automatically (`ContainerDb_Ext`, etc.).

![C4 container diagram](../media/diagram-c4.png)

&nbsp;

**Edit view sidebar.** Opening an existing model-backed C4 diagram in the edit view populates
the sidebar with the **derived entities** (grouped by role: software systems, containers,
components, actors) and the **read-only connections** between them. Entities in the sidebar
are those the projection found in the model — adding or removing them in the model updates
what appears on a refresh.

&nbsp;

## How a diagram is drawn

Some diagram types can be drawn in more than one way without changing what they draw. Each such type
declares its **rendering options**: the name of each option, the values it takes, and its default. The
create and edit views show one control per option under **Drawing**; a type that declares none shows
nothing.

| Diagram types | Option | Values | Default |
|---|---|---|---|
| ArchiMate views | `direction` | `top_to_bottom`, `left_to_right` | `top_to_bottom` |
| ArchiMate views | `type_markers` | `icons` (the type's glyph before each name), `labels` (the name alone; the fill tells the type) | `icons`, or the deployment's `diagrams.archimate_type_markers` |
| C4 views | `direction` | `left_to_right`, `top_to_bottom` | `left_to_right` |
| C4 views | `node_descriptions` | `hidden`, `shown` | `hidden`, or the type's `show_node_descriptions` |

On an ArchiMate view, `direction` is the direction relations run in and the elements of a box follow
one another in. Boxes that no relation connects are set across it: with `top_to_bottom` the elements of
a box are drawn one below the other and the layer boxes side by side, and with `left_to_right` the
elements are drawn in a row and the layer boxes one below the other.

A diagram stores the values it chooses under `rendering-options:` in its frontmatter, and only those
that differ from the default:

```yaml
diagram-type: archimate-application
rendering-options:
  direction: left_to_right
```

Every picture drawn for the diagram uses these values: the first save, a later edit and an
`auto-sync` refresh. A diagram whose body is kept as written (`manual-layout: true`) is not redrawn,
so its options take effect only when the body is generated again.

`GET /api/diagram-types/{type}/structure` and `artifact_authoring_guidance` list a type's options under
`rendering_options`. `artifact_create_diagram`, `artifact_edit_diagram` and the diagram write routes take
`rendering_options` as a mapping from option name to value; on edit, an option that is not named keeps
its stored value. A name or value the type does not declare is refused, and a stored one is reported by
`artifact_verify` as **E374**.

&nbsp;

## Display options: reading a diagram your own way

A diagram's page offers **Display options** wherever there is something to adjust. What you set
there changes only what you are looking at — it is never written to the diagram, never saved as a
viewpoint, and gone when you reload. The panel is absent on diagrams that permit no adjustment.

Colouring and printing by attribute are offered on ArchiMate views. Activity, sequence, C4, data-type
and GSN diagrams do not draw their elements in a form these options can restyle, so there the panel
offers only the legend, where the diagram type has a notation to explain.

- **Colour by an attribute.** Any attribute the drawn entities declare can colour them. A bounded
  value set gets one colour per member; a number, a date or an ordinal gets a gradient. An attribute
  several types declare identically is listed first, because colouring by it reads across the whole
  diagram rather than one type.
- **Print values with the elements.** Any attribute can be printed alongside the entities that carry
  one, whether or not it can be coloured by.
- **Choose the colours.** Checking `colour` opens the key: a gradient's two ends, or one swatch per
  member, each a colour picker. There is no rule to author first — the mapping is yours for the
  visit. Untouched, the swatches show the declared colours, so the key and the picture agree.
- **Explain the notation, in the image.** One checkbox adds a legend covering the marks the diagram
  actually uses: fills, corner shapes, glyphs, relationship lines drawn as the marks themselves, and
  nesting. It follows the display options — colour by an attribute and the legend explains that
  instead of element kinds.

  Only what the picture contains. A composition or an aggregation is drawn as **containment** — the
  part inside the whole — so it gets a nesting row rather than a line, and where a relationship is
  drawn both ways on one diagram it appears in both sections. Composition and aggregation share one
  nesting row because the instance is identical for them: the model distinguishes a part that cannot
  exist without its whole from one that can and may be shared, and the picture does not.

  Each diagram type explains its own marks, and only the ones it draws:

  | Type | The legend lists |
  | --- | --- |
  | ArchiMate | element-kind fills, corner shapes, glyphs, relationship lines, nesting |
  | C4 | C4-PlantUML's own legend: each element and boundary kind drawn, in its shape and colour; the stereotypes stay on the elements |
  | Data type | the spot of each classifier kind drawn (class, abstract class, datatype, enumeration, primitive, interface) and the line of each relationship drawn |
  | Sequence | the line of each sort of message drawn (sync, async, reply, …) and the figure of each kind of participant |
  | Activity | the start and end marks drawn, and the mark of each kind of node (action, decision, fork, object node, …) |

  Each row names the kind as its diagram type declares it. A C4 legend carries no key for an
  attribute colouring, because an attribute colouring does not recolour C4 elements. Other diagram
  types offer no legend checkbox.

**A download exports what is on screen**, legend included, in SVG or PNG. The picture and the file
come from the same rendered body rather than from two paths that agree by construction. A diagram can
also leave as a [portable file](#exporting-a-diagram-as-a-portable-file) that reads without a backend.

&nbsp;

## Reading a diagram

Every rendered diagram is interactive: ArchiMate, C4, activity, sequence, datatype and GSN.

- **Click an element** — the detail sidebar opens with the entity's name, type, domain and status,
  and its description; for a model element, also an editor for its summary, status and attributes.
  Every drawing of the element is highlighted, and hovering lights a whole step or box rather than
  the one word under the pointer.
- **Click a connection** — the sidebar shows the relationship type and both endpoints, and an
  editor for the label this diagram gives it.
- Clicking another element selects it instead. Clicking the selected element again keeps it
  selected; click an empty part of the diagram to clear the selection. A connection's click toggles
  it.

**Focus and reach.** Selecting elements opens the **Reading** panel beside the diagram. It reads the
diagram from the selection outward: **Incoming** and **Outgoing** each reach *none*, *1 step*,
*2 steps* or *all*. What lies within that reach is lit on the picture and counted under
**Drawn here**; the rest of the picture fades. **In the model, not drawn here** lists the relations
one step away that this diagram does not draw, and **Derived** counts the relationships derived
from the drawn ones, certain and potential (see [Impact analysis](impact-analysis.md)).

**Animate** runs the direction of flow along the lit lines and stays on until it is switched off.

**Show flow on the whole diagram**, in the Reading note shown while nothing is selected, runs the flow along
every relation the diagram draws. It is off until you switch it on, is offered where the diagram type offers a
flow, and is remembered in this browser. A chip on the canvas says the flow is on and **Stop** switches it off.
Selecting an element narrows the flow to what the selection reaches; clearing the selection returns to the
whole diagram.

With reduced motion enabled in the browser or the operating system, neither **Animate** nor **Show flow on the
whole diagram** is offered, and no flow is drawn, even one switched on earlier. Nothing is drawn in its place;
the arrowheads show the direction. A portable diagram file's reader behaves the same way.

What a reach follows depends on the diagram's type, and the panel says it under the reach controls.

| Diagram type | A reach follows | Flow |
| --- | --- | --- |
| ArchiMate and C4 views, and every other type that draws relations | the relations the diagram draws, each in its direction; a relation without a direction both ways | offered |
| Sequence | from a lifeline, the messages it sends (outgoing) and receives (incoming); from a message, the messages its receiver sends while that message keeps it active, and, incoming, the message that led to it | not offered |
| Activity | the flow from a step: control flow, the arms of a decision, switch and fork, object flow and a region's interrupt; a step's lane is not followed | not offered |
| Matrix | nothing; the panel is not offered and the sidebar says so | not offered |

On a sequence a lifeline is where a reading starts or stops: a reach arrives at one and does not go on to
everything it sends. A message's activation ends with its receiver's reply or where the diagram closes it; a
`return` without stated ends is drawn and not followed.

Each type declares this itself. `GET /api/diagram-types` answers it as `reading` (`reach`, `flow`, and
`follows`, the connection kinds followed where they are only some of what a diagram states), and
`artifact_help` lists the same under each entry of `diagram_types`. `reading` is null for a type that offers none.

**Frame the reading** (`F`) zooms to what is lit. **Copy link** copies an address that restores the
selection, the reach and the window; the address bar carries the same three as you read, and the
browser's back button steps through earlier selections. `Esc` clears the reading.

From the keyboard, `Enter` on the focused diagram goes into its elements, the arrow keys move to the
nearest element in that direction, `Enter` selects and `Shift`+`Enter` adds to the selection. `R` steps
through the focused element's relations (`Shift`+`R` goes back); on a relation, `Enter` selects it, `F`
frames it and `Esc` returns to the element. `Tab` leaves the diagram.

**Find on this diagram…** in the sidebar selects an element by name and moves the window to it. On a
diagram larger than the window, an overview in the corner shows where the window is; press or drag
on it to move there. The full key list is in the [Diagram canvas reference](../reference/diagram-canvas.md#view-mode).

![The Reading panel open on Enterprise Repository with Incoming and Outgoing at 1 step: the elements it reaches are lit, the rest of the diagram is faded, and the overview shows the window in the corner](../media/diagram-reading.png)

Assurance diagrams (bowtie, control structure, UCA matrix) have the same selection UX inside
their own assurance viewer — see [Assurance diagrams](../04-assurance/diagrams.md).

&nbsp;

## Exporting a diagram as a portable file

**Download → Portable file (HTML)** saves a diagram as one HTML file that opens in a browser from
disk, with no backend. It holds the diagram's picture, the name, type, summary and attributes of each
element it draws, and the relations it draws. Selecting an element in the file works as on the diagram
page: what it does not reach fades, **Leads here** and **Leads on** set the reach each way, and the keys
are the same (`Enter`, the arrow keys, `Shift`+`Enter`, `R`, `F`, `Esc`). The file carries what reading its
diagram's type offers, so a reach follows what it follows on the diagram page, the panel says so under
the reach controls, and **Show flow** is offered only where the type offers a flow (see the table above).

- **Reach follows only the relations the diagram draws.** The file has no model behind it, so it
  lists neither the relations the diagram leaves out nor derived relationships. The file says so.
- **What it holds is what you may read.** An element whose facts your role does not reach is in
  the picture, as on the diagram page, without its summary and attributes.
- **Which diagrams.** ArchiMate views, C4 views, and sequence, activity and data-type diagrams.
  Assurance diagrams, GSN and matrices are not exported this way, and the menu does not offer it for
  them. A diagram that states a classification above what you may take out is refused.
- **Sequence, activity and data-type diagrams leave with what their picture draws.** Each of these
  types states which of its stored content the picture draws, and the file holds only that. A
  sequence file holds each message's place on the lifelines it runs between and whether it closes its
  sender's activation, and is read by what sets off what, as on the diagram page; an activity file's
  relations are its flows between steps. A data-type file shows each classifier
  with its kind and whether it is abstract. Notes, a classifier's role, provenance and consistency
  rules, and an attribute's notes appear only where the picture draws them.
- **It is the stored diagram.** The file is drawn from the diagram as stored, without the display
  options of your current reading.
- **It runs only its own reader.** The file carries its own content security policy: it loads
  nothing from anywhere, and no script runs in it but the reader it was built with. The picture is
  rebuilt for the file, so it carries no diagram source, comments or links.
- **Every export is recorded.** Where accounts are served, each export is kept by name in the
  decision log, like a change. A single-user installation keeps no decision log.
- **The file is stamped.** Its foot says when it was exported (UTC), from which repository and with
  which version of the product, and, where accounts are served, by whom. Its metadata names the
  decision-log entry that records the export. See
  [the export stamp](../reference/access-configuration.md#the-export-stamp-on-a-portable-file).

The same file is available at `GET /api/diagrams/{id}/portable` and from the command line with
`arch-exchange portable-diagram` (see [CLI and backend](../reference/cli-and-backend.md#portable-diagram-files)).
It is not offered through MCP.

&nbsp;

## Authoring a diagram

An ArchiMate diagram is edited on its canvas: **Edit** on its page switches to edit mode, where it is
arranged, given elements and relations, and saved in one write. See
[Edit a diagram on its canvas](editing-diagrams.md) and the
[Diagram canvas reference](../reference/diagram-canvas.md).

The other families keep an editor page of the same shape:

1. **Pick entities** through a search filter scoped to the view's accepted types.
2. **Expand related entities** — pull in neighbours of what you have already placed.
3. **Manage connections** side by side with the entity list.
4. **Preview the rendered diagram**, then save.

Agents get the same capability through the MCP write tools, plus two helpers:

- **`artifact_diagram_scaffold`** — produce a starting diagram skeleton for a chosen type.
- **`artifact_authoring_guidance`** — return each diagram type's `when_to_use` /
  `when_not_to_use` guidance and accepted vocabulary, so an agent picks the right view before
  authoring.

### Changing what a diagram draws

On both `artifact_create_diagram` and `artifact_edit_diagram`, **`entity_ids` is the diagram's
membership**: exactly those entities are drawn, and the generated body is rendered from them. So
dropping an id from the list on an edit removes the element from the picture, along with any
connection that loses an endpoint — there is no separate step, and no need to delete and recreate the
diagram. `connection_ids` omitted means "whatever the model connects these members with"; pass it
explicitly to narrow that.

Three kinds of diagram own their picture differently, and for those the request is **refused** with
the operation that does work, rather than changing the recorded references and leaving the body
showing something else:

| Diagram | Membership lives in | Change it with |
| --- | --- | --- |
| Model-backed (has a `scoped-by` binding) | the model, through the projector | the binding's target, then `puml="auto-sync"` |
| Standalone (has `diagram-entities`) | `diagram-entities` | `diagram_entities=…` |
| `manual-layout: true` | the author's body, kept verbatim by sync | `puml=…` in the same call, or `manual_layout=false` |

Passing `puml` alongside `entity_ids` is a different request: the caller supplies the body, and the
recorded references are reconciled against what it draws.

### Changing one part of a diagram

`artifact_edit_diagram` states sets: `diagram_entities`, `diagram_connections`, `entity_ids` and
`connection_ids` each replace what the diagram holds. `artifact_patch_diagram`
(`PATCH /api/diagrams/{id}`) states a change, and everything it does not name stays as stored.
A membership change is refused on the three kinds of diagram in the table above, as it is on an edit.

| To change | Pass | On |
|---|---|---|
| A label, a note, a decision text, any field of one element or connection | `parts: [{op: "diagram.part.edit", node: <id>, fields: {…}}]` | sequence, activity, data-type and the other types drawn from their own elements |
| Add, remove, move or connect an element | `parts` with `diagram.part.create`, `remove`, `move`, `connect`, `disconnect` | the same types |
| An attribute or literal inside an element | `parts` with `diagram.subpart.create`, `edit`, `remove`, `move` | data-type |
| Which model elements and relations are drawn | `add_entity_ids`, `remove_entity_ids`, `add_connection_ids`, `remove_connection_ids` | diagrams drawn from the model |
| A binding | `set_bindings` (a binding whose id is stored replaces it), `remove_binding_ids` | every type |

Part commands are applied in order under the diagram type's
[structure rules](#structure-rules-of-activity-sequence-and-data-type-diagrams). A command naming an
id the diagram does not hold is refused with that id. A removal other parts depend on is either
carried out as the type declares, with the answer naming what went with it (a lifeline takes its
messages), or refused with the choices it waits for (a lane that holds steps: the lane to move them
to). A removed model element takes the relations it was an end of, which the answer lists as
`removed_connection_ids`, and its place in the diagram's boxes. What the diagram states about its
drawings goes too: its further drawings (`occurrence` items), and the `display_labels` and
`display_icons` entries of each of its drawings. The same holds however an element leaves a diagram: a
member list restated without it, a composition replaced without it, or a sync after the model lost
it. A file that still states a drawing of an element the diagram does not hold is named by
verification (`W390`). An added relation needs both ends drawn.

The result is verified and drawn like any diagram write, and a dry run answers the same refusals.

On a type arranged on the canvas, a patch can change the layout in the same write. `layout_patch`
takes the entries `PATCH /api/diagrams/{id}/layout` takes and applies them to the stored layout. The
layout then drops entries for parts the patch removed, and a part the patch added is placed beside
its neighbours. `layout_automatic: true` sets the stored layout aside first. Both are stated with
`parts` or alone; a patch that also changes members or bindings is refused. The editor saves a
session on a data-type diagram this way: the request carries the session's part commands and the
entries of the cards it moved.

A patch names ids its caller read, so it can state the diagram's `revision` as read in
`base_revision`. `GET /api/diagrams/{id}` answers the revision, and so does
`artifact_query_read_artifact` with `detail="full"` or a `section`. A patch stated against a diagram
that has changed since is refused with 409 over REST and with an error over MCP, on a dry run as
well, and nothing is written. The message names what changed and the revision the diagram has now.
A replacement (`PUT /api/diagrams/{id}`, `artifact_replace_diagram`) is refused the same way. Without
`base_revision` a patch applies to whatever the diagram holds.

### Correcting what a diagram claims to draw

`entity-ids-used` and `connection-ids-used` answer *which views show this element*, so a wrong entry
is a wrong answer about the model — and impact analysis reads it. Two rules decide what a write leaves
behind, and knowing which one is in play is the whole of the flow:

- **You state the set.** Pass `entity_ids` or `connection_ids` **together with `puml`** and the
  recorded list becomes exactly what you passed. Use this to correct a diagram — most often a view
  re-cut to a narrower scope, which keeps the wider view's references.
- **The body is read.** Omit them and the references are inferred from the body, deliberately
  conservatively: a stored entry is dropped only where the body *positively contradicts* it. A
  hand-laid ArchiMate body draws plain arrows with no stereotype, so no arrow can be attributed to a
  particular relation, so nothing is contradicted and nothing is dropped.

That conservatism is why a re-cut diagram does not clean itself up, and why the first rule exists.
`artifact_verify` names each wrong entry as **W307**, and the message says to pass `connection_ids`
alongside `puml`. It reports an entry on either of two grounds: the body declares both endpoints and
draws no relation between them, or an endpoint appears in neither the body nor `entity-ids-used`, so
nothing in that body could reach it.

A diagram whose layout is hand-tuned needs no exception here, and it has the shortest route of all.
`connection_ids` beside `puml="auto-sync"` corrects the references and keeps the body exactly as it
is — no layout resent, nothing in the picture moved. That matters because a hand-laid body runs to
tens of kilobytes, and restating it to fix a reference list is the kind of edit that does not fit in
a tool call.

A sync that *regenerates* the body refuses a stated set instead: there the body decides what it
draws and therefore what it records, so a stated set would be computed over and lost. Omit it and
the sync records what it drew.

### Grouping what a diagram draws

A diagram can draw **labelled boxes the model does not hold**. The label is the point: a box called
"Write Requests" says something no element type does, so a grouping is content, not layout. Pass
`authored_groupings` to `artifact_create_diagram` or `artifact_edit_diagram`, or use the Groupings
panel in the GUI's diagram authoring flow; the list replaces the diagram's boxes wholesale.

```yaml
authored-groupings:
- id: g-7Fq2aB
  label: Forces
  entity-ids: [DRV@…, DRV@…]        # one domain  → that domain's look
- id: g-Xk29Lm
  label: Cross-cutting
  entity-ids: [APP@…, DRV@…]        # several     → the dashed ArchiMate grouping look
- id: g-p0QzR4
  label: Outer
  entity-ids: [GOL@…]
  groups:                            # boxes nest, to any depth
  - id: g-Ty81cD
    label: Inner
    entity-ids: [OUT@…]
```

Every grouping has a stable `id`. A grouping passed without one is new and is given one; pass back
the `id` you read to keep a box's identity when you rename it or change its members.

Three things the declaration does not have to say:

- **How it looks.** The look is derived from the members — all in one domain gives that domain's
  background and border, members from several give the ArchiMate grouping notation (dashed, no
  fill). A subgroup's members count towards its ancestors, because a box is one thing however deep
  it goes. An explicit `stereotype` is still honoured for a deliberate exception; nothing in this
  repository needs one.
- **Which drawing it means.** A member may name an **occurrence id** as well as an entity id, so an
  entity [drawn twice](#archimate-views) can sit in a different box each time. Each drawing belongs
  to one box — the first declaration wins.
- **That it is flat.** `groups` nests.

Membership in a box beats modelled containment: the composition stays in the model, and the picture
keeps the box you asked for.

#### A grouping whose members a rule selects

Instead of listing members, a grouping may state a `rule`: a domain, or an element type within its
parent.

```yaml
authored-groupings:
- id: g-Bs1n3s
  label: Business
  rule: {domain: business}
  groups:
  - id: g-Sv2c9K
    label: Services
    rule: {type: business-service}   # the business services, taken from the box above
- id: g-Rv13wQ
  label: Under review
  entity-ids: [APP@…]                # a listed grouping claims its members first
```

A listed grouping claims its members first; every other element settles in the most specific rule
that admits it. A ruled grouping takes only elements that stand free on the diagram: an element drawn
inside the element that composes it stays there.

#### Boxes drawn automatically, and the diagram's own

An ArchiMate diagram has two rendering options for the boxes the editor computes from what it draws:
`layer_boxes` (a box round each layer's elements) and `type_boxes` (a box round two or more elements of one
type). Each is `automatic` or `own`. Layer boxes are `automatic` unless the diagram says otherwise. Type boxes
are `own` unless it says otherwise, so a new diagram draws no type box until you switch them on; a diagram
created before 0.14.0 states `type_boxes: automatic` after the repository upgrade and keeps the boxes it had:

```yaml
rendering-options:
  layer_boxes: own
  type_boxes: automatic
```

Turning one to `own` hands the boxes of that kind drawn now over to the diagram. No box is removed and
nothing moves: the picture stays as it is, and the boxes are written down as the diagram's groupings, a layer
box as `{rule: {domain: …}}`, a type box as `{rule: {type: …}}` inside the box round it. A type box that a rule
cannot state exactly, such as a type boxed on one side of a flow and bare on the other, is written down as a
listed grouping marked `box-kind: type`. The diagram's own boxes can be renamed, deleted and nested like any
grouping. From then on an element joins an own box its rule admits, and no box of that kind is added: an
element of a layer with no box stands outside any box.

The editor shows each option as a choice between its two states, *Layer boxes: automatic | own* and *Type
boxes: automatic | own*, on the canvas edit bar and in the create and edit forms.

Turning the option back to `automatic` replaces the diagram's own boxes of that kind with computed ones;
boxes you drew yourself stay. `artifact_edit_diagram` answers `boxes_written_down` and `boxes_replaced`, and a
dry run answers them without writing.

A saved diagram holds no empty box. A write that states groupings leaves out every box nothing settles in,
with any layout that sized it, and names those boxes in its warnings. A file that still holds one, written
before this rule or edited by hand, is named by verification (`W388`).

While a diagram is edited on its canvas, each box carries a small mark at its top right corner: `automatic`
for a box the editor computes, `own` for one the diagram states. A box whose last element is taken out or
removed stays for the rest of the editing session, drawn with a dashed outline and marked `empty — not saved`,
so that elements can be put into it again with *Nest in…*. *Save will write* lists it as *Remove empty box*,
and Save leaves it out. *Delete box* on its menu removes it at once. Deleting a box never removes what it
held; deleting an `automatic` box makes the boxes of its kind the diagram's own first.

### Labelling one relation on one diagram

`edge_labels` on `artifact_edit_diagram` overrides the label of a relation on that diagram only. Each
label is keyed by the relation it labels:

| The relation | Its key |
| --- | --- |
| a model connection, drawn between the two elements themselves | the connection's id |
| a model connection drawn at a further occurrence of either element | `<connection id>@<source instance>><target instance>`, an instance being an entity id or an occurrence id |
| a connection the diagram holds itself, as in a C4 view | the connection's id within the diagram |

Two relations between the same two elements therefore carry two labels. A `null` value removes one
label; omitting `edge_labels` keeps them all.

### Storing a layout

An ArchiMate diagram may carry a `layout`: where each element sits and how large it is, how boxes are
sized, where each relation attaches and bends, where its label sits, and how things stack. It holds
geometry only, keyed by the identities the diagram already uses.

```yaml
layout:
  grid: 10
  elements:                          # by instance: an entity id, or an occurrence id
    APP@1712870400.xVrBYD: {x: 320, y: 200}
    occ-clerk-again: {x: 40, y: 200, w: 160, h: 60}     # w and h only when resized
  boxes:                             # a grouping by its id; a computed box by its rule
    g-7Fq2aB: {x: 600, y: 40, w: 420, h: 260}
    rule:domain=business: {x: 40, y: 300, w: 900, h: 220}
  relations:                         # by the same key an edge label uses
    APP@1712870400.xVrBYD---APP@1776149382.lmO0mp@@archimate-serving:
      from: {side: right, at: 0.5}
      to: {side: left, at: 0.45}
      via: [[480, 210], [480, 330]]
      label: {at: 0.31, dx: 6, dy: 59}
  z: {g-7Fq2aB: 1, APP@1712870400.xVrBYD: -1}
```

Positions and sizes are whole numbers. A port is a `side` (`top`, `right`, `bottom`, `left`) and a
fraction `at` along it from the top or the left, so it stays on the border when the element is
resized. Pass the whole block as `layout` to `artifact_create_diagram` or `artifact_edit_diagram`;
`layout={}` removes it and changes nothing else, and omitting the argument keeps the stored one.

The block is stored, read back and verified, and the diagram is drawn from it: PlantUML draws the
elements, and they are placed and sized where the layout says. A relation whose route the layout
states follows it. A relation that states no route keeps the line PlantUML drew while neither of its
ends has moved from where PlantUML put it and nothing moved now lies across it; every other relation
is routed. So taking a diagram over in the editor keeps its lines, and moving one element routes only
the lines it touches. A routed line
goes round every element and every title band, enters a grouping only to reach something inside it
and crosses its border once, at a right angle, and stays inside the smallest grouping that holds both
its ends unless no route exists there. It leaves an end that carries an arrowhead or other decoration
by a straight run, and is kept apart from the other lines and from box borders. Where the layout
leaves a relation no such route, every position it states is kept and that relation alone is drawn as
one straight line between its ends. The warning names the relation and what its ends are placed over:
the usual cause is an element placed inside another's rectangle. An element is drawn inside another
only where the diagram draws the relation that makes it a part of the other.

A layout is refused when it is malformed, when it names an element, grouping or relation the diagram
does not hold, and on a `manual-layout` diagram: a diagram keeps a hand-written body verbatim or
carries a layout. An edit that removes an element, a grouping or a relation removes their layout
entries in the same write and reports it.

Verification reports a stored layout it cannot accept as an error (`E370` unreadable, `E371` an
entry naming nothing on the diagram, `E372` a layout on a diagram that cannot carry one) and what
its geometry decides as a warning: a rule key no element satisfies (`W375`), a relation that does
not leave its element straight outward (`W376`) or runs through one of its own ends (`W377`), two
connected elements over each other (`W378`), and a box over an element that is not inside it
(`W379`). On a diagram drawn from a layout it also warns about a relation drawn through text
(`W380`), one that bends right behind the decoration at one of its ends (`W381`), one that runs
along another line or a box border (`W382`), a layout that leaves a relation no route (`W383`), a layout that could not be applied to the
picture at all, which is then drawn in its automatic arrangement (`W389`), a
gap too narrow for the lines that run along it or for the straight run into an arrowhead (`W384`), a
relation drawn outside the smallest grouping that holds both its ends (`W385`), and a relation drawn
with a run that is neither upright nor level (`W386`). `W384` names the two shapes either side of
the gap and how many pixels wider it needs to be.

On every rendered diagram, laid out or not, it warns about a relation's label drawn over an element
or across the border of a box (`W391`), naming the relation and the shape. A long label on a short
line has no room beside it; a shorter label, a label broken into fewer lines, or more room between
the two elements puts it right.

### Diagrams from an earlier format

A grouping without an `id`, or an edge label keyed by two PlantUML aliases, is the earlier form and
is refused. `arch-repair upgrade --commit` gives each grouping its id and re-keys each edge label by
the relation it labels. Where two relations fit one alias pair, or none does, it leaves the label as
it is and names the candidates; set it again with `edge_labels`. See
[CLI & backend](../reference/cli-and-backend.md) for running an upgrade.

The same upgrade retypes a technology node's aggregation of an artifact, which earlier releases
permitted, to assignment. An assignment nests the artifact in its node, so the picture of a diagram
showing such a pair changes when it is drawn again. The upgrade's report names each of these diagrams.
One whose body is drawn by hand keeps its picture until it is edited with `manual_layout: false`:
*Draw automatically…* on its page, or `artifact_edit_diagram` over MCP.

An ArchiMate body also stores a copy of the styling the renderer generates: the palette, the glyphs,
each relationship's line style and the label width. Every edit restates that copy,
so a diagram nobody has edited since an upgrade that changed any of them keeps drawing the old styling.
`artifact_verify` names such a diagram as **W387**. Any edit through `artifact_edit_diagram`, including
`puml="auto-sync"`, restates it without changing what the diagram draws.

See [Interfaces & MCP](interfaces-and-mcp.md) for the full tool surface.

---

*Next: [Edit a diagram on its canvas →](editing-diagrams.md)*
