# Interfaces & MCP

Three surfaces sit over one artifact store: an **MCP server** for AI agents, a **REST API**
for programmatic access, and a **browser GUI** for people. The GUI is built on the REST API,
so anything a human can do in the browser can be automated through REST or MCP.

The principle behind this is deliberate: *architecture work is reachable through both human
and agent interfaces*, without claiming identical depth on every feature. Agent access is
designed in from the start — typed tools with built-in schema validation and verification, an
authoring surface an agent can write to safely — rather than an export or read-only API
bolted onto a human-first tool.

&nbsp;

## MCP tool surface

The MCP interface is split into two servers so an agent can be constrained by capability.
Configure them in `.mcp.json` — see [Installation §5](../02-installation.md#5-configure-mcp-access-for-ai-agents).

Each server is a thin stdio bridge to the backend **serving its own workspace**. The workspace is
the directory the client starts the bridge in — which `.mcp.json` makes the project directory — or,
for clients that cannot set one, `--workspace DIR` / `ARCH_MCP_WORKSPACE`. The bridge starts that
workspace's backend if none is running and attaches to it only if it reports serving that
workspace's engagement repository; otherwise it exits with the reason. When several bridges start at
once, one starts the backend and the others wait for it and use it. This matters when more than
one workspace runs on the machine: without the check, a bridge finding the default port occupied
attaches to whichever backend answers, and every tool call lands in a *different* model while
looking entirely normal. See
[Several workspaces on one machine](../reference/configuration.md#several-workspaces-on-one-machine).

### `arch-repo-read` (query, navigate, verify)

<!-- mcp-tools:begin arch-read -->
| Tool | Access | Purpose |
|---|---|---|
| `analysis_incidence` | Read-only | A stress analysis's design stressors with the elements each hits (and those it names that the naive does not hold), its end states, adaptations, incidence rows, and how often each pair of elements is hit together. |
| `analysis_perspectives` | Read-only | The perspectives offered for writing stressors (PESTLE, five forces, business model canvas, organisation, inward — the parts as each other's environment — and any the repository adds in .arch-repo/stress-perspectives.json), each with an id, its kind and a guiding question. |
| `analysis_progress` | Read-only | What is unfinished in a stress analysis (stressors not walked, without end state, end states without required behaviour or adaptation, hits without a note) and coverage hints: design stressors by kind, the perspectives (analysis_perspectives) none is written from, and scoped elements no stressor hits. |
| `analysis_residuality` | Read-only | A candidate's residuality in every stress analysis that judged it or integrated it: per analysis, its verdict counts beside the naive's, and R = (Y − X) / n once both are judged on every usable test stressor. |
| `analysis_test_set` | Read-only | A stress analysis's test set, a page of stressors at a time: each row is a test stressor with the verdicts on it. |
| `artifact_aibom_coverage` | Read-only | Per-AI-component AIBOM coverage over the architecture model: blocking gaps (missing required attributes, missing dataset linkage, missing governance edge) vs advisory gaps (missing recommended attributes), plus repo-wide derivation roles that no connection type is bound to. |
| `artifact_aibom_export` | Read-only | Emit a CycloneDX 1.6 ML-BOM DERIVED from the architecture model: every entity carrying an AI specialization (ai-model, ai-agent, ai-inference-service, ai-dataset, ai-prompt-asset, ai-vector-store, ai-runtime, ai-tool-interface) becomes a component, with its authored model card, dataset/governance links resolved from connections, and a dependency graph between AI components. |
| `artifact_authoring_guidance` | Read-only | Return authoring guidance before creating entities or diagrams. |
| `artifact_diagram_scaffold` | Read-only | Generate a ready-to-edit @startuml…@enduml scaffold from a list of entity IDs. |
| `artifact_help` | Read-only | Return the full catalog of artifact types, entity types (by domain), connection types (by language), diagram types (with accepted domains), and the entity types a diagram's or viewpoint's stakeholders / concerns may reference. |
| `artifact_list_change_notices` | Read-only | List the rejections of this engagement's proposed work it is still shown: one notice per rejection a reviewer of the enterprise repository made, with who decided, when, the reason, and each artifact named (rejected_as 'change' for a recorded change, 'promotion' for a promoted artifact). |
| `artifact_list_changes` | Read-only | List the local changes this repository is holding: edits to artifacts promoted to the enterprise repository, which cannot be written here and are recorded as local changes instead. |
| `artifact_list_reviews` | Read-only | List the reviews of the enterprise repository with anything left to decide: each working branch an engagement published, as last fetched, oldest submission first, with who proposed it, how many of its changes stand where (open, moved_upstream, accepted, rejected, upstream), and per change what main says beside what the branch would make it say. |
| `artifact_query_caller_access` | Read-only | Read who this MCP call acts as, the engagement it addresses, the engagements it can read, its direct and group role assignments, and its effective read and write permissions. |
| `artifact_query_datatype_types` | Read-only | List available attribute types for datatype diagrams. |
| `artifact_query_diagram_layout` | Read-only | What arranging a diagram needs, as it is drawn now, one page at a time. |
| `artifact_query_document_tables` | Read-only | Read the rows of the typed tables a document's type declares. |
| `artifact_query_find_connections_for` | Read-only | Find connection records that touch a given entity_id, one page at a time, by artifact_id. |
| `artifact_query_find_neighbors` | Read-only | Graph traversal: return direct or derived neighbors within max_hops. |
| `artifact_query_icons` | Read-only | List the icons of the library a diagram may show. |
| `artifact_query_list_artifacts` | Read-only | List artifacts (metadata-only) with AND-semantics filters, one page at a time, by artifact_id unless sort names a field. |
| `artifact_query_read_artifact` | Read-only | Read one artifact by artifact_id. |
| `artifact_query_search_artifacts` | Read-only | Search artifacts and candidate architectures by text query. |
| `artifact_query_stats` | Read-only | Return model statistics: total entity/connection/diagram counts and breakdowns by domain, connection type, and group. |
| `artifact_query_sync_status` | Read-only | Read sync status for the addressed engagement and its enterprise baseline. |
| `artifact_query_viewpoint` | Read-only | List or read viewpoint definitions, or execute a viewpoint with optional fields and shared row values. |
| `artifact_query_witness_chain` | Read-only | The witness chain of one derived connection from a viewpoint execution, as an ordered source-to-target walk of the modelled connections it rests on: each step's connection_id, connection_type, source, target, hop_index and direction (forward, or reverse where the walk runs against the authored order). |
| `artifact_read_review` | Read-only | Read one review of the enterprise repository by its review_id (the branch name without `arch/work-`). |
| `artifact_verify` | Read-only | Verify one file or all model files. |
| `candidate_check` | Read-only | Check drafts or offered candidates for integration conflicts: every claim two of them (or the candidates they stack on) make on the same thing, with the operations of each party. |
| `candidate_compare` | Read-only | Compare a candidate, composed with every candidate it stacks on, against a base: the composed view of the scoped entities and connections, the differences field by field, and each operation's standing. |
| `candidate_list` | Read-only | List candidate architectures: id, name, description (its core idea in a sentence or two), state, parent, scope, diagram, how many operations each records, and `outside_reach`: how many of its items you may not see, which are left out. |
| `candidate_read` | Read-only | Read one candidate architecture: its `record` (the header: name, description, rationale and the rest), the operations it records as a page under `items`, in the order it records them, each with the base it was written against, and its `version`, which every edit of it states as `based_on`. |
| `candidate_standing` | Read-only | How each of a candidate's own operations stands against the model as it is now: `applies`, `already-there` (skipped by an apply), `drifted` (what it replaces changed since it was written; candidate_rebase writes it again) or `conflicting` (nothing to apply to; the reason says what), each with a sentence saying what to do. |
| `scratchpad_list` | Read-only | List scratchpads with their metadata — id, name, status, version, collection and note count, never the notes themselves. |
| `scratchpad_read` | Read-only | Read one scratchpad whole: its areas (the labelled frames), notes, links, groups and the layout block holding every coordinate. |
<!-- mcp-tools:end arch-read -->

### `arch-repo-write` (author, edit, promote)

<!-- mcp-tools:begin arch-write -->
| Capability | Tool | Access | Purpose |
|---|---|---|---|
| Entities | `artifact_create_entity` | Write | Create a model entity file. |
| Entities | `artifact_edit_entity` | Destructive | Edit an existing entity. |
| Entities | `artifact_delete_entity` | Destructive | Delete a single entity (and its own .outgoing.md file, if any). |
| Connections | `artifact_add_connection` | Write | Add a connection to an entity's .outgoing.md file. |
| Connections | `artifact_edit_connection` | Destructive | Edit or remove a connection in an .outgoing.md file. |
| Connections | `artifact_edit_connection_associations` | Destructive | Add or remove second-order association entity IDs from a connection. |
| Diagrams | `artifact_create_diagram` | Write | Create a diagram. |
| Diagrams | `artifact_edit_diagram` | Destructive | Edit an existing diagram. |
| Diagrams | `artifact_replace_diagram` | Destructive | Save a diagram whole, with its layout and any model edits, in one write. |
| Diagrams | `artifact_patch_diagram` | Destructive | Change part of a diagram and leave the rest as stored. |
| Diagrams | `artifact_arrange_diagram` | Destructive | Change a diagram's layout or groupings: exactly one of `patch` or `intents`. |
| Diagrams | `artifact_delete_diagram` | Destructive | Delete a single diagram, including its rendered PNG/SVG output. |
| Diagrams | `artifact_create_matrix` | Destructive | Create a markdown connection-matrix diagram. |
| Viewpoints | `artifact_viewpoint` | Destructive | Create/edit/delete a ViewpointDefinition in the engagement repo's own catalog — the same validate/persist path a GUI builder's save flow uses. |
| Documents | `artifact_create_document` | Write | Create a new architecture document (e.g. ADR, RFC). |
| Documents | `artifact_edit_document` | Destructive | Edit an existing architecture document's frontmatter or body. |
| Documents | `artifact_edit_document_table` | Destructive | Add, change and remove rows of one typed table a document's type declares, leaving every other line of the document as it is. |
| Documents | `artifact_delete_document` | Destructive | Delete a single architecture document. |
| Icons | `artifact_create_icon` | Write | Add an icon to the repository's shared library, for diagrams to show on their elements. |
| Icons | `artifact_edit_icon` | Write | Change what a library icon says about itself: its name, attribution, the types and specializations it applies to, its default style, its tags, or its status. |
| Icons | `artifact_replace_icon` | Destructive | Re-point every diagram showing a library icon at another icon, then delete the first, in one transaction. |
| Icons | `artifact_share_icon` | Write | Move an icon a diagram holds for itself (diagram_entities.icons, named local:<icon_key>) into this repository's library, and have the diagram name the library icon instead. |
| Icons | `artifact_delete_icon` | Destructive | Delete an icon from this repository's library. |
| Scratchpads | `scratchpad_create` | Write | Create a scratchpad. |
| Scratchpads | `scratchpad_edit` | Destructive | Change a scratchpad by saying what changed, instead of sending the whole document back. |
| Scratchpads | `scratchpad_replace` | Destructive | Replace a scratchpad whole. |
| Scratchpads | `scratchpad_lift` | Write | Lift a selection of notes — and the links among them — into ordinary model content, through the same verified write path as any other authoring. |
| Scratchpads | `scratchpad_delete` | Destructive | Delete a scratchpad and everything on it. |
| Candidate architectures | `candidate_create` | Write | Create a candidate architecture. |
| Candidate architectures | `candidate_record` | Destructive | Record edits among a draft candidate's operations, in order, as one write; the server reads each edit's base from what the candidate stacks on, so no base is stated. |
| Candidate architectures | `candidate_edit` | Destructive | Change header fields of a candidate: name, description, rationale, parent, scope, answers, satisfies, and state — draft <-> candidate, either -> rejected or superseded; integrated only by candidate_apply; terminal states never change. |
| Candidate architectures | `candidate_rebase` | Destructive | Write a draft candidate's drifted operations again against the model as it is now, keeping the value each asks for: applying it then overwrites deliberately what the model came to say. |
| Candidate architectures | `candidate_apply` | Destructive | Write a draft or offered candidate's operations onto the model in one transaction, all or none, and mark it integrated. |
| Candidate architectures | `candidate_apply_as_target_state` | Write | Write a draft or offered candidate into the model as a target state beside the baseline, in one transaction: each element it adds as a draft, each element it changes as a "‹name› (target)" copy of the same type with the candidate's values, its relations and an association tracing it to the original, and a Baseline and a Target plateau aggregating originals and replacements with a «gap» assessment associated with both. |
| Candidate architectures | `candidate_move_into_baseline` | Destructive | Move a candidate's target state into the baseline as one generated operation list: its own operations applied to the originals, relations drawn to a copy moved to its original, the copies, plateaus and gap removed with their relations, and the added elements set active. |
| Candidate architectures | `candidate_withdraw_target_state` | Destructive | Withdraw a candidate's target state instead of moving it into the baseline: the "(target)" copies with their relations and traces, the elements it added, the plateaus and the gap are removed as one generated operation list, and the candidate is a draft again (apply it, re-apply it as a target state, reject or delete it). |
| Candidate architectures | `candidate_save_diagram` | Write | Save as diagram: for a candidate drawn on no stored diagram (its stack names none, so it is drawn as a view generated from its scope), write that view as a new diagram — the model's entities in the scope and the relations among them, through the diagram create — and draw the candidate on it. |
| Candidate architectures | `candidate_integrate` | Write | Integrate two or more drafts or offered candidates that stack on the same one into a new draft holding every operation of each, converging ones once. |
| Candidate architectures | `candidate_delete` | Destructive | Delete a candidate nothing refers to. |
| Stress analysis | `analysis_start` | Write | Start a stress analysis: its naive candidate and the stress-analysis document naming it, both or neither. |
| Stress analysis | `analysis_hold_out_test_set` | Destructive | Move a third of a stress analysis's design stressors into its test set, drawn at random from seed. |
| Bulk | `artifact_bulk_write` | Destructive | Change the model, the documents about it and the diagrams that draw it in one transaction: every item is staged, the repository is verified as a whole, and all of them are written or none. |
| Bulk | `artifact_bulk_delete` | Destructive | Batch destructive operations with dependency-aware planning and final repository verification. |
| Grouping | `artifact_group` | Destructive | Manage artifact group containers across all three grouping axes. |
| Promotion & sync | `artifact_promote_to_enterprise` | Destructive | Promote an explicit selection of entities, documents, and diagrams from the engagement repo to the enterprise repo (entity_ids, document_ids, diagram_ids; entity_id names the selection root). |
| Promotion & sync | `artifact_save_changes` | Write | Commit all accumulated architecture changes. |
| Promotion & sync | `artifact_submit_for_review` | Write | Push the enterprise working branch to the remote for team review. |
| Promotion & sync | `artifact_withdraw_changes` | Destructive | Permanently discard all pending enterprise changes (requires confirm=True). |
| Local changes | `artifact_rebase_change` | Write | Bring a local change onto the enterprise artifact as it stands now, naming it by its own artifact_id (from artifact_list_changes). |
| Local changes | `artifact_submit_changes` | Write | Submit local changes for review upstream, naming them by their own artifact_ids (from artifact_list_changes) in the order they are to be replayed. |
| Local changes | `artifact_discard_change` | Destructive | Take back a local change, naming it by its own artifact_id (from artifact_list_changes) — an artifact may carry more than one. |
| Local changes | `artifact_clear_change_notice` | Write | Dismiss a notice of a rejection for this engagement (not only for the caller), answering it as it was. |
| Local changes | `artifact_take_back_promotions` | Destructive | Take the rejected promotions a notice names back into this engagement, all of them in one act; the notice may be shown, dismissed or expired. |
| Local changes | `artifact_cleanup_broken_references` | Destructive | Find and remove broken global-artifact references in the engagement: references to an enterprise entity, document or diagram the enterprise no longer holds, read as the verifier reads them. |
| Enterprise review | `artifact_accept_changes` | Write | Accept changes of an enterprise review into the enterprise repository's main: one new commit, verified as every enterprise save is, pushed without force, and recorded as a decision. |
| Enterprise review | `artifact_reject_changes` | Write | Reject everything left open on an enterprise review, with a reason the proposing engagement is shown. |
| Guidance & ops | `artifact_authoring_guidance` | Read-only | Return authoring guidance before creating entities or diagrams. |
| Guidance & ops | `artifact_help` | Read-only | Return the full catalog of artifact types, entity types (by domain), connection types (by language), diagram types (with accepted domains), and the entity types a diagram's or viewpoint's stakeholders / concerns may reference. |
| Guidance & ops | `artifact_get_operation` | Read-only | Return the latest recorded status, phase, timestamps, error, and final result for a prior bulk operation by operation_id. |
| Guidance & ops | `artifact_admin_reindex` | Destructive | Rebuild the artifact index from disk. |
<!-- mcp-tools:end arch-write -->

The tool count is kept small with clear descriptions on purpose — fewer, well-described
tools let an agent pick correctly. Every write to the model validates against the verifier,
supports a dry-run preview, and returns structured error codes with locations on failure. A
candidate architecture's own record is versioned instead: each edit of it states the version it was
made over (see [Candidate architectures](candidate-architectures.md)). Structured
output is returned as YAML for token efficiency. The tables above are generated from the
registered MCP servers by `uv run tools/docs/generate_mcp_docs.py`.

Every mutation — MCP tool or REST route — executes through one authorized path: a closed
per-intent policy checked against a fresh authority snapshot, then the shared single-writer
queue and workspace write gate. Standard authoring tools are **engagement-only in every
mode** and accept only the configured active engagement root (an explicit `repo_root`
pointing at the enterprise repository — or a child, relative, or symlinked spelling of it —
is rejected with an error naming the admin surface). Promotion, enterprise save, submit, and
discard are the only enterprise writes outside admin mode; `--read-only` denies every
architecture-repository mutation on every interface. Save commits run the artifact verifier
over the whole working tree (it may contain manual edits); only content-neutral git
operations — Submit's push of already-committed work and Discard's branch cleanup — are
exempt.

Every location a client names stays inside the configured repositories, on reads and writes
alike. A `repo_root` must be the engagement or the enterprise repository the backend serves, and
an `enterprise_root` the enterprise one; the `path` given to `artifact_verify` must lie inside one
of them. A collection's slug (`group`, `new_slug`) must be a single name. Symlinks and `..` are
followed before the comparison. A refused call names the configured repositories and nothing
about the location it asked for. REST takes no repository roots, and its slug and file-name
parameters follow the same rule.

> The optional **assurance** MCP servers (`arch-assurance-read` / `arch-assurance-write`)
> are documented separately under [Assurance MCP tools](../04-assurance/mcp-tools.md).

&nbsp;

## Inspecting the live tool surface

To browse the running MCP surface with the MCP Inspector over stdio:

```bash
tmp_cfg="$(mktemp)"
cat >"$tmp_cfg" <<JSON
{
  "mcpServers": {
    "default-server": {
      "type": "stdio",
      "command": "uv",
      "args": ["--directory", "$(pwd)", "run", "arch-mcp-stdio-read"]
    }
  }
}
JSON
npx -y @modelcontextprotocol/inspector@latest --config "$tmp_cfg" --server default-server
```

Swap `arch-mcp-stdio-read` for `arch-mcp-stdio-write` to inspect the write server. The
explicit `stdio` config avoids stale persisted transport state in the Inspector UI.

&nbsp;

## REST API

`arch-backend` exposes the same capability set at `http://localhost:<backend-port>/api/`.
Because the GUI is built on it, the REST surface covers querying, authoring, verification,
promotion, grouping, and the save/submit/review sync lifecycle. A Server-Sent Events stream
at `GET /api/events` carries sync progress and write-lock state. It names a repository by its
tier (`engagement` or `enterprise`), and text it carries, such as a failed pull's error, quotes no
location on the server's disk.

&nbsp;

## Browser GUI

`arch-backend` serves the Vue SPA at `/`. It covers:

- **Overview** — engagement vs. enterprise summary, domain and connection-type breakdowns
- **Exploration** — entity / diagram / document catalogs with filtering, search, treemap,
  and graph navigation
- **Authoring** — schema-aware entity / diagram / document creation and editing with live
  preview
- **Verification** — real-time validation feedback and promotion conflict detection
- **Promotion** — explicit entity/connection curation with conflict-resolution strategies

---

*Back to [Architecture Modeling](index.md) · Next section: [Assurance →](../04-assurance/index.md)*
