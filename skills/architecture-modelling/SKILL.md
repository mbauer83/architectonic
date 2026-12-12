---
name: architecture-modelling
description: >
  Use when the content of an Architectonic architecture model is to be written or changed: add,
  connect, rename, retire or restructure elements and relations in any domain (motivation,
  strategy, business, application, technology, implementation), model a process with its steps,
  sketch on a scratchpad before the shape is clear, write a document beside the model, create,
  change, arrange or check a diagram or matrix, feed back what was built, or judge whether an area
  is modelled at the right grain. Not for reading the model, choosing between options, modelling
  an existing codebase or infrastructure from its sources, or safety and security analyses.
---

# Writing an Architectonic model

The model is a graph of typed elements and relations, with diagrams that draw parts of it and
documents that cite it. This skill is for deciding what goes into it and writing it. All writing
goes through the product's tools; never edit repository files by hand.

Neighbouring work, each loaded only at the step that needs it:

- `architectonic-orient` to find and read what the model holds;
- `architecture-decisions` to scope a planning item, weigh options or record a decision;
- `reverse-architecture` to model a system from its code, infrastructure or documentation;
- `assurance` for hazards, risks and their diagrams;
- `references/change-routes.md` for saving, proposing a change to enterprise content, promotion,
  and what the status words mean.

## Where to start

Start wherever the person is. A goal, a process, a component, a deployment and a data contract are
all valid first elements, and work may move between domains as the conversation does. Model what is
known, connect it to what exists, and name what is still missing as a gap. Do not invent goals or
components to make a chain complete, and do not hold the person to an order or to a definition of
completeness they did not ask for.

Some orders tend to help, and are worth offering when the person has no preference:

- a picture of the motivation for a change, and of the current baseline across the domains it
  touches, before working out the change itself;
- business concepts, their relations and behaviour before application, data and technology;
- data and contracts early, because they help work out application and technology.

## Deciding what to model

- **Model what a reader will look up.** An element earns its place when a decision, a requirement
  or a question someone will ask needs it. Ask who reads it and what they do with it. Code files,
  functions, configuration keys and payloads that are no contract are evidence for elements, not
  elements; cite them as sources instead. Test suites are usually below the model too, but may be
  modelled when the person wants them, for example as the evidence that a requirement is met.
- **Look before creating.** Search by a noun or two and a synonym, then list the type to be sure
  it is absent: `artifact_query_list_artifacts(artifact_type="application-component", fields=["name"])`.
  Check whether the same name already exists under another type. Reuse what fits; do not stretch
  an element to mean something else to avoid creating one.
- **Take the type from the product.** `artifact_authoring_guidance(filter=["process"])` says when
  to create a type and when not; `artifact_help` lists every type. With a `target`,
  `artifact_authoring_guidance(filter=["process"], target="function")` answers which relations the
  pair permits; `detail="full"` adds what each means. Before recording several relations, check
  them in one call: `artifact_authoring_guidance(check=[{"source_type": "process",
  "connection_type": "archimate-triggering", "target_type": "function"}, …])` answers each as
  `permitted`, `derived-storable`, `derived` or `refused`, with the chains a derived one follows
  from; `POST /api/ontology/relationship-checks` answers the same over REST.
- **Be specific where you can, and commit as late as is responsible.** Use the most specific type,
  name and relation that you know to be true; a vague element helps nobody. Where something is not
  known yet, leave it open instead of guessing: a note on a scratchpad, an element in `draft`, a
  requirement that realises a goal directly until the outcome between them is known. Committing
  late can also mean deciding early on something that keeps options open, such as relating two
  components through a contract (an interface, a data object) instead of to each other's
  implementation.
- **Requirement or decision.** A requirement states what must hold; a decision chooses how. "Store
  artifacts as files" is a decision: propose a decision record that cites the requirement it
  serves (`architecture-decisions`), and keep both.
- **Relations.** Do not state a relation that two existing relations already give in two steps,
  and do not put an association in its place. Use composition only where the part belongs to that
  whole alone and is not used elsewhere or on its own; otherwise use aggregation.
- **A flow of data.** Before writing one, name each hop: the behaviour that writes it, the store
  that holds it (a data object, or an artifact where it is a file or a table), and each behaviour
  that reads it, each with its access relation to the store. Check the set in one `check=[…]`
  call; a component's access is derived through the behaviour assigned to it.
- **Names.** A name is read without its surroundings, in a search result or a list, so it must say
  what the thing is by itself. Use the words its owner would use in a sentence: "Order Intake",
  "Payment Gateway Adapter". Do not lift a name from code or a comment (`OrderSvcImpl`), do not
  use a slogan nobody could check ("Seamless Experience"), and keep numbers that everyday work
  changes out of names and summaries ("Seven Validation Rules"). A summary is one sentence saying
  what the element is and what it is for, without repeating the name; a requirement's summary
  states the constraint.
- **Descriptions.** A description says what the element is, does and is for, in sentences a
  reader can check against the model. It does not narrate how the element was found, repeat
  identifiers from the code, or claim a guarantee (one transaction, exactly once, in order) that
  no element, requirement or decision of the model carries; state that guarantee where it belongs
  first. The same holds for a note, a message or a guard in a diagram.
- **Where it goes.** `group` on a create places the element in the folder a reader would look in.
  Ask when it is not plain, and do not open a group for one element.
- **Status.** `draft` while undecided or not yet built, `active` once it is the agreed state,
  `deprecated` to retire.

## Behaviour: services, processes, functions, events

