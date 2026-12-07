---
name: architectonic-orient
description: >
  Look things up in an Architectonic architecture repository and explain them in the asker's own
  terms: what an element, decision or diagram is and why it exists, what depends on it, whether
  requirements are met, what changed, which engagement you are in and what you may do there. Use
  for any question about this system's architecture when the Architectonic MCP tools or REST API
  are connected. Reading only; not for general architecture advice, and not for editing.
---

# Finding and understanding what an Architectonic repository holds

The repository is a graph: typed **entities** joined by typed **connections**, plus **diagrams**
that draw parts of it and **documents** (decisions, specifications) that cite it. It lives in an
**engagement** (a project's repository) above a shared **enterprise** baseline; reads cover both
unless `repo_scope` says otherwise.

## Where you are

- Four MCP mounts: `/mcp/read`, `/mcp/write`, `/mcp/assurance-read`, `/mcp/assurance-write`. Your
  tool list holds only what your token may call. No `artifact_create_entity` in it: you are a
  reader. No assurance tool in it: no clearance, or no assurance store.
- The engagement is part of the address: `/e/<name>/…` on MCP, REST and the GUI alike. Where a
  deployment serves several engagements, an address without it reaches none.
- Start with `artifact_query_stats` to confirm which repository answers.
- Who you are and what you may do: there is no MCP read for it. Over REST, `GET /api/access/me`;
  in the GUI, the account menu.
- **"Not found" can mean "not yours to see".** Content outside the spaces a role covers, and
  assurance records above a clearance, are answered as not existing. You cannot tell which; say so
  rather than claiming the thing does not exist.

## The reading contract

Lists answer `{items, next_cursor, total}`, 50 rows a page (search: 10). For more, pass
`next_cursor` back as `cursor`; stop when it is null or absent. Ask only for the row keys you need with
`fields`; a key every row shares is stated once in `every_row`. Reads default to
`detail="summary"`; use `"full"` for the one artifact you will quote. A read too large for one
answer is refused with `response_too_large` and a `narrow_by` hint: do what it says rather than
retrying. In search, `total` counts what was ranked so far, not what matches: never report it as a
count. Assurance answers with `visibility_limited` cover only what you may see: say so. An id
carries its type prefix and a name slug (`REQ@1700000000.AbCdEf.retry-failed-payments`), so you can
often skip a read just to learn what an id is.

## From the question to the reads

| The question | The reads |
|---|---|
| "Do we have / what is X?" | `artifact_query_search_artifacts(query="single sign-on", limit=5)` with one or two nouns, never a sentence; no hit, try a synonym. Results interleave entities, diagrams and documents, each ranked within its kind. |
| "Why does X exist? What was decided?" | `artifact_query_read_artifact(artifact_id=…, detail="full")`: its `referenced_in_documents` lists the decisions that cite it. Read only the section you need with `section="Decision"`. Then what it realises: its outbound `archimate-realization` relations. |
| "What is X connected to? What depends on it?" | `artifact_query_find_connections_for(entity_id=…, fields=["source_name", "target_name", "conn_type", "content_snippet"])`: every direct relation, with its description as the reason. Direction carries the meaning: where X serves or flows to another element, that element depends on X; where an element accesses X, it depends on X. On a heavily connected element, narrow by `conn_type` (`archimate-serving` first). |
| "What does X lead to further away?" | `artifact_query_find_neighbors(entity_id=…, traversal="derived", max_hops=2)`: the relations reached through other elements (the outcome a requirement it realises serves, say), each with its path. Direct relations are not repeated there. Never three hops with `include_potential`: the answer is mostly noise. |
| "Are the requirements or goals covered?" | `artifact_query_viewpoint(action="execute", slug="motivation-coverage", parameters={"scope": ["requirement"], "gaps_only": true})`: the verdicts are the rows of `trace_table`, not the `entities` list. `group=` in `parameters` narrows it to an area. For one requirement, its inbound `archimate-realization` connections. |
| "Which X are there? What is drafted? What is in this area?" | `artifact_query_list_artifacts(artifact_type="requirement", status="draft", fields=["name", "status"])`, or `group=` for an area. Decisions of an area: `include_record_types=["documents"]` with `group=`. |
| "What changed since…?" | `artifact_query_list_artifacts(updated_since="2026-11-01", sort="last_updated", order="desc")`. It lists what was written, not what the change was. |
| "Which element is this file?" | `artifact_query_list_artifacts(source_path="src/payments/")`; then use `architecture-for-implementers`. |
| "Show me the picture." | Hand over the GUI address of the diagram, `<deployment>/diagrams/<id>`. To describe one, read it: it names the entities and connections it draws. |
| "What does this type mean?" | `artifact_help` and `artifact_authoring_guidance(filter=["technology-node"])`, served on the write mount; over REST, `GET /api/authoring-guidance?entity_type=technology-node`. On a read-only token without either, say so and point to the GUI. |

Viewpoints are saved queries: `action="list"`, then `action="read"` on a candidate, then execute.
Many shipped ones are scopes for drawing a kind of diagram, and select hundreds of elements; an
execution answers the first 10 entities and says `truncated`. Do not answer a question from an
unanchored one; prefer the reads above.

## Answering

Answer in the asker's words: element names, not ids; no type names unless asked; a decision's
status as it stands (`accepted`, `draft`). Say what the model does not hold instead of filling the
gap from general knowledge. When an answer was cut short, say so. Give a person the GUI address
(`<deployment>/entities/<id>`) to look for themselves.

A worked answer, the calls and what was said, is in `references/example-coverage-answer.md`.

## Over REST, and in scripts

The same reads are served over REST (`GET /api/search?q=…`, `GET /api/entities?source_path=…`,
`GET /api/entities/{id}`, `GET /api/entities/{id}/neighbors`, `GET /api/connections?entity_id=…`,
`POST /api/viewpoints/execute`), with a token as `Authorization: Bearer …`. Argument names differ
from MCP, and a query key a route does not know may be ignored rather than refused: take the names
from the deployment's `/openapi.json`, not from the MCP tool. To walk a whole listing to a file,
run `scripts/walk_pages.py --help`.

## Where other work goes

- Changing code against the model: `architecture-for-implementers`.
- Writing the model (entities, relations, diagrams, documents, sketches): `architecture-modelling`.
- Infrastructure as code into the model: `reverse-architecture`.
- Safety, incidents, risk and compliance, security signals: the assurance skills
  (`stpa-analysis`, `cast-investigation`, `grc-management`, `assurance-case`).
- Lifecycle words: the product's statuses are per kind. "Released" reads as `active` for an
  element and `accepted` for a decision; "archived" as `deprecated` or `superseded`; a proposed
  edit to enterprise content is a change in `draft` or `submitted`.
