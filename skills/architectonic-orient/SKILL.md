---
name: architectonic-orient
description: >
  Use first for any question answered from an Architectonic architecture model, before calling
  its read tools: what something is and why it exists, which decisions apply, what depends on
  what, which requirements are met, what to back up or deploy, what changed, where a newcomer
  starts, which diagram shows something, which engagement you are in and what you may do.
  Answers in the asker's terms. Reading only; not for general architecture advice or editing.
---

# Finding and understanding what an Architectonic repository holds

The repository is a graph of typed **entities** and **connections**, with **diagrams** that draw
parts of it and **documents** (decisions, specifications) that cite it. It lives in an
**engagement** above a shared **enterprise** baseline; reads cover both unless `repo_scope` narrows.

## Where you are

- `artifact_query_caller_access` says who you act as, which engagement the address names, which
  others you can read, your roles and what you may read and write. `artifact_query_stats` confirms
  which repository answers. The engagement is in the address, `/e/<name>/…`, on MCP, REST and GUI.
- **"Not found" can mean "not yours to see".** Content outside the spaces a role or token covers,
  and assurance records above a clearance, are answered as not existing. Say so; never claim the
  thing does not exist.

## The reading contract

Lists answer `{items, next_cursor, total}`, 50 rows a page (search: 10). For more, pass
`next_cursor` back as `cursor`; stop when it is null or absent. Ask only for the row keys you need
with `fields`; a key every row shares is stated once in `every_row`. Reads default to
`detail="summary"`; use `"full"` for the one artifact you will quote. A read too large is refused
with `response_too_large` and a `narrow_by` hint: do what it says. In search, `total` counts what
was ranked so far, not what matches: never report it as a count. Assurance answers with
`visibility_limited` cover only what you may see: say so. An id carries its type and a name slug
(`REQ@1700000000.AbCdEf.retry-failed-payments`).

## From the question to the reads

| The question | The reads |
|---|---|
| "Do we have / what is X?" | `artifact_query_search_artifacts(query="single sign-on", limit=5)`: one or two nouns, never a sentence; no hit, a synonym. `include_record_types` or `artifact_type` narrow it. |
| "Why does X exist? What was decided?" | `artifact_query_read_artifact(artifact_id=…, detail="full")`: `referenced_in_documents` are the decisions citing it; read just `section="Decision"` of one. |
| "What is X connected to? What depends on it?" | `artifact_query_find_connections_for(entity_id=…, fields=["source_name", "target_name", "conn_type", "content_snippet"])`. Where X serves or flows to an element, or an element accesses X, that element depends on X. Narrow a busy element by `conn_type`. Each row's `relationship_standing` is `direct` where the ontology holds the relationship directly and `derived` where it follows from a chain of direct ones. |
| "What does X lead to further away?" | `artifact_query_find_neighbors(entity_id=…, traversal="derived", max_hops=2)`; never three hops with `include_potential`. |
| "Are the requirements or goals covered?" | `artifact_query_viewpoint(action="execute", slug="motivation-coverage", parameters={"scope": ["requirement"], "gaps_only": true})`: verdicts are the rows of `trace_table`. |
| "Which X are there? What changed since…?" | `artifact_query_list_artifacts(artifact_type="requirement", status="draft", fields=["name"])`; `group=` for an area; `updated_since="2026-11-01"` with `sort="last_updated"`. |
| "Which element is this file?" | `artifact_query_list_artifacts(source_path="src/payments/")`, then `architecture-for-implementers`. |
| "What does this type mean?" | `artifact_authoring_guidance(filter=["technology-node"])`; `artifact_help` for the catalogue. |
| "Is my save or review through?" | `artifact_query_sync_status`. |
| "Show me the picture." | The GUI address, `<deployment>/diagrams/<id>`; a diagram read names what it draws. |

**A role's own question.** `artifact_query_viewpoint(action="list", stakeholder="Operational Managers")`
lists the viewpoints written for that role, with their concerns; `action="read"` one before
executing it. Execute with an anchor where it takes one (nearest rows come first) and with
`fields`; an unanchored ArchiMate viewpoint selects hundreds of elements and answers the first
few, so prefer the reads above for a specific question.

## Answering

Element names, not ids; no type names unless asked; a decision's status as it stands. Say what the
model does not hold instead of filling the gap. Say when an answer was cut short. Give a person
the GUI address (`<deployment>/entities/<id>`). A worked answer is in
`references/example-coverage-answer.md`.

An answer that names `arch-repair upgrade --commit` means the repository is in an older format than
the product reads. The upgrade is a command the operator runs on the deployment, with the backend
stopped; no tool runs it. Tell the person, and after it ask them to read the upgrade's report: it
names each step applied, and a diagram a step leaves to be redrawn. Such a diagram is drawn again by
editing it with `manual_layout` false (`artifact_edit_diagram`), which gives up its hand-written body:
ask the person before doing it.

## Over REST

The same reads are on REST (`GET /api/search?q=…`, `GET /api/entities?source_path=…`,
`GET /api/entities/{id}`, `GET /api/connections?entity_id=…`, `POST /api/viewpoints/execute`),
with `Authorization: Bearer …`. Names differ from MCP; a key a route does not declare is refused
with a 422 `validation_error` that lists the keys it accepts, so correct the request from it. To
walk a whole listing to a file: `scripts/walk_pages.py --help`.

## Where other work goes

Planning an item, weighing options, stressing a proposal or recording a decision:
`architecture-decisions`. Writing the model: `architecture-modelling`. Modelling an existing system
from its code, infrastructure or documents: `reverse-architecture`. Changing code against the
model: `architecture-for-implementers`. Safety, incidents, risk, compliance and assurance cases:
`assurance`; SBOMs, CVEs and VEX: `security-signals`.

**How a change reaches the model or the enterprise**, what "released" or "archived" means for each
kind of artifact, and what a reader without a write role can do: `references/change-routes.md`.
Explain it from there when asked; the changes themselves belong to the skills above.
