# Architecture Modeling

> Modeling aims for conformance with the
> [ArchiMate 4.0](../reference/archimate-4-conformance.md) standard; conformance has not
> been independently verified, so no conformance claim is made.

The model is a graph of typed **entities** connected by typed **connections**, organised
into **domains** (motivation, strategy, business, application, technology, implementation,
and a common cross-domain layer) and rendered through several **diagram families**. Every
artifact is a git-versioned markdown file with structured frontmatter, reachable through the
GUI, the REST API, the CLI, and the MCP tools.

&nbsp;

## On this page set

| Page | What it covers |
|---|---|
| [Scratchpad](scratchpad.md) | Somewhere to think before anything is typed — notes and links on a canvas, lifted into the model when they are ready |
| [Projects & grouping](projects-and-grouping.md) | The three independent grouping axes and the group lifecycle |
| [Proposing changes](proposing-changes.md) | Editing content the engagement does not own — what a recorded change is, submitting a set for review, and bringing one onto a moved artifact |
| [Reviewing proposed changes](reviewing-changes.md) | Deciding what engagements propose to the enterprise repository — the Reviews list, what a change needs, accepting a consistent part, rejecting the rest with a reason, and what the engagement is shown |
| [Views & exploration](views-and-exploration.md) | List view, treemap, grid, full-text search, and graph navigation |
| [Diagramming](diagramming.md) | ArchiMate, matrix, activity, sequence, C4, and datatype (UML class) diagram families, and reading a diagram by focus and reach |
| [Edit a diagram on its canvas](editing-diagrams.md) | Arranging an ArchiMate diagram by hand, adding elements and relations, nesting, and saving model and diagram in one write; editing sequence, activity and data-type diagrams through menus at the pointer |
| [Icons on diagram elements](icons.md) | Product logos and pictures of your own on ArchiMate and C4 elements — the library, a diagram's own icons, and which one an element shows |
| [Viewpoints](viewpoints.md) | Saved, criteria-based ways of looking at a slice of the model — definitions, applications to existing diagrams, and ad-hoc execution |
| [Motivation coverage](coverage-semantics.md) | What "covered" means when a goal fans out — branch-complete realization, obligations for absent nodes, and why a diagnostic observation is never a gap |
| [Candidate architectures](candidate-architectures.md) | Named alternatives read over the live model: sketching, stacking, comparing, integrating, applying directly or as a target state, and abandoning; the same through MCP and REST, with arranging and saving a diagram |
| [Run a stress analysis](stress-analysis.md) | Testing an architecture against its environment: the naive architecture on its canvas, stressors, incidence, end states, adaptations, and what residuality measures |
| [Stress test set](stress-test-set.md) | Judging a stress analysis against a test set kept apart from the design work, and reading the residuality coefficient |
| [Impact analysis](impact-analysis.md) | Deriving indirect relationships from real connections — certain vs. potential, impact workflows, materializing a derived relationship |
| [Interfaces & MCP](interfaces-and-mcp.md) | The MCP read/write tool surface, REST API, and GUI parity |
| [Agent skills](skills.md) | The skills an AI agent loads for looking things up, implementing against the model, modelling and assurance, and how to install them |

&nbsp;

## The artifact families

Four kinds of artifact share one consistent metadata model (name, version,
`status` ∈ {draft, active, retired}, keywords, timestamps):

- **Entities** — typed nodes scoped to a domain (Goal, Requirement, Capability, Service,
  Application Component, Node, …). Each entity is a standalone file.
- **Connections** — typed, directed relationships (realizes, supports, composes,
  specializes, serves, …) with optional source/target multiplicity and a description.
- **Diagrams** — views over the model, in one of the diagram families below.
- **Documents** — ADRs, standards, specifications, and other structured docs with required
  sections and frontmatter (see [Document types](../05-extensibility/document-types.md)).

&nbsp;

## The two-tiered repository

Modeling happens against two repositories:

