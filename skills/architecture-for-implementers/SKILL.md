---
name: architecture-for-implementers
description: >
  Use when implementing a story or changing code, an interface, data or a deployment in a system
  modelled in Architectonic, before coding and after: the model elements the change touches, what
  constrains them and why, what depends on them, the decisions that apply; then where the build
  departs from the model and who to tell, by which route ("I changed X, should I tell someone?").
  Not for planning or choosing between designs, typos, formatting, renames or test-only edits.
---

# Implementing against an Architectonic model

The model states what the code is meant to be: which components exist, what they serve and depend
on, what requirements they realise, and which decisions bind them. Read it before the change and
compare after. This is the implementer's path through the model, a few calls and kilobytes for an
ordinary component, and the calls it needs are written out below.

Other skills are loaded only at the step that needs one, and not for a read shown here:
`architectonic-orient` when a question goes beyond these reads or an answer is paged or refused;
`architecture-modelling` to state and write a change to the model; `architecture-decisions` when
the story's premise does not hold, its scope is unclear, or a design choice is reopened.

## Before the change: find the context, then state it

Few files are ever cited in the model, so identify the context from every source you have, weigh
it, and stop when it runs out. Finding the anchor should take about a dozen reads; once it is
found, read whatever bears on the change.

1. **Start from the task's own references.** A story may name a decision, an element, a
   requirement id, a document, or carry a diagram or GUI link (`…/entities/<id>`,
   `…/diagrams/<id>`). Resolve each: read an id directly with
   `artifact_query_read_artifact(artifact_id=…, detail="full")`; find a named decision with
   `artifact_query_search_artifacts(query="retry backoff", include_record_types=["documents"], limit=5)`.
   A decision's text links the elements it is about; an element's `referenced_in_documents` lists
   the decisions that cite it.
2. **Check the cited path,** a strong signal but not the gate:
   `artifact_query_list_artifacts(source_path="src/payments/retry.py", include_record_types=["entities", "connections"])`
   matches citations of the file and of every directory above it; ask for the directory too. A
   deployment whose listing takes no `source_path` predates citations: skip this step.
3. **Triangulate when nothing is cited or named,** from what the code offers: the module, package
   and service names; the identifiers in the change; imports and the external systems touched
   (APIs, queues, tables); the repository's README and docs; deployment names. Make a few
   targeted searches with filters, such as
   `artifact_query_search_artifacts(query="payment gateway", include_record_types=["entities"], domain="application", limit=5)`,
   `artifact_type="data-object"` for a table, or `domain="technology"` for a queue or container.
   Never search with a sentence or a file name. For a defect, find the code that has to change
   first, and anchor on the element that owns that code, not on the surface that reported it.
4. **Widen and corroborate a candidate:** its direct relations,
   `artifact_query_find_connections_for(entity_id=…, fields=["source_name", "target_name", "conn_type", "content_snippet"])`,
   then an anchored viewpoint for the neighbourhood, nearest first:
   `artifact_query_viewpoint(action="execute", slug="element-dependencies", parameters={"anchor": "…"}, limit=15, fields=["name", "type", "anchor_modeled_distance"])`
   (`element-dependents` for the other direction). A candidate whose neighbours match what the
   code imports and calls is corroborated; one whose neighbours do not is a weak match.
5. **Rank and choose the anchor.** Strongest first: a reference in the task, a cited path, a
   search match corroborated by its neighbours, a bare search match. Name the anchor and why.
   When two candidates are equally likely, ask the person.
6. **Stop** when a dozen reads have found nothing credible: say that the model does not cover
   this area, and do not stretch a weak match. Offer to add the citation (`Source Repository`,
   `Source Paths`) where an element fits, or to write the gap up as a finding; do not write
   unasked.
7. **Find the guidelines that apply, and apply them.** A model may hold coding guidelines,
   conventions, standards and principles as documents (a standard, a specification, a decision),
   as principle or constraint elements, as requirements, or as guidance layers; `artifact_help`
   lists its entity types. The repository's own agent instructions and contributing
   guide bind the code too, and come first; the model's guidelines add to them. Search twice:
   - **general**, for what applies to all code here:
     `artifact_query_search_artifacts(query="coding guidelines", include_record_types=["documents"], limit=5)`,
     then "conventions", "style guide", "best practices". Every standard:
     `artifact_query_list_artifacts(artifact_type="standard", include_record_types=["documents"], fields=["name", "status"])`
     (search narrows entities by type, not documents). Principles:
     `artifact_query_list_artifacts(artifact_type="principle", fields=["name", "status"])`.
   - **specific** to the anchor: the standards and specifications among its
     `referenced_in_documents` (by `doc_type`), the principles, constraints and requirements among
     its relations, and the standards its decisions name.

   Read each one that bears on the change whole, or its specifying section, and follow it while
   writing the code. If none is found, say so; never invent one.
