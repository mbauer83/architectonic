# Configuration Reference

Two files configure a workspace: `arch-workspace.yaml` declares the repositories;
`config/settings.yaml` configures the backend. Per-repository schemata live in each repo's
`.arch-repo/` directory.

&nbsp;

## `arch-workspace.yaml` — repositories

Single active engagement:

```yaml
engagement:
  local: engagements/ENG-ARCH-REPO/architecture-repository
  # or git: { url: "https://...", branch: main, path: .arch/repos/engagement }

enterprise:
  local: enterprise-repository
  # or git: { url: "https://...", branch: main, path: .arch/repos/enterprise }
```

Multiple engagements with an active selector:

```yaml
engagements:
  active: ENG-ARCH-REPO
  available:
    ENG-ARCH-REPO:
      local: engagements/ENG-ARCH-REPO/architecture-repository
    CLIENT-B:
      git: { url: "git@github.com:your-org/client-b-architecture.git", branch: main, path: ../client-b-architecture }

enterprise:
  local: enterprise-repository
```

`arch-init` resolves this file and writes absolute paths to `.arch/init-state.yaml`, which all
tooling reads on startup. `arch-switch-engagement <name>` updates the active entry and
restarts a running backend. See [CLI & Backend](cli-and-backend.md).

&nbsp;

## Several workspaces on one machine

Nothing needs configuring to run more than one workspace at a time — a second one takes its own
port and its own clients reach it. What makes that work is that **a backend is identified by the
repositories it serves, not by the port it is on**. Every client (the MCP bridges, `arch-backend
--status`/`--stop`, `arch-write-cli`, the upgrade guard) asks the backend it finds
`GET /api/backend-identity` and uses it only if it serves this workspace's engagement repository.

Where a workspace's backend ends up:

| Situation | What happens |
| --- | --- |
| The preferred port is free | The backend serves there — the usual `http://127.0.0.1:8000` |
| Another workspace's backend holds it | This workspace starts on a port derived from its own repository paths (8100–8499), logs why, and prints the address |
| A non-backend process holds it | The same relocation |
| The port was **stated** — `--port`, `ARCH_BACKEND_PORT`, or `backend.port` in `arch-workspace.yaml` | No relocation: the command fails and names the occupant. A stated port is obeyed or refused, never moved under you |
| Its own backend is already up (on any of those ports) | Reused, never started twice |

Consequences worth knowing:

- **`--status` and `--stop` stay inside their workspace.** A neighbour's backend on the port this
  workspace would use is reported as `port 8000 is serving another workspace (…)` and is never
  signalled.
- **To pin an address**, set `backend.port` in that workspace's `arch-workspace.yaml`. That is also
  what makes a bookmarked GUI URL stable regardless of start order.
- **`arch-write-cli` refuses** to send a write to a backend that does not serve the `--repo-root` it
  was given, even if one answers on the recorded port.
- **`arch-assurance status` / `unlock` / `lock` address this workspace's backend only.** `unlock`
  authorizes the running process to open the confidential store, so reaching a neighbour's backend
  would mean one workspace's ceremony granting access in another. When no backend is running for this
  workspace, the activation gate is still set and the next start applies it. The backend accepts
  that authorization, and its revocation, only from the machine it runs on and only as the command
  sends it, so neither a remote client nor a web page can unlock the store. Run `unlock` on the
  backend's host (`docker compose exec app arch-assurance unlock` for the container).
- **MCP clients**: each workspace's `.mcp.json` starts the bridges in that workspace's directory, so
  the working directory names the workspace. Where a client cannot set one, pass
  `--workspace DIR` or set `ARCH_MCP_WORKSPACE`. A bridge that cannot reach a backend for its own
  workspace exits with that reason rather than attaching to another one — see
  [Interfaces & MCP](../03-modeling/interfaces-and-mcp.md).
- **`ARCH_MCP_BACKEND_URL`** still wins outright, and is not identity-checked: a container reports
  the paths it sees inside itself, which never match a host workspace. Naming a URL is the decision.

&nbsp;

## `config/settings.yaml` — backend

A section or a setting that is not listed here is refused when the backend starts, and by every command
that reads the settings. The message names it and the setting it most resembles. A misspelt setting is
never read as its default.