- **Engagement repo** — project-specific work. New entities, connections, diagrams, and
  documents are created here.
- **Enterprise repo** — the curated, organization-wide baseline. Engagement tools read it
  but do not write to it directly.

Content moves up through an explicit, traced **promotion** step. Enterprise entities may
only reference other enterprise entities; engagement entities may reference both. The
verifier enforces this asymmetry. See
[Git sync & promotion](../reference/git-sync-promotion.md) for the full lifecycle.

&nbsp;

## Always-on verification

Every write is verified before it commits, and the whole repository can be verified on
demand. Checks cover schema conformance, referential integrity, cross-repo reference rules,
PlantUML diagram syntax, and document frontmatter and section structure. Agents receive
structured error codes and locations; humans see inline feedback in the GUI.

Findings come in three kinds:

- an **error** (`E…`) is a definitional fault; the write that would introduce it is refused;
- a **warning** (`W…`) is a claim that is wrong but not fatal, such as a diagram listing a relation it does
  not draw;
- **advice** (`A…`) is a modelling heuristic that may be a deliberate choice. It never blocks a write, a
  save or a promotion. On a draft element it is a small marker on the element's page and a count in the
  verify summary; on an active element it is listed with its reason; the promotion dry run lists it.

An advice can be accepted on the element's page (**Accept…**, with a short reason), or by writing
`accepted_advice` through the ordinary entity edit (REST or `artifact_edit_entity`). The element stores it as

```yaml
accepted-advice:
- code: A341
  reason: A checklist; the steps run in any order.
```

and the advice stays quiet at every status. Only advice can be accepted, never a warning or an error.

**A341** is the first advice: a process or value stream — a type the ontology declares to be an ordered
sequence — composes two or more parts and no triggering or flow relation orders them, directly or along a
path through other elements. Either relate the parts by the order they run in, or, if they are grouped by
what they do rather than when, the element may be a function.

**A127** marks a stored relationship that is *derived*. ArchiMate states which relationships hold
directly between two element types; the rest of what it permits follows from a chain of direct ones with
the elements in between left out. A component assigned to a function, for example, stands for the
component being assigned to a role and the role to the function. The meta-ontology lists which derived
relationships a model may store. A stored one is valid, and the advice says what it stands for and whether
the model also holds that chain between the same two elements, in which case the stored relationship
repeats it. A relationship to or from a grouping is not derived: it stands for relationships with the
grouping's members, so it reads as direct and earns no A127.

Every read of a connection says the same in one field, `relationship_standing`: `direct`, or `derived`.
The connection lists and the entity context of the REST API carry it, as do
`artifact_query_find_connections_for`, `artifact_query_read_artifact` and the modelled connections of a
viewpoint execution. A relation the ontology classifies as neither, such as one a diagram type owns, has
none. In the GUI a derived relationship carries a small *derived* mark where connections are listed: on
an element's page, in the Reading panel and in the relationship editor.

A derived relationship outside that list is refused when written. The refusal names the direct
relationships it follows from, as alternatives where there are several, so the model can state those
instead. A relationship ArchiMate derives nowhere between the two types is refused with the permitted
alternatives alone. To ask before writing, `artifact_authoring_guidance` with a source type in `filter`
and a `target` type, or `GET /api/ontology/pairs`, answers under `derivation` which relationship types are
direct and which are derived, each derived one with whether it may be stored and its routes.

To ask about several relationships at once, pass them as `check` to `artifact_authoring_guidance`, or
post them as `relationships` to `POST /api/ontology/relationship-checks`. Each is named by its source
type, connection type and target type, and each is answered with one standing: `permitted` for a direct
relationship, `derived-storable` for a derived one a model may store, `derived` for a derived one it may
not, and `refused` for one ArchiMate does not have between the two types. A relationship a model may
not store comes with what it may store instead, and a derived one with the routes it follows from.

---

*Next: [Projects & grouping →](projects-and-grouping.md)*
