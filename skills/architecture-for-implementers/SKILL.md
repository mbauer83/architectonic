---
name: architecture-for-implementers
description: >
  Use when implementing a story or changing code, an interface, data or a deployment in a system
  modelled in Architectonic, before coding and after: the model elements the change touches, what
  constrains them and why, what depends on them, the decisions that apply; then where the build
  departs from the model and who to tell, by which route ("I changed X, should I tell someone?").
  Not for typos, formatting, renames or test-only edits.
---

# Implementing against an Architectonic model

The model states what the code is meant to be: which components exist, what they serve and depend
on, what requirements they realise, and which decisions bind them. Read it before the change and
compare after. Reading, paging and answering are in `architectonic-orient`; this is the
implementer's path through it, a few calls and kilobytes for an ordinary component.

## Before the change: find the context, then state it

Few files are ever cited in the model, so identify the context from every source you have, weigh
it, and stop when it runs out. Keep to about ten reads.

1. **Start from the task's own references.** A story may name a decision, an element, a
   requirement id, a document, or carry a diagram or GUI link (`…/entities/<id>`,
   `…/diagrams/<id>`). Resolve each: read an id directly with
   `artifact_query_read_artifact(artifact_id=…, detail="full")`; find a named decision with
   `artifact_query_search_artifacts(query="retry backoff", include_record_types=["documents"], limit=5)`.
   A decision's text links the elements it is about; an element's `referenced_in_documents` lists
   the decisions that cite it.
2. **Check the cited path,** a strong signal but not the gate:
   `artifact_query_list_artifacts(source_path="src/payments/retry.py", include_record_types=["entities", "connections"])`
   matches citations of the file and of every directory above it; ask for the directory too.
3. **Triangulate when nothing is cited or named,** from what the code offers: the module, package
   and service names; the identifiers in the change; imports and the external systems touched
   (APIs, queues, tables); the repository's README and docs; deployment names. Make a few
   targeted searches with filters, such as
   `artifact_query_search_artifacts(query="payment gateway", include_record_types=["entities"], domain="application", limit=5)`,
   `artifact_type="data-object"` for a table, or `domain="technology"` for a queue or container.
   Never search with a sentence or a file name.
4. **Widen and corroborate a candidate:** its direct relations,
   `artifact_query_find_connections_for(entity_id=…, fields=["source_name", "target_name", "conn_type", "content_snippet"])`,
   then an anchored viewpoint for the neighbourhood, nearest first:
   `artifact_query_viewpoint(action="execute", slug="element-dependencies", parameters={"anchor": "…"}, limit=15, fields=["name", "type", "anchor_modeled_distance"])`
   (`element-dependents` for the other direction). A candidate whose neighbours match what the
   code imports and calls is corroborated; one whose neighbours do not is a weak match.
5. **Rank and choose the anchor.** Strongest first: a reference in the task, a cited path, a
   search match corroborated by its neighbours, a bare search match. Name the anchor and why.
   When two candidates are equally likely, ask the person.
6. **Stop.** When the budget is spent with nothing credible, say that the model does not cover
   this area. Do not stretch a weak match. Offer to add the citation (`Source Repository`,
   `Source Paths`) where an element fits, or to write the gap up as a finding. Offer; do not write
   unasked.
7. **State the pack** in at most 40 lines before writing code: the anchor and why; each
   constraint, decision and dependent with where it came from (the task, a citation, a search, a
   viewpoint); "the model says" kept apart from "inferred"; and your confidence. If you hold the
   assurance tools, the hazards and controls bound to the anchor belong in it too.
   `references/example-context-pack.md` starts from a cited path;
   `references/example-story-to-pack.md` starts from a story that names a decision.

## After the change: deviations

Compare what you built with the pack at the model's granularity: components, interfaces, data, the
relations between them and where they run, not functions or classes. Refactoring inside one
element is not a deviation. A deviation changes something the model states:

- a dependency added, removed or rerouted between modelled elements (a direct call instead of
  through a queue);
- a responsibility moved between components, or a new component, interface or data object others
  now use;
- where something runs or what it is deployed with;
- a requirement that cannot be met as stated, or a decision whose consequences no longer hold.

For each, work out what forced it and which elements and decisions it touches. Describe it in the
model's terms: the relationship type that carries the meaning, checked with
`artifact_authoring_guidance(filter=["application-component"], target="data-object")`; the reason
in the connection's description; a decision record when it bends a decision; the citation if files
moved.

## Feeding it back

Choose the route by who owns the element and what you may do (`artifact_query_caller_access`
answers your roles). Show every write first with `dry_run=true`; the person agrees before it is
made.

- **The engagement's own element, and a writer role:** edit, verify, and save with a message
  saying what changed and why: `artifact_save_changes(message="…")`. A save commits and pushes by
  default, so ask first; `artifact_query_sync_status` shows the result.
- **Enterprise content** (not found by `artifact_query_read_artifact(artifact_id=…, repo_scope="engagement")`):
  the edit is recorded as a change. `artifact_list_changes` lists it;
  `artifact_submit_changes(artifact_ids=[…])` sends it for review, only when the person says so.
- **A deviation that reopens a design choice:** a candidate architecture for the architect
  (`candidate_create`), not an edit of the baseline. It needs a role on the whole engagement.
- **No write role:** write the finding for the element's owner: the elements, what the model says,
  what was built, why, and the change you suggest.

Never promote to the enterprise from implementation work, and never edit repository files by hand.
