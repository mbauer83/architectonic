---
name: architecture-for-implementers
description: >
  Use when implementing a story or changing code, an interface, data or a deployment in a system
  modelled in Architectonic, before coding and after: the model elements citing the files, what
  constrains them and why, what depends on them, the decisions that apply; then where the build
  departs from the model and who to tell, by which route ("I changed X, should I tell someone?").
  Not for typos, formatting, renames or test-only edits.
---

# Implementing against an Architectonic model

The model states what the code is meant to be: which components exist, what they serve and depend
on, what requirements they realise, and which decisions bind them. Read it before the change and
compare after. Reading, paging and answering are in `architectonic-orient`; this is the
implementer's path through it, a few calls and kilobytes for an ordinary component.

## Before the change: the context pack

1. **Find the elements by path:**
   `artifact_query_list_artifacts(source_path="src/payments/", include_record_types=["entities", "connections"])`.
   A file asked for also matches a directory cited above it; add `source_repository=` when the
   model cites several repositories.
2. **If nothing cites the path,** search by the noun of the thing, not the file name:
   `artifact_query_search_artifacts(query="payment gateway", include_record_types=["entities"], limit=5)`.
   Then offer to add the citation (`Source Repository`, `Source Paths`, and `Source Revision` for
   line ranges) so the next task finds it by path. Offer; do not write it unasked.
3. **Read the element:** `artifact_query_read_artifact(artifact_id=…, detail="full")`; for each
   decision in `referenced_in_documents`, read only `section="Decision"`.
4. **Its direct relations:** `artifact_query_find_connections_for(entity_id=…, fields=["source_name", "target_name", "conn_type", "content_snippet"])`.
   What it realises and accesses constrains it; what it serves or flows to, and what accesses it,
   depends on it. `content_snippet` is the relation's description, usually the reason.
5. **Further away:** `artifact_query_find_neighbors(entity_id=…, traversal="derived", max_hops=2)`,
   such as the outcome a realised requirement serves. On a busy element add `conn_type=`; never
   three hops with `include_potential`.
6. **If you hold the assurance tools,** the hazards and controls bound to the element belong in
   the pack; the assurance skills say how to read them.
7. **State the pack** in at most 40 lines before writing code: the element, each constraint with
   its reason, the dependents, the decisions, anything marked draft or open.
   `references/example-context-pack.md` shows one.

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
