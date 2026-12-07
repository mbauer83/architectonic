---
name: architecture-for-implementers
description: >
  Before changing code in a system modelled in Architectonic: find the model elements that cite
  the files you will touch, what constrains them and why, what depends on them and the decisions
  that apply; afterwards, judge where the build departs from the model and feed that back by the
  right route. Use when implementing a story, fixing behaviour, or changing an interface, data
  structure or deployment with the Architectonic tools connected. Not for typos, formatting,
  renames or test-only edits.
---

# Implementing against an Architectonic model

The model states what the code is meant to be: which components exist, what they serve and
depend on, what requirements they realise, and which decisions bind them. Read that before the
change, so the change respects it; compare after, so the model stays true. How to read, page and
answer is in `architectonic-orient`; this skill is the implementer's path through it. The reads
below take three or four calls and a few kilobytes for an ordinary component.

## Before the change: the context pack

1. **Find the elements by path.**
   `artifact_query_list_artifacts(source_path="src/payments/", include_record_types=["entities", "connections"])`
   lists what cites a file or directory in its source evidence (`Source Paths`). A file asked for
   also matches a directory cited above it. Add `source_repository=` when the model cites several
   repositories. Over REST: `GET /api/entities?source_path=…`.
2. **If nothing cites the path,** search by the noun of the thing (the service, the concept), not
   the file name: `artifact_query_search_artifacts(query="payment gateway", include_record_types=["entities"], limit=5)`.
   When you have resolved the element this way, offer to add the citation (`Source Repository`,
   `Source Paths`, and `Source Revision` when you cite line ranges) so the next task finds it by
   path. Offer; do not write it unasked. It is a model write and follows the routes below.
3. **Read the element:** `artifact_query_read_artifact(artifact_id=…, detail="full")`. Its
   `referenced_in_documents` are the decisions that cite it: read only the section that cites it
   (`section="Decision"`).
4. **Its direct relations:** `artifact_query_find_connections_for(entity_id=…, fields=["source_name", "target_name", "conn_type", "content_snippet"])`.
   The requirements it realises and the data it accesses constrain it; the elements it serves or
   flows to, and those that access it, depend on it. `content_snippet` is the relation's
   description, usually the reason.
5. **What it leads to further away:** `artifact_query_find_neighbors(entity_id=…, traversal="derived", max_hops=2)`
   adds the relations reached through other elements, such as the outcome a realised requirement
   serves. On a heavily connected element, add `conn_type=` instead of more hops; never three hops
   with `include_potential`.
6. **If you hold the assurance tools,** the hazards, controls and open findings bound to the
   element are part of the pack; the assurance skills say how to read them.
7. **State the pack** in at most 40 lines before writing code: the element, each constraint with
   its reason, the dependents, the decisions, and anything the model marks as draft or open.
   `references/example-context-pack.md` shows one.

## After the change: deviations

Compare what you built with the pack, at the model's granularity. The model describes
components, interfaces, data, relations between them and where they run. It does not describe
functions or classes, so refactoring inside one element is not a deviation. A deviation is a
change to something the model states:

- a dependency added or removed between modelled elements, or one that now goes another way
  (direct call instead of through a queue);
- a responsibility moved from one component to another, or a new component, interface or data
  object that others now use;
- a change to where something runs or what it is deployed with;
- a requirement that cannot be met as stated, or a decision whose consequences no longer hold.

For each, work out what forced it (a constraint, a defect in the plan, something the requirement
did not foresee), and which modelled elements and decisions it touches. Then describe it in the
model's own terms: the relationship type that carries the meaning (serving, flow, access,
realisation), checked with `artifact_authoring_guidance(filter=["application-component"], target="data-object")`
for what is permitted between two types; the reason in the connection's description; and a
decision record when it reverses or bends a decision. Update the citation if files moved.

## Feeding it back

Choose the route by who owns the element and what you may do. Every write is shown first with
`dry_run=true`, and the person agrees before it is made.

- **The engagement's own element, and you hold a writer role:** edit it, verify, and save with a
  message that says what changed and why: `artifact_save_changes(message="…")`. Saving commits and
  pushes the engagement repository by default; ask before saving.
- **Enterprise content** (an element that `artifact_query_read_artifact(artifact_id=…, repo_scope="engagement")`
  does not find): the edit is recorded as a change, not
  written. List it with `artifact_list_changes`; `artifact_submit_changes(artifact_ids=[…])` sends
  it for review, so only when the person says so.
- **A deviation that reopens a design choice:** propose it as a candidate architecture for the
  architect (`candidate_create`) rather than editing the baseline. Candidates need a role on the
  whole engagement.
- **No write role:** write the finding for the element's owner: the element names, what the model
  says, what was built, why, and the change you suggest. The product has no finding record yet.

Never promote to the enterprise from implementation work: promotion is the architect's decision.
Never edit the repository's files by hand: the tools verify every write.
