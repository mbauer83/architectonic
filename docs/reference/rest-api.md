# REST API

The backend serves a live, self-describing REST API. The interactive docs and the machine
contract are always available from a running backend:

- **`/docs`** — interactive Swagger UI (try requests, see schemas).
- **`/redoc`** — reference-style rendering of the same spec.
- **`/openapi.json`** — the OpenAPI 3 document, for generating clients or contract checks.

## Fidelity guarantee (modeling & querying surface)

The modeling and querying operations — entities, connections, diagrams, viewpoints,
documents, groups, and the taxonomy/guidance reads — are documented to a fixed standard,
enforced by a contract test (`tests/tools/test_openapi_modeling_query_contract.py`) so it
cannot silently regress:

- every operation carries a **tag** (grouping it by concept in `/docs`) and a **summary**;
- every operation documents its **200 response body** with a schema derived from a typed
  response model — never a bare untyped `200`;
- **write** operations declare the error contract they can return: `400` (validation),
  `403` (forbidden), `409` (conflict), `413` (request body larger than the operation reads),
  `423` (write-gate retryable), plus FastAPI's automatic `422` for request-body validation;
- **id-lookup reads** declare `404`.

Response schemas come from the handlers' **typed response models**, not hand-written JSON —
the type is the contract, and FastAPI generates the schema from it. Models declare the
fields worth documenting and allow additional properties, so a response is documented
without its payload ever being filtered.

## Request size

Every operation reads a bounded request body: 2 MB for an icon upload, 16 MB for any other. A larger
body is refused before it is read, with `413 request_too_large`, whose details carry
`max_body_bytes`. A body sent in chunks, without a declared length, is counted as it arrives.

## Response size

Every read declares a response class, and each class a budget for the answer's body: 256 KB for one
item, 512 KB for a page at its largest size or for a catalog; an export (an image, a download) is not
budgeted. A collection that grows with the model is paged: `limit` and `cursor`, answered as
`{items, next_cursor, total}`. An answer larger than its budget is refused rather than sent, with
`422 response_too_large`, whose details carry `budget_bytes`, `response_bytes` and `narrow_by` — the
arguments the operation takes that make its answer smaller, such as `limit`. Every budgeted answer
carries its size in the `X-Response-Bytes` header. The MCP tools hold the same contract, with a budget
of 32 KB for most answers counted over both halves of a tool result, and refuse in band with the same
code.

## Request rates