```yaml
backend:
  port: 8000                  # preferred TCP port (default 8000). The shipped default, so a
                              # second workspace on the machine may take a derived port
                              # instead — state it in arch-workspace.yaml to pin it. See
                              # "Several workspaces on one machine" above
  log_path: .arch/backend.log # where a DETACHED backend writes. A path under `.arch/` is in
                              # the backend's state directory, beside its pid file (and moves
                              # with ARCH_BACKEND_STATE_DIR); another relative path is
                              # workspace-relative. A foreground run (the container's, and any
                              # plain `arch-backend`) logs to stdout/stderr instead
  min_log_level: INFO         # DEBUG | INFO | WARNING | ERROR | CRITICAL
  log_max_bytes: 16777216     # rotate the log once it passes this size (16 MiB). Only a
                              # backend whose own stdout IS the log rotates it, so a
                              # foreground run on a terminal is never affected
  log_generations: 3          # how many rotated logs to keep, as backend.log.1 … .3.
                              # With the size above, the log costs at most 64 MiB
  slow_request_warning_s: 5   # log a warning for any request still running after this
  request_thread_dump_s: 20   # dump every thread's stack for a request still running
                              # after this — the diagnostic for a stuck request, so keep
                              # it well above the warning threshold
  allow_remote_without_auth: false  # permit a non-loopback --host. The backend has no
                              # authentication, so set this only where a VPN, firewall
                              # or authenticating proxy guards the address. The flag
                              # --allow-remote-without-auth does the same for one run

diagrams:
  archimate_type_markers: icons   # icons | labels: how an ArchiMate view marks
                                  # an element's type unless the view chooses
  sprite_scale: 1.5
  render_dpi: 150
  plantuml_limit_size: 16384
```

PlantUML runs as one long-lived Java process per output kind (SVG, PNG, and the syntax check), started on the
first render and reused, so a render costs tens to a few hundred milliseconds instead of a Java start. Each
process holds a few hundred MB while it lives and stops after 300 seconds without a render;
`ARCH_PLANTUML_IDLE_SECONDS` sets another idle time, which a memory-limited container may want lower. The
backend stops them when it shuts down.