8. **Assemble the pack** before writing code: the anchor and why; each constraint, decision and
   dependent with where it came from (the task, a citation, a search, a viewpoint); each
   guideline, why it applies and how the change will meet it; "the model says" kept apart from
   "inferred"; and your confidence. If you hold the assurance tools, the hazards and controls
   bound to the anchor belong in it too. The pack is working context for the implementation and
   has no size limit: keep everything relevant that you found, and use it while writing. What you
   show the person, to understand the change or to decide something, is the condensed form: the
   anchor, what binds the change, what is unsure, and the questions that need an answer.
   `references/example-context-pack.md` starts from a cited path;
   `references/example-story-to-pack.md` starts from a story that names a decision and applies
   two guidelines.

## While building

For each safety requirement on a controller, one test in which two executions overlap: the first is
given up at its timeout and is still running when the second starts. A requirement that has only
single-execution tests is not verified.

## After the change: deviations

Compare what you built with the pack at the model's granularity: components, interfaces, data, the
relations between them and where they run, not functions or classes. Then read once each diagram
that draws the anchor, the activity and sequence diagrams included, against the build: every step,
message, guard and note either holds in the code or is a finding. Where they disagree, the code may
be wrong as well as the diagram. A diagram's sentence that claims a guarantee no element,
requirement or decision of the model carries (one transaction across steps, at most once) is
checked like any other. Refactoring inside one element is not a deviation. A deviation changes something the model
states:

- a dependency added, removed or rerouted between modelled elements (a direct call instead of
  through a queue);
- a responsibility moved between components, or a new component, interface or data object others
  now use;
- where something runs or what it is deployed with;
- a requirement that cannot be met as stated, or a decision whose consequences no longer hold;
- a departure from a guideline in the pack. Check the change against each one; a departure you
  can justify is fed back like any other deviation, with the reason.

For each, work out what forced it and which elements and decisions it touches. Describe it in the
model's terms: the relationship type that carries the meaning, checked with
`artifact_authoring_guidance(filter=["application-component"], target="data-object")`; the reason
in the connection's description; a decision record when it bends a decision; the citation if files
moved.

## What deserves feeding back

Feed back what would change an architect's decision if the model held it, or would mislead the
next implementer if it did not. At the model's granularity, that is:

- an element added, changed or gone: a component, interface, data object, node or external
  system, including a new external dependency;
- a relation the code now has that the model lacks or contradicts;
- a decision taken or revised, as a decision record that cites the requirements it serves (a
  decision does not replace a requirement);
- a guideline, principle or constraint found violated or unworkable, with the reason;
- a requirement found unmet, ambiguous or obsolete, and a risk discovered.

Leave out internal refactors and helpers; files and modules below an element's granularity;
naming and style; temporary workarounds that carry no decision; what the code, tests or commit
message state better; counts that change with ordinary work; data types that are no contract;
functions below the level where planning happens. Say what you left out and why.

One discovery is one change: an element, its relations and the decision behind it travel
together, and findings with one cause are one. State it as specifically as what was built allows,
and do not invent a parent to group siblings. `architecture-modelling` has the rules for type,
relation and name; load it when the change is written, not before.

## Feeding it back

Choose the route by who owns the element and what you may do; `references/change-routes.md` says
how each route works on MCP, REST and in the GUI. Show every write first with `dry_run=true`; the
person agrees before it is made.

- **The engagement's own element, and a writer role:** edit, verify, and save with a message
  saying what changed and why. A save commits and pushes by default, so ask first.
- **Enterprise content** (not found by `artifact_query_read_artifact(artifact_id=…, repo_scope="engagement")`):
  the edit is recorded as a change; submit it for review only when the person says so.
- **A deviation that reopens a design choice:** do not settle it, and do not edit the decision or
  the baseline. Prepare it for the people who plan and decide, architects among them, so that
  they can review it, judge it and change it: what the decision says, what was built and why,
  the elements it touches, the ways forward you see and what each would cost. Load
  `architecture-decisions` for the form this takes in the repository, which may be a written
  finding, a draft decision record or a candidate architecture.
- **No write role:** write the finding for the element's owner: the elements, what the model says,
  what was built, why, and the change you suggest.

Never promote to the enterprise from implementation work, and never edit repository files by hand.