Where accounts are served, each principal may run two heavy operations at once and start 30 in a minute,
and each token or browser session may make 120 writes a minute, up to 300 for one account over all its
tokens and sessions. A heavy operation is one that derives
from the model or the assurance store, which over REST are the operations of the `derived-graph` timeout
class; a write is any operation that changes something. A request over a limit is
refused with `429 rate_limited`, which every limited operation declares. `Retry-After` gives the seconds to
wait; the details carry the limit met and `retry_after_seconds`. The MCP tools refuse in band with the same
code. The limits are set in the [`limits:` settings](configuration.md#limits--request-rates-where-accounts-are-served).

## Icons

The icon library's routes, and the preview an editor asks which icon each instance shows, are listed
in [Icons on diagram elements](../03-modeling/icons.md#through-mcp-rest-and-the-command-line). An
icon's picture, `GET /api/icons/{id}/image`, never changes under its id, so it is served with
`Cache-Control: private, max-age=31536000`.

## Scratchpads

Five operations over one resource, and **the resource is the aggregate** — there is no note route
and no link route. The root enforces the invariants, a partial update cannot be validated without
loading the whole scratchpad anyway, and one shape removes the class of bug where two partial
updates interleave into a state neither writer intended.

| Operation | Route |
|---|---|
| List | `GET /api/scratchpads` — filters: `group`, `status` |
| Read | `GET /api/scratchpads/{artifact_id}` — the whole aggregate |
| Create | `POST /api/scratchpads` — `{name, group, description?, meta-ontology?, seed-areas?}`; the four frames are seeded unless declined |
| Replace | `PUT /api/scratchpads/{artifact_id}` — `{version, group, scratchpad}` |
| Delete | `DELETE /api/scratchpads/{artifact_id}` — plans unless `dry_run=false`, like every write here |

`PUT` carries the **`version` the client read**. A mismatch is a **409** the client resolves by
reloading, never an overwrite: a scratchpad is a document two people may have open. A violated
invariant is a **400** naming the offending id.

The two GETs are deliberately **not** conditional reads. The only validator this surface has is the
model generation, and a scratchpad changes independently of the index — so an ETag keyed on it would
answer `304` to a client whose scratchpad had been saved since, and a stale `304` is invisible.

A response carries three fields the stored file does not: `group` (which collection it sits in),
each note's `area` (derived from the geometry), and each link's `verdict` — what the scratchpad's
meta-ontology says about the drawn relation, one of `unverified · reference · permitted · narrowed ·
refused` with its code, alternatives and whether the reverse is permitted. All three are ignored on
a write: they are the server's to decide, and a verdict in particular is derived from an ontology
that may change under a stored scratchpad, so storing one would record an answer as content.

There is deliberately **no verification endpoint**. The two-tier split — E126 at the level the
ontology keys relationships on, W128/W129 at a level that only narrows them — is a consequence of
the module's declared [classification levels](../05-extensibility/ontology-modules.md#classification-levels),
and deciding it a second time in a client would put it in two places.

## Modification stamps and ordering

Every browsable artifact carries **`last_updated`**, the UTC instant it was last written
(`2026-07-24T09:15:00Z`), on list rows, detail reads, and search hits — entities, diagrams,
documents, and connections alike. It is `null` for an artifact with no stamp: one that lives
inside a diagram rather than in a file of its own, or one from a repository that predates the
field. Lexical order equals chronological order, so a client may sort on the raw string.

Ordering is resolved **server-side, over the whole filtered population, before the page slice** —
otherwise ordering page 1 of 10 would silently mean "the newest of these 50", not "the newest".

| Endpoint | `sort` accepts | `order` | Default |
|---|---|---|---|
| `/api/entities` | `name`, `type` (or `artifact_type`), `status`, `domain`, `last_updated` | `asc` \| `desc` | repository order |
| `/api/assurance/nodes` | `updated_at`, `created_at`, `name`, `node_type` | `asc` \| `desc` | `updated_at` `desc` |

An unrecognised `sort` field is **not an error**: the response falls back to the natural order, so
a bookmarked URL naming a column that no longer exists still returns a usable list. Records
missing the sorted field sort **last in both directions** — "unknown" is not "oldest".
(One exception: `/api/assurance/nodes` sorts blank fields first when ascending.)

Connection-count columns (in/sym/out/total) are deliberately absent from the allow-list: they are
computed after the page slice, so they can only be ordered within a page. The GUI marks that
column's ordering as page-scoped rather than implying it spans the repository.

For assurance nodes, ordering happens in the store **before** the TLP exposure filter runs.
Filtering preserves the relative order of what survives, so ordering can change neither which
nodes a reader sees nor the withheld count.

## Failure-mode endpoints

Two endpoints back the failure-mode matrix. Both are gated like every other assurance route: a
locked store returns the locked response, and exposure filtering runs before anything is assembled,
so a withheld node cannot influence a count or a priority a caller can see.

| Endpoint | Purpose |
|---|---|
| `GET /api/assurance/analyses/{analysis_id}/matrix` | The matrix of one FMEA analysis: candidate elements crossed with the failure guidewords. The analysis is required — a grid spanning two analyses is not a ranking of either. Asked of another method it answers `409 analysis_method_mismatch`. |
| `POST /api/assurance/nodes/{node_id}/factor-assessments` | Append one human judgement of one factor to a failure mode. POST, not PUT: it appends a revision rather than replacing a value. |

`GET` returns one object per candidate element carrying its cells, how many guidewords have been
answered, how many have not, and the element's worst Action Priority. Each cell reports its state
(recorded, not-credible, untouched), its Action Priority, each factor with the basis it came from,
whether an occurrence value is being asked for at all, and the single next action that would advance
it. **Rows are not sorted by priority**, and deliberately: the order is the candidate order — the
elements a control structure names, by element id — so a client can sort as it likes while the
response order stays stable between calls.

The `POST` **appends rather than replaces**. What is being set is *the current judgement*, and the
revision series behind it is how a reader sees that it changed; nothing is overwritten. The node is
the path, and the body requires `factor`, `value`, `justification` and `basis_digest` — the last
naming the picture of the model the judgement was made against, so that when the model moves the
judgement can be recognised as stale and the derived value can take over again. The server records
who made the judgement: the identity it is configured with (`ARCH_GIT_AUTHOR_NAME`,
`ARCH_GIT_AUTHOR_EMAIL`), the same one that authors its commits. A body naming an `author` is refused
with `422`, as is one for a VEX assessment.

Ordinal values do not sort lexically. `major` precedes `minor` alphabetically and follows it by rank,
so any ordering over severity, occurrence, detectability or TLP is by declared rank — see
[Ranked attributes](viewpoints-schema.md#ranked-attributes-x-scale-ordinal). There is no server-side
`sort` parameter on either endpoint.

## Deferred (second pass)

The assurance/security, promotion, sync, admin, and events endpoints are documented to
FastAPI's defaults today; giving them the same fidelity is a planned follow-up.
Generating a typed client SDK from the now-faithful spec is possible once that lands.

---

*See also: [CLI & backend](cli-and-backend.md) · [Configuration](configuration.md)*