A process sizes its heap from the machine's memory unless `ARCH_PLANTUML_MAX_HEAP` sets a ceiling, in the
form Java writes a size (`512m`, `1g`); a value in any other form is ignored with a warning in the log. With
a ceiling, a diagram whose picture needs more heap is reported as not drawn, so a ceiling suits a host
whose memory is shared, such as a container. The container image sets both variables
([Docker Compose: resource limits](docker-compose.md#resource-limits)).

```yaml

repo_init:
  default_branch: main
  commit_author_name: arch-switch-engagement
  commit_author_email: arch-switch-engagement@local.invalid
  engagement:
    # optional per-repo-kind overrides used by arch-switch-engagement --create
    default_branch: main
    commit_author_name: Architecture Bot
    commit_author_email: architecture-bot@example.com

storage:
  read_model:
    semantic_search: false      # also retrieve by meaning, not only by term. Off unless set
                                # to literal true. Needs a model asset acquired once with
                                # `uv run get-embedding-model`; a deployment that has not
                                # acquired it answers exactly as it does with this off
  assurance:
    store_backend: sqlcipher              # sqlcipher | private-git | pocketbase
    signals_backend: sqlcipher-colocated  # sqlcipher-colocated | sqlite | encrypted
    archive_backend: standard             # standard | worm | s3-worm | azure-blob-worm
    max_classification: TLP:RED           # TLP:CLEAR | TLP:GREEN | TLP:AMBER | TLP:AMBER+STRICT | TLP:RED
    activation_policy: manual             # manual | persistent — whether a newly started
                                          # process may open the store from the activation
                                          # gate by itself. 'manual' starts locked and needs
                                          # `arch-assurance unlock`; 'persistent' opens until
                                          # `arch-assurance lock`. Bounds application-level
                                          # access, not key extraction.

modules:
  sysml_v2_min:
    enabled: false

validation:
  viewpoint_enforcement: warn   # off | warn | ghost — default enforcement for a diagram/matrix's
                                 # viewpoint: application; overridable per application

guidance:
  # default --source for arch-import-guidance; ships pointing at the published
  # guidance catalog — pass --source to import from somewhere else
  default_source: https://raw.githubusercontent.com/mbauer83/architecture-modeling-guidance/refs/heads/main/guidance.yaml

deployment:
  # this installation's own guidance cache. Unset, the cache is the operating-system
  # user's ~/.config/arch-repo/guidance-cache, shared by every installation of that user
  # without its own; the backend, arch-import-guidance and arch-repair upgrade all read
  # this one path
  guidance_cache_root: /srv/arch/guidance-cache

viewpoints:
  execution_max_entities: 500              # hard cap on entities in a viewpoint execution result
  execution_max_connections: 1000          # hard cap on connections between them; modelled kept before derived
  execution_default_entity_limit_mcp: 10   # MCP execute default when no limit argument is given
  execution_default_connection_limit_mcp: 20  # MCP execute default when no connection_limit is given
  execution_timeout_seconds: 10

assurance:
  neighbors_default_max_hops: 1        # hops when a neighbors request names none (hard clamp 4)
  neighbors_max_hops: 4                # upper bound any request's max_hops is clamped to (hard clamp 4)
  neighbors_max_nodes: 150             # node budget per traversal response (hard clamp 1000)
  neighbors_max_edges: 300             # edge budget per traversal response (hard clamp 2000)
  neighbors_time_budget_seconds: 2.0   # wall-clock budget; exceeding it aborts the whole request

exchange:
  max_document_bytes: 10000000         # largest model-exchange document an import reads
  portable_file_names_exporter: true   # the foot of a portable diagram file names the account that
                                       # exported it, by display name; false leaves the name out

reviews:
  rejection_notice_days: 90            # days an engagement is shown a rejection of its proposed work
                                       # it has not dismissed (proposing deployments)
  decision_retention_days: 365         # days a review decision is kept on arch/review-decisions
                                       # before the reviewing deployment compacts it away
```

These apply globally and are read at startup; they are not configurable via
`arch-workspace.yaml`. Which host names the backend answers to is set in the environment, by
`ARCH_ALLOWED_HOSTS`, alongside `backend.allow_remote_without_auth` — see
[Listening beyond this machine](cli-and-backend.md#backend). The `auth:` section — accounts,
sessions, tokens and the networks requests are accepted from — has a page of its own:
[Accounts and Access: Configuration](access-configuration.md). `validation.viewpoint_enforcement` and the `viewpoints:` execution
bounds are covered in full in [Viewpoints — schema
reference](viewpoints-schema.md#execution-result--bounds); `guidance.default_source` in
[Authoring guidance](../05-extensibility/guidance.md#importing).
`exchange.portable_file_names_exporter` applies only where accounts are served; see
[the export stamp](access-configuration.md#the-export-stamp-on-a-portable-file).
The `reviews:` settings are described in
[Reviewing proposed changes](../03-modeling/reviewing-changes.md#settings).
`storage.read_model.semantic_search` adds a second retriever to search, fusing its ranking with
the term-based one rather than appending to it — see [Search](../03-modeling/views-and-exploration.md#search).
The asset it needs is acquired once per machine and is not shipped in the image; a deployment
without it behaves as though the setting were off. A container acquires it into a volume on its first
start — see [Docker Compose: semantic search](docker-compose.md#semantic-search).

The `storage.assurance` keys are written automatically by
`arch-assurance init` and `arch-assurance use-backend` — see
[Assurance: storage & confidentiality](../04-assurance/storage-and-confidentiality.md).
For `signals_backend`: **`sqlcipher-colocated`** (recommended) stores security-signal
snapshots inside the encrypted assurance store, behind the same unlock, classification,
and audit path; **`sqlite`** is the unencrypted public database — deprecated for
posture metrics, since findings then live outside the confidentiality boundary;
**`encrypted`** is a legacy alias for `sqlcipher-colocated` — the runtime tolerates it;
update the settings document to the explicit value yourself (see the
[upgrade guide](upgrade-guide.md#quarantine-and-blocking-findings)).
The `assurance:` traversal budgets bound `GET /api/assurance/nodes/{node_id}/neighbors` (the assurance
graph explorer): the size budgets produce deterministic partial results with frontier
node ids, while the time budget aborts the whole request with a retryable error; every
value is hard-clamped in code so misconfiguration can never unbound the traversal.

`modules:` overrides ontology and diagram-type module manifests for the current runtime.
Each key is a module name and currently supports one override: `enabled: true | false`.
Unset modules use their manifest defaults (`enabled` plus any `requires` capability or
module dependencies). Disabled modules stay in the complete vocabulary used for code
generation and schema export, but they are absent from runtime authoring guidance, type
validation, `/api/modules`, and write operations until the backend is restarted with the
module enabled.

### `limits:` — request rates where accounts are served

A backend that serves accounts (`auth.mode: required`) limits how much one caller may ask of it. A
single-user installation is never limited, whatever this section says. System administrators are limited
like everyone else.

```yaml
limits:
  heavy_in_flight: 2      # heavy operations one principal may have running at once
  heavy_per_minute: 30    # heavy operations one principal may start in a minute
  writes_per_minute: 120  # writes one token, or one browser session, may make in a minute
  account_writes_per_minute: 300  # writes one account may make in a minute, over all its tokens and sessions
  address_sign_ins_per_minute: 60  # sign-in requests from one client address in a minute
  sign_ins_per_minute: 180         # sign-in requests from every address together in a minute
```

| Setting | Default | Meaning |
| --- | --- | --- |
| `limits.heavy_in_flight` | `2` | Heavy operations one principal may have running at once. |
| `limits.heavy_per_minute` | `30` | Heavy operations one principal may start in a minute. |
| `limits.writes_per_minute` | `120` | Writes one personal access token, or one browser session, may make in a minute. |
| `limits.account_writes_per_minute` | `300` | Writes one account may make in a minute, over all its tokens and sessions together. |
| `limits.address_sign_ins_per_minute` | `60` | Sign-in requests that one client address may make in a minute. |
| `limits.sign_ins_per_minute` | `180` | Sign-in requests that every client address together may make in a minute. |

A *heavy* operation is one that derives from the model or the assurance store: graph traversal, viewpoint
execution and queries, diagram rendering and layout, comparisons, imports and bulk writes, verification and
the assurance completeness checks. Every operation states whether it is heavy, so an MCP tool is held to the
same limit as the REST operation that does the same work; over REST these are the operations the client gives
its long `derived-graph` timeout. A *write* is any operation that changes a repository, the assurance store, the identity store or
the deployment. Each value is a whole number of at least 1.

Writes are counted per credential and per account. The account's ceiling keeps several tokens or sessions from
multiplying what one account may write. Its default of 300 lets one person work in a browser session and run
two agents on tokens of their own, each near the per-credential limit, while a third credential adds nothing.

A sign-in request has no principal to count against. The sign-in requests are logging in, asking for a
password reset, setting a password with a password link, starting and completing single sign-on, and the
MCP authorization server's `/authorize`, `/token` and `/register`. They are counted per client address, as
`auth.client_address_header` and `auth.trusted_proxies` observe it, and over every address together. Other
requests that answer before sign-in are not counted: the access state the login page reads on every load,
checking a password link, `/revoke` and the `/.well-known/` metadata. Neither is a request made by someone
already signed in. The overall limit also protects sign-ins in progress: an MCP authorization request or a
single sign-on attempt is held for ten minutes, and at most 2000 of each are held. At the default of 180 a
minute, a flood of requests cannot displace one that is in progress. A value above 199 gives up that
protection.

A request over a limit is refused with `429 rate_limited`. `Retry-After` gives the seconds to wait, and the
details name the limit and carry the same wait as `retry_after_seconds`. MCP tools are held to the same
limits and refuse in band with the same code.

The counts are kept per backend process and start empty when it restarts. A deployment runs one backend
process, so these are the deployment's limits. The limiter keeps its counts behind one interface, which is
where a shared counter store would plug in for a deployment that ran several processes behind one address;
none is provided.

&nbsp;

## Per-repository schemata (`.arch-repo/schemata/`)

```
.arch-repo/schemata/
  attributes.{entity-type}.schema.json
  frontmatter.entity.schema.json
  frontmatter.outgoing.schema.json
  frontmatter.diagram.schema.json
```

These extend or constrain the global ontology per repo. Engagement schemata must be supersets
of enterprise schemata, or promotion is blocked. Full detail in
[Attribute profiles & frontmatter schemata](../05-extensibility/schemata-and-profiles.md).

&nbsp;

## Document types (`.arch-repo/documents/*.json`)

Each file defines one document type — abbreviation, name, subdirectory, frontmatter schema,
required sections, and required/suggested entity links. See
[Document types](../05-extensibility/document-types.md).