A process is modelled with its steps. It composes or aggregates the sub-processes, functions and
events it consists of, and triggering and flow relations between them state their order and what
passes between them. A process whose parts have no order draws advice A341 from the verifier:
relate the parts, or make it a function if they are grouped by what they do and not by when.

Keep the steps at the level people talk about the process: stages someone could name, hand over or
decide about. Activity and sequence diagrams sit below that level and above the code; use them for
the detailed technical flow, each decision and each call, and keep those out of the model.

| | Too coarse | About right | Too fine |
|---|---|---|---|
| service | "Platform Service" | "Order Tracking" | "Return the Next Page of Orders" |
| process | "Manage Orders" | "Order Fulfilment", composed of "Check Stock", "Take Payment" and "Ship Order" in that order | "Validate the Request Body" |
| function | "Backend Processing" | "Fraud Scoring" | a method of a class |
| event | "Something Happened" | "Order Placed", "Payment Declined" | one event per log line |
| role | "User" | "Order Clerk" | one role per permission |

To find the level: the reader would use the element's name in a sentence of their own; a decision,
requirement or constraint attaches to it; and it has neither a single child nor dozens of
siblings. Do not create a business, an application and a common-domain service with one name.

A process groups steps by when they happen and a function groups behaviour by what it does. A
grouping gathers elements a reader should see together when none of them owns the others; where
one does, composition or aggregation states it, and a diagram that draws that relation nests the
part in its whole.

## Sketching before the shape is clear

The exact shape and model of something is rarely clear at the beginning. A scratchpad holds notes
and links with no type required: `scratchpad_create(name="Order intake")`, then
`scratchpad_edit` with the `version` last read to add and change notes. Give a note a domain or a
type when the conversation settles it. `scratchpad_lift(artifact_id=…, selection=[…], version=…)`
plans what the chosen notes would become in the model and writes it with `dry_run=false`; a lift
never writes back to the scratchpad, and a second lift creates only what is new. While the person
is sketching, do not create typed elements for them.

## Writing

- **Every write is a dry run first.** Creates, edits and deletes default to `dry_run=true` and show
  the file or the diff. Show it, and write with `dry_run=false` when the person agrees.
- **A set that belongs together is one write.**
  `artifact_bulk_write(items=[…], detail="full")` stages every item, verifies the repository as a
  whole and writes all or none. A created item with `"_ref": "intake"` is named `"$ref:intake"`
  by later items, so relations travel with their elements. Read the assigned ids from `refs`.
- **Edits are patches.** `artifact_edit_entity(artifact_id=…, summary="…")` changes only what is
  passed; `properties` are patched key by key. Read the dry-run diff for changes you did not mean.
- **Removing.** One element with `artifact_delete_entity(artifact_id=…)`, which is refused while
  something still refers to it; several, with what depends on them, through `artifact_bulk_delete`.
- **Documents.** `artifact_create_document(doc_type="adr", title="…")` without a body shows the
  sections the type asks for, as a dry run. Edit one section with `artifact_edit_document` and
  `section`; typed tables with `artifact_edit_document_table`. Link elements by id in the text.
- **Verify afterwards.** `artifact_verify(repo_scope="engagement")`: no errors, and no warnings on
  what you wrote. Advice (codes starting with A) is a heuristic; follow it or accept it on the
  element with a reason. Then read an anchored viewpoint on a new element with
  `architectonic-orient`: a small connected answer is what coherence looks like, an empty one is
  an orphan.
- **Hand over** by element name with GUI addresses (`<deployment>/entities/<id>`). Unsaved work is
  a normal state to hand over; saving is the person's call (`references/change-routes.md`).

## Feeding back what was built

Read the requirements and the elements concerned first. Edit where a statement changed, add where
nothing states it, and propose a decision record where a decision was taken or bent. Work not yet
merged is `draft`.

## Diagrams

A diagram is drawn from model content for someone. It may serve several purposes and answer
several questions, and it states at least one stakeholder and one concern it addresses, as
`stakeholders` and `concerns` on the diagram, or inherited from the viewpoint it applies. Choose
its type from the question (`artifact_authoring_guidance(diagram_type="archimate-layered")` says
when a type fits). Model first and picture second: the usual create passes `entity_ids` and the
body is generated from the relations the model holds. A dense many-to-many is a matrix; a list
or a yes-or-no question is not a picture.

A diagram that verifies can still be unreadable. Look at the rendered picture, or give the person
its address (`<deployment>/diagrams/<id>`) and ask.

`references/diagrams.md` has the mechanics: creating, changing members and labels, boxes,
arranging, hand-drawn bodies, refreshing and checking. Read it when a picture is made or changed.
`references/diagram-layout-example.md` walks through placing elements and stating a route.

## Is this area modelled at the right grain?

Signs of too much: one name at two types; elements in no diagram, cited by no document and with
one relation or none; summaries that name files or identifiers; a whole and its part both related
to the same target; siblings by the dozen. Signs of too little: one element standing for
everything a requirement distinguishes. Read the area, name each finding with its elements, and
propose what to merge, retype or remove. Do not merge or delete until the owner of the content
agrees; elements that promoted content, a decision record or the assurance store refers to need
their referrers dealt with first.

## What is not on every surface

- A diagram's rendered picture: the GUI and REST (`GET /api/diagrams/{id}/svg`), not MCP.
- The interactive export of a diagram: GUI and REST.
- The document types a repository offers: REST (`GET /api/document-types`) and the GUI; over MCP
  the dry run of a document create shows one type's sections.
