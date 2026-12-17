# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/); versions follow [SemVer](https://semver.org/).

## [0.14.2] — 2026-12-18

**[Full detail → `changelog-assets/0.14.2-detail.md`](changelog-assets/0.14.2-detail.md)**

### Security

- In a deployment where some readers see only part of the repository, through spaces, a forbid on a space, or a
  role that withholds entity types, several diagram paths could show those readers content outside their scope.
  A sequence lifeline bound to an element they could not read was drawn with that element's name. The derived
  elements of a C4 view, in its preview and in its context, listed neighbours they could not read, with name and
  type. The icon preview and the binding proposals named such elements, and a diagram bound to one was saved where
  a binding to a missing element is refused. A C4 diagram written with its scope on such an element was drawn
  with it. Moving a document or diagram to another group named every document whose links were updated,
  including documents the person moving it could not read. Each now answers as it would if that content did
  not exist. Deployments without accounts, or whose roles all cover the whole engagement, were not
  affected.

## [0.14.1] — 2026-12-17

**[Full detail → `changelog-assets/0.14.1-detail.md`](changelog-assets/0.14.1-detail.md)**

### Fixed

- A release publishes the signed container image and the Helm chart. 0.14.0 published its assets and the image's
  source but neither the image nor the chart; 0.14.1 is the first release that provides both.
- Activity diagrams draw three shapes as their structure states them. A note on a decision one of whose arms ends is
  drawn beside the decision, and the ending arm stays level instead of climbing back above it. A note on the step a
  loop draws on its way back is drawn. A flow whose every path ends inside a decision's arms no longer gets a closing
  end no arrow reaches when one of those arms holds a loop.
- A downloaded portable diagram shows what the diagram page's sidebar shows of a selected element. That includes the
  element's body with its notes and evidence, its domain and status, and, for a step bound to a model element, the
  kind of correspondence and the bound element's own body and standing. Before, the file showed only the name, type,
  summary and properties. A bound element the reader may not read is not carried. The items a sequence, activity or
  data-type diagram holds itself carry the same: their status, domain and stored text, or for a data-type classifier
  the fields the page shows in place of a body. The panel follows the page's order, with the reading first and the
  element's card below it, and a selected or hovered element is highlighted as on the page.
- A wrapped label on an activity diagram's decision arm is dimmed as a whole when a reading leaves its arm out. Before,
  only its first words were dimmed, and the text of a note beside an arm could be dimmed with the arm.

## [0.14.0] — 2026-12-17

**[Full detail → `changelog-assets/0.14.0-detail.md`](changelog-assets/0.14.0-detail.md)**

⚠ marks a change an existing client, script or repository has to follow.

### Added

- **Enterprise review in the application.** A promotion is saved and submitted from Proposed changes, and the
  `enterprise-maintainer` role decides it on the Reviews page: accept a consistent subset, or reject with a
  reason. The submitter receives a notice either way.
- **Taking a rejected promotion back** (`POST /api/change-notices/{notice_id}/take-back`, MCP
  `artifact_take_back_promotions`, policy action `changes_take_back_promotions`) restores the promoted elements
  and their relations, also after the notice is dismissed or expires while the decision record is held.
- **Relations that cannot go along with a promotion** are listed in the plan (`leaving_relations`). A symmetric
  relation is re-homed with the engagement element; a directed one is downgraded to an association or left
  behind, as `relation_outcomes` states. References a promotion writes carry `promoted-from`.
- **Portable diagram export.** ArchiMate, C4, sequence, activity and data-type diagrams export to one HTML file
  that zooms, pans and shows a selected element or relation as the diagram page does (GUI, REST, CLI).
- **Box switches per ArchiMate diagram.** Layer boxes and type boxes are each computed (`automatic`) or the
  diagram's own groupings (`own`). **Check layout** marks overlaps and crossings and explains each mark beside
  the shape or line. C4 diagrams can be arranged as well.
- **Changing one part of a diagram.** `artifact_patch_diagram` and `PATCH /api/diagrams/{artifact_id}` change
  parts of a diagram without restating it; with `base_revision` a stale edit is refused with `409`.
- **Reading a diagram by its type** (`reading` on `GET /api/diagram-types`): sequence diagrams by message,
  activity diagrams along their flow. Relations on data-type, activity and C4 diagrams can be selected and read
  on the page and in the portable file; from the keyboard, arrow keys move between elements and R through relations.
- **Derived relationships.** The ArchiMate catalogue states the specification's direct relationships and a
  configurable list of derived ones a model may store (`storable_derived_relationships`), marked as such in
  reads and in the GUI. `POST /api/ontology/relationship-checks` checks up to 200 pairs.
- **Skills over MCP**, with a [reference page](docs/03-modeling/skills.md). `assurance` replaces the method skills;
  `architectonic-orient`, `architecture-decisions`, `architecture-for-implementers`, `security-signals` are new.
- **A Helm chart and Terraform for Azure** ([Kubernetes and Azure](docs/reference/kubernetes-and-azure.md)).
- **The container image's corresponding source** is attached to each GitHub release
  (`architectonic-image-source-<version>.tar`), and the image's `licenses/CORRESPONDING-SOURCE.md` names it.
- Stress analysis gains the perspective "Inward: parts as each other's environment". Search finds candidate
  architectures. Roles carry a clearance attribute. The entity page lists its advice as one line per kind.
- Sync status names each clone's standing against its remote. Broken-reference cleanup is offered on MCP and the GUI.
- The navigation bar and the browser tab show the product's mark and its name, Architectonic.

### Changed

- ⚠ **A new ArchiMate diagram draws no type boxes** unless its author switches them on. The repository upgrade
  states `automatic` on every existing diagram that stated nothing, so existing pictures keep theirs.
- ⚠ **The relationship catalogue follows the specification's tables.** Aggregation from a technology node to an
  artifact is refused; assignment is the deployment relation, and the upgrade retypes stored ones. Eleven
  relations the specification does not list are refused, and sixty-nine it lists are permitted.
- ⚠ **Deleting a relation from the model removes it from every diagram that draws it**, and is refused while a
  hand-drawn diagram draws it. A write that would regenerate a hand-drawn body is refused (`drawn_by_hand`).
- ⚠ **Promotion takes no selection of relations** (`connection_ids`, `exclude_connection_ids` and
  `exclude_connections` are removed) and refuses a plan that states no outcome for a directed leaving relation.
  Execution can be held to the plan's `plan_digest`, and answers `409` when the plan changed.
- ⚠ **Reviews are decided by the `enterprise-maintainer` role**, which neither `--admin-mode` nor system
  administration grants. Accepting an element without the relations it owns needs the `drop_relations` choice.
- ⚠ Withdrawing changes without `confirm` answers a preview, and takes back the promotions among the enterprise
  changes it discards. Broken-reference cleanup refuses while the enterprise checkout is behind its remote, and
  its CLI `--json` output uses `action` keys where it used `kind`.
- ⚠ **Only one backend serves a data directory.** A second `arch-backend` on the same workspace state or
  assurance data directory exits 1 and names the process that holds it.
- ⚠ REST answers `422` to a query key a route does not declare, and `connections/among` and
  `assurance/edges/among` are `POST` reads ([route map](changelog-assets/0.14.0-route-map.md)). Search's default
  page is 10, and `artifact_type` narrows documents, diagrams and connections in search as in listing.
- ⚠ `artifact_verify` answers one row per finding, 15 by default. E309 applies to every diagram type. Several
  other reads are paged or trimmed by default and take `detail` for the full shape; the detail file lists them.
- ⚠ An FMEA occurrence judgement cites the evidence rows it rests on (`cited_facts`), `rationale_draft` is
  `fact_lines`, and `assurance_fmea_factors` takes no `detail`.
- ⚠ Retired viewpoint slugs: `requirements-coverage-gaps`, `component-traceability-gaps`. A perspective's id
  contains no apostrophe.
- New assurance records default to TLP:CLEAR. Contributor skills moved out of the served `skills/` directory.
- An element made part of another in the same box is drawn inside it. A click selects the line nearest the
  pointer. Buttons look the same on every page, and one that waits on the server shows that it is busy.
- The assurance archive and sealed baselines are described by what they record; the documentation no longer
  presents them as fulfilling a provision of the EU AI Act.
- Saves, promotions and viewpoint runs do less work, and pictures opened together load sooner.

### Fixed

- A change merged on the git host after `main` moved reads as integrated.
- A display label is no longer cut at its first apostrophe. A model write is no longer lost when a background
  refresh of the index overlaps it. Promotion no longer removes a relation whose heading states a multiplicity.
- A diagram GraphViz cannot lay out is drawn with a warning naming what was left out, instead of an error picture.
- A default `private-git` assurance store can be served after it is initialised. An element created on a
  candidate's canvas is always saved to the candidate.

### Security

- Candidate comparison, saving and pictures, and derivation refresh, no longer name or draw elements hidden from
  the reader, and candidate records count hidden ids as "outside your reach". A policy that withholds one type
  no longer hides every diagram, document and relation.
- A stored view derivation can no longer write ids its writer cannot read. A forbid scoped to a space narrows an
  engagement-wide reader, as the policy preview states.
- A memoised MCP read is no longer served to a reader other than the one it was computed for.
- Grants of reserved roles, `assurance-writer` among them, are announced. filelock 4.5.2. Vite 8.3.8 in the GUI build.

### Upgrading

- **Follow [Updating from 0.13.x](docs/reference/upgrade-guide.md#updating-from-013x)**, and run
  `arch-repair upgrade --commit` on every repository: format 8 → 18.
- **The Docker image** carries GraphViz 14.1.5 and a Java cut to the modules PlantUML uses; other Java programs
  cannot run in it. Outside the image, the minimum GraphViz is 2.49.0.
- **Policy authors**: give reviewers `enterprise-maintainer`, and name `changes_take_back_promotions` where
  take-back should be allowed. **REST and MCP clients**: read the answer-shape list, and reconnect.

## [0.13.0] — 2026-12-04

**[Full detail → `changelog-assets/0.13.0-detail.md`](changelog-assets/0.13.0-detail.md)**

### Added

- **Accounts.** With `auth.mode: required` a backend serves several people over a network. Each signs in with a
  password, through an OpenID Connect provider, or with a personal access token, and reads and changes an
  engagement through a role (reader, writer, admin) given on the engagement, on a space in it, or in every
  engagement, to the account or to a group. Content outside a reader's roles is answered as content that does
  not exist, over the GUI, REST and MCP. An installation without accounts (`auth.mode: none`, the default)
  works as before. See [Accounts and Access: Configuration](docs/reference/access-configuration.md).
- **Account and administration pages.** `/account` holds a person's profile, password, sessions, tokens and
  what they may do where; a token can be narrowed to spaces. `/administration` holds accounts, groups, roles,
  policies, tokens, engagements, spaces and settings, previews a change before it is made, and reverts one
  from the change history. A password is set by its holder through an invitation or reset link.
- **The decision log** records every write, administrative act and refusal with the rule that decided it.
- **MCP clients sign in** with a personal access token, or by OAuth over HTTPS, and `tools/list` names the
  tools the caller may call. The stdio bridges and command-line tools read a token from `ARCH_TOKEN_FILE`.
- **Several engagements from one backend.** `arch-backend --engagement NAME` serves further engagements, each
  at `/e/<name>/` for the GUI, REST and MCP, and a system administrator attaches, upgrades and detaches
  engagements while the backend runs. See [CLI & Backend](docs/reference/cli-and-backend.md#backend).
- **Clearance for the assurance store.** With accounts, the store is read through a clearance and written
  with `assurance-writer`. One store serves every engagement and keeps each engagement's records apart.
- **Sequence, activity and data-type diagrams are edited on their canvas.** **Edit** opens the picture, menus
  at the pointer offer what fits at that place, the picture is redrawn after every step, and **Save** lists
  the changes first. Data-type cards are also arranged by hand, and a sequence reference opens the sequence
  diagram it names. Each type declares its structure rules (E430–E449), served in `artifact_authoring_guidance`
  and at `GET /api/diagram-types/{diagram_type}/structure`. See
  [Editing diagrams](docs/03-modeling/editing-diagrams.md#sequence-activity-and-data-type-diagrams).
- **Commits name who asked.** With accounts, a commit's author is the account that asked for the change, with
  `Requested-by:`, `Changed-by:` and `Maintained-for:` trailers; `ARCH_GIT_SIGNING_KEY_FILE` signs commits.
- **Request limits** where accounts are served (`limits:`); a request over one is refused with `429`.
- A failure mode's factors (`GET /api/assurance/nodes/{node_id}/factors`, `assurance_fmea_factors`), several
  node records in one request, and the chain behind a derived connection (`artifact_query_witness_chain`).
- An assurance node's reference to an element can be removed, and references moved to the element that replaced it.

### Changed

- **The compose deployment serves accounts by default**, with a read-only root filesystem, no Linux
  capabilities and every secret read from a file. [Docker Compose Deployment](docs/reference/docker-compose.md)
  describes the intranet set-up, its move to HTTPS behind the shipped reverse proxy, backups and logs.
- **Every collection read is paged.** REST lists and searches take `limit` and `cursor` and answer
  `{items, next_cursor, total}`; the MCP list and search tools answer the same page. An answer larger than
  its budget is refused with `422 response_too_large`, naming the arguments that make it smaller. See
  [Response size](docs/reference/rest-api.md#response-size).
- **A viewpoint execution is bounded** by an entity limit and a connection limit, states both and `truncated`,
  and no longer carries witness chains. Over MCP it defaults to 10 entities and 20 connections.
- **MCP tools take `detail`** in place of `mode` and `return_mode`, omit nulls, and list no path on rows.
- **A setting the settings document does not define is refused** when the backend starts.
- **The assurance store follows TLP 2.0**: `TLP:AMBER+STRICT` is a level between AMBER and RED, and `TLP:CLEAR`
  names the lowest level; `TLP:WHITE` is still accepted.
- **A promoted element reads as one element.** An entity read, its relations, its neighbourhood and the
  documents that link it include what an engagement holds at its reference to the element.
- A diagram write is refused for a structure rule that only the write breaks; what the stored diagram already
  broke is a verifier warning. An activity partition is a grouping of consecutive steps.

### Fixed

- A classifier added to an existing data-type diagram is saved; the edit was refused with E335.
- The save dialog lists an unsaved candidate architecture, where `GET /api/sync/changes` answered `500`, and
  lists a promoted element once, under its own id.
- `POST /api/connections` to an enterprise element answers the connection it wrote; it answered `500`.
- `GET /api/entities/{id}` answers `404` for the id of a diagram or a document; it answered `500`.
- An FMEA cell lists every failure mode at its element and guideword; it kept one.
- `arch-update` runs the in-image upgrade against the container's live settings.

### Security

- Every image is served under a sandboxing content security policy, so script in a stored diagram opened at
  its own address does not run in the application's origin.
- Git runs no hook and no file-system monitor that a repository names, and the git credential is never sent
  to a plain-`http` remote.
- No answer, refusal, event or verifier message names a location on the server's disk, and the repository
  roots are told to the local user or a system administrator only (`GET /api/backend-identity`).
- A forwarding header is read only from the proxies `auth.trusted_proxies` names, and a request a proxy
  relayed is never taken for the local operator's.
- What is computed from the assurance store is computed from what the reader may see, and a partial view is
  stated as `visibility_limited`, never as a count. An assurance write that names a record its writer may
  not see answers not found, over MCP as over REST. A VEX assessment is read and recorded only where its
  finding is seen.
- With accounts over plain HTTP, the assurance store serves nothing above TLP:GREEN until a system
  administrator lifts the cap. Unlocking and locking the store belong to system administrators.
- A new password has 15 to 128 characters; a common one, or one that contains the login name, is refused.

### Upgrading

- **Follow [Updating from 0.12.x](docs/reference/upgrade-guide.md#updating-from-012x)** for every step.
- **Docker Compose serves accounts by default.** Take the release's `docker-compose.yml` and `.env.example`,
  set `ARCH_PUBLIC_ORIGIN` and `ARCH_ALLOWED_HOSTS`, create `secrets/identity-pepper`, and after the first
  start run `docker compose exec app arch-identity init-administrator --login <name>`. To keep serving
  without accounts, set both `ARCH_AUTH_MODE=none` and `ARCH_ALLOW_REMOTE_WITHOUT_AUTH=true`.
- Remove stray or misspelt keys from `config/settings.yaml`; the backend no longer starts over one.
- Back up the assurance store and the security-signal store first; both are upgraded when first opened.
- **Run `arch-repair upgrade --commit`** on every repository. Format 8 renames the sequence message key
  `deactivate_target` to `deactivate_source`.
- A reverse proxy on the backend's own host must be named in `auth.trusted_proxies`.
- **REST clients**: list keys are `items` and `total`, rows carry no `path`, and `withheld` counts are
  replaced by `visibility_limited`. **MCP clients**: reconnect, and send `detail` for `mode` or `return_mode`.
- A VEX assessment whose component and vulnerability no remaining snapshot reports can be neither read nor
  revised until a scan reports the pair again.

## [0.12.2] — 2026-11-27

**[Full detail → `changelog-assets/0.12.2-detail.md`](changelog-assets/0.12.2-detail.md)**

### Fixed

- A container started a second time no longer stops in a restart loop. `arch-init` regenerates the diagram include
  files on every start and then refused its own regenerated files as uncommitted changes; it now leaves the files it
  generates out of that check, and any other change still stops it.

### Changed

- A release publishes on the verdict of the CI run its commit already had on `main`, waiting for that run while it
  is in progress, and runs CI on the tag only when there is no passing run.

## [0.12.1] — 2026-11-27

**[Full detail → `changelog-assets/0.12.1-detail.md`](changelog-assets/0.12.1-detail.md)**

### Added

- **Advice**, a third kind of verifier finding beside errors and warnings, for modelling heuristics that may be
  deliberate. It never blocks a write, a save or a promotion; a draft element shows a marker and a count, an
  active element lists it with its reason, and the promotion dry run lists it. An advice is accepted with a
  short reason on the element's page or through the entity edit (`accepted_advice`), which quiets it at every
  status. The first advice, **A341**, names a process or value stream whose composed parts nothing orders. See
  [Always-on verification](docs/03-modeling/index.md#always-on-verification).
- **Who a diagram is for, and what it answers.** Diagrams and viewpoints carry `stakeholders` and `concerns`:
  prose, or references to a stakeholder or motivation element. A diagram takes its viewpoint's lists unless it
  states its own. The diagram page shows a "For … · Answers …" line, the diagram list filters by stakeholder,
  and an element's page lists the views that address it. References that do not resolve are refused (E185–E187)
  in diagrams, in viewpoint definitions and in a promotion that would leave one dangling. See
  [Who a diagram is for](docs/03-modeling/diagramming.md#who-a-diagram-is-for-and-what-it-answers).
- **W183**: a viewpoint applied to a diagram type it does not declare in `representation_types` is reported; the
  viewpoint picker lists suited viewpoints first.

### Changed

- PlantUML runs as one long-lived process per output kind instead of one per render. A warm SVG render takes
  tens of milliseconds and a PNG a few hundred; pictures are unchanged. The processes stop after 300 seconds
  without a render (`ARCH_PLANTUML_IDLE_SECONDS`) and when the backend stops. See
  [Configuration](docs/reference/configuration.md).
- Dropping an element on a very large hand-arranged diagram routes its lines about two and a half times faster;
  the routes are unchanged.

### Fixed

- A diagram written by a newer release is not rewritten: an edit refuses a diagram whose `diagram-format-version`
  is higher than the one its type writes, and names both, instead of dropping what it does not know. Each diagram
  type declares the format version it writes.
- Search finds an artifact by its title while it is being typed: the word being typed matches as a prefix, and a
  title that is the query, begins with it, or has every typed word beginning one of its words ranks above
  other matches, in the search bar and the element pickers, with or without semantic search. A name now
  reaches the visible list once enough of it is typed to tell it apart from others.
- A canvas save no longer removes the diagram's viewpoint.
- The copy-link buttons work on an installation served over plain HTTP.

### Security

- Saved commits are authored by the identity the backend is configured with (`ARCH_GIT_AUTHOR_NAME`,
  `ARCH_GIT_AUTHOR_EMAIL`). The save routes refuse a body that names an author (`422`), and the MCP tool
  `artifact_save_changes` no longer takes `author_name` or `author_email`.
- FMEA factor judgements and VEX assessments are recorded as made by the same configured identity. The two
  routes refuse a body that names an `author` (`422`), the MCP tool `assurance_set_fmea_factor` no longer takes
  one, and the GUI no longer asks for it. Existing records keep their author.
- The git credential is given only to the origins it was configured for. A username or password prompt from
  another host, from the same host over plain `http`, or after a redirect is answered with nothing, and the SSH
  key passphrase is given only to ssh's passphrase prompt.
- Assurance content that carries no TLP level is treated as `TLP:RED`: it is withheld from readers below that
  ceiling, a GSN draft containing it is not publishable, the promotion preflight warns about it, and evidence
  classified below it is reported (E511).

### Upgrading

- Clients that sent `author_name` or `author_email` to `POST /api/sync/engagement/save`,
  `POST /api/sync/enterprise/save` or `artifact_save_changes`, or `author` to
  `POST /api/assurance/nodes/{node_id}/factor-assessments`,
  `POST /api/assurance/arch-artifacts/{arch_artifact_id}/vex-assessments` or `assurance_set_fmea_factor`, must
  stop sending them.
- Set `ARCH_GIT_AUTHOR_NAME` and `ARCH_GIT_AUTHOR_EMAIL` to the person or team the installation acts for;
  otherwise commits and judgements are recorded as `Architecture Repository Service`.
- A memory-limited host or container may want a lower `ARCH_PLANTUML_IDLE_SECONDS`: each warm PlantUML process
  holds a few hundred MB.

## [0.12.0] — 2026-11-27

**[Full detail → `changelog-assets/0.12.0-detail.md`](changelog-assets/0.12.0-detail.md)**

### Added

- **Diagrams are edited on their canvas.** ArchiMate diagrams open in an edit mode that arranges them by hand
  with grid snap and alignment guides, and changes what they draw and the model behind them: create elements
  and relations, nest, add another occurrence, change stacking order, and edit boxes. **Save** lists the model
  changes and whether the layout changed before anything is written; Undo names each step. Taking an automatic
  picture over keeps PlantUML's lines and routes only those a move touches. A hand-written diagram can be given
  up for a generated one with **Lay out automatically…**. See
  [Editing diagrams](docs/03-modeling/editing-diagrams.md) and the [canvas reference](docs/reference/diagram-canvas.md).
- **Candidate architectures.** Alternatives held as operations over the live model, sketched on their own canvas
  without a stored diagram: stack, compare, check overlaps, integrate with per-conflict actions, apply to the
  model in one write, or apply as a target state beside the baseline and move it in, withdraw it, reject or
  delete it later. Changed text is shown word by word, and a candidate can carry a short description of its
  core idea. Served at `/api/candidates` and as MCP `candidate_*` tools. See
  [Candidate architectures](docs/03-modeling/candidate-architectures.md).
- **Stress analysis.** A document type that evaluates a naive architecture against stressors written as free
  text, with optional perspectives (PESTLE, five forces, business model canvas, organisation and people), end
  states, adaptations held as candidates, and a separate test set judged at the end. Residuality is
  (Y−X)/n with a degrade counted as a half; the strict figure is shown beside it. See
  [Stress analysis](docs/03-modeling/stress-analysis.md).
- **Reading a diagram**: focus and reach, the reading lens kept in edit mode, an overview and a readable opening
  view for large diagrams, and full-size canvases with the panel you work with docked beside them.
- **Submitting enterprise changes** asks for an SSH passphrase or HTTPS token when a push needs one, keeps it in
  memory only, and links to the platform's new-pull-request page (GitHub, GitLab, Azure DevOps).
- **W387** reports a diagram whose generated header (palette, glyphs, styles) is stale.

### Changed

- The verifier reports what releases before 0.11.2 wrote into diagram frontmatter and now refuses (E301, E316);
  `arch-repair upgrade` repairs it (see Upgrading).
- Search keeps the keyword branch's first hit in each kind first when the vector branch is fused in.
- Activity diagrams open a loop in its own lane, and a decision arm that leads back names where it goes.
- The viewpoint diagram renders up to 400 elements (was 250). Saving an arrangement of a large diagram takes
  seconds rather than minutes: the server no longer routes lines on a save, and a picture already drawn is not
  drawn again.
- **A canvas save no longer replaces a picture drawn by hand.** A diagram whose PlantUML body draws boxes,
  elements or relations its generated picture would not can still be arranged; adding or removing what it draws
  is refused with the reason until **Lay out automatically…** gives the hand-drawn picture up.
- Replacing a whole diagram (`PUT /api/diagrams/{id}`, `artifact_replace_diagram`) accepts the `revision` it read;
  a stale replacement is refused with `409`, and the canvas offers to reload.
- Entity writes no longer add empty attribute rows; existing empty rows are dropped on the entity's next edit.
- A connected MCP bridge exits with a clear message when the backend it serves restarts.

### Fixed

- Install and update: a plain `uv sync` runs the backend; `arch-update` keeps local edits to
  `arch-workspace.yaml` and `config/settings.yaml`; restore reaches every target its checkpoint recorded and
  refuses to discard later work; a GUI built after the backend started is served without a restart; new
  repositories start clean; `arch-assurance init`/`unlock` report what the backend actually did.
- The engagement and enterprise tiers gain shipped document types they lack on upgrade, never overwriting.
- A push that fetches over HTTPS and pushes over SSH asks for the SSH credential it needs.
- A backend started from a git worktree serves that worktree, not the main checkout.
- Editing a connection over REST no longer stores a short-form `source-entity` (W041).

### Security

- `arch-backend` listens only on the loopback unless the deployment opts in with `--allow-remote-without-auth`
  (the Docker image does).
- Requests must name a loopback host or one listed in `ARCH_ALLOWED_HOSTS` (`421` otherwise), on the GUI, REST
  and MCP; this replaces `ARCH_MCP_ALLOWED_HOSTS`, still honoured when the new variable is unset.
- Unlocking or locking the assurance store, and supplying a git credential, are accepted only from the backend's
  own machine.
- No location a client names is read or written outside the configured repositories.
- Every response carries a content security policy and `nosniff`, `X-Frame-Options: DENY` and
  `Referrer-Policy: same-origin`.
- Assurance content with an unknown TLP level is treated as `TLP:RED`.

### Upgrading

- **From 0.11.x**, follow [Updating from 0.11.x](docs/reference/upgrade-guide.md#updating-from-011x): mark an
  edited `arch-workspace.yaml` or `config/settings.yaml` `--skip-worktree`, update, then clear the flag.
- **Run `arch-repair upgrade --commit`** on every repository. Format 7 repairs diagram frontmatter written before
  0.11.2 (E301, E316) and short-form connection sources (W041); where several relations fit a drawing, the dry
  run names them and leaves the choice to you.
- **Docker behind a VPN address or a proxy**: set `ARCH_ALLOWED_HOSTS`, or every request is refused with `421`.
  A `settings.yaml` mounted over the image's must keep `backend.allow_remote_without_auth: true`.
- **Restart or reconnect MCP clients** after the update to pick up the new tools.
- **From 0.11.2 or earlier**: the risk register no longer returns `risk_score` (removed in 0.11.4).
- `arch-repair upgrade --restore` refuses to discard work done after the upgrade; add `--discard-later-work`.
- The default guidance cache (`~/.config/arch-repo/guidance-cache`) is no longer checkpointed or restored; set
  `deployment.guidance_cache_root` to give an installation its own.

## [0.11.5] — 2026-11-20

**[Full detail → `changelog-assets/0.11.5-detail.md`](changelog-assets/0.11.5-detail.md)**

### Fixed

- **A pull brings everything a teammate committed.** In a repository that keeps its entities in groups
  under `projects/`, a pull installed only what lay under `model/`, `docs/` and `diagram-catalog/`. A
  teammate's changes to grouped entities, to scratchpads and to the repository's configuration were left
  at their old content, and the next save committed that old content over theirs, without a conflict.
  A pull now installs every file the fetched commit holds, including files a teammate added, deleted or
  renamed. **If you share such a repository, update every installation before saving after a pull.**
- **A pull does not overwrite unsaved work.** Where a pull would install a file that holds unsaved
  changes, nothing is written and a sync conflict is reported. Unsaved changes to other files are left
  as they are.
- **A repository holding its own unpublished commit can pull.** Such a pull failed every time.
- **Unsaved scratchpads and grouped entities are offered for saving.** The sync status reported nothing
  to save for a new or changed scratchpad and for an entity under `projects/`, so **Save** was not
  offered, although a save would have committed them.
- **The save dialog lists every file a save commits**, with scratchpads and files that are not artifacts
  as rows of their own kind.
- **An entity's page and a search show a scratchpad reference as soon as it exists.** A browser or an
  agent that revalidated its copy went on showing the references from before a scratchpad bound or
  released the entity, and a search did not return a note that had just been saved.

### Upgrading

- No data migration.
- A repository without a tracked `.arch-repo/.gitignore` gets one on its next write. It shows as
  unsaved; save it once.
- `GET /api/sync/changes` may answer rows of two further kinds, `scratchpad` and `file`.

## [0.11.4] — 2026-11-20

**[Full detail → `changelog-assets/0.11.4-detail.md`](changelog-assets/0.11.4-detail.md)**

### Fixed

- **A rebase reports a conflict when the enterprise artifact changed the same field.** A change asking
  for one value was replayed over a different value the enterprise had since given that field, and the
  rebase called it clean. A change now records what each field it names said when it was written; a
  field that has since been changed to something else is reported as a conflict, naming the artifact
  and the field. `GET /api/changes` and `artifact_list_changes` say per field whether it moved.
- **Moving a document, entity or diagram to another group keeps its links.** A moved document's own
  relative links pointed at the wrong place afterwards, and the move was refused. Links into a moved
  artifact that carry a `#section`, links in matrix diagrams, and document links to a moved diagram's
  rendered image were not updated by any move or group rename. All of them now follow the move.
- **A scratchpad note can be lifted into a document.** The lift answered without writing the
  document. It now writes it, records on the note which document it became, keeps the document's
  references to elements lifted with it, and skips the note on a second lift.
- **A scratchpad lift made against an outdated version is refused before anything is written.** It
  wrote its content to the model, then reported the version conflict and left the notes unmarked, so
  repeating it created the same content twice.
- **A bulk write can create documents.** Every `create_document` item was refused with
  `Unknown doc-type`. A batch now also reads the repository's group registry and attribute schemata,
  where it used defaults.
- **A document created in a bulk write keeps its references to entities created in the same batch.**
  They were dropped without a finding.
- **A bulk write returns its batch verification.** `artifact_bulk_write` answers with
  `batch_verification` on a dry run and on a write, so a caller sees which files the batch as a whole is
  refused or warned for. `artifact_bulk_delete` lists warnings on files it leaves valid.
- **Reinitialising a store, rotating its key or restoring over it is refused while a process has the
  store open.** `arch-assurance init --force` could replace the store file under a running backend,
  which went on writing to the file it had opened.

### Changed

- **`assurance_fmea_matrix` requires an `analysis_id` and answers a summary by default.** The summary
  names each cell's guideword, state, action priority and next action. `mode='full'` returns the whole
  grid, and `element_id` narrows either to one element.

### Documentation

- The failure-mode pages state that a matrix's rows come only from elements a control structure names;
  a load-bearing element no analysis has reached is reported as finding `W511`. The REST reference
  states the factor write as it is served.
- The GRC guidance no longer describes a risk score computed from likelihood and impact.
- The assurance and scaffolding skills name the tools, arguments and relationship types the product
  has.
- Key management states that `rotate-key`, `init --force` and a restore need the store closed.

### Upgrading

- No data migration. A proposed change written from this version on carries `base-values`; earlier
  changes are read as before and rebase as before.
- A `store.db.hold` file appears beside an assurance store once it is opened. Restart a running
  backend after updating, so that it takes part in the check.
- An agent or script calling `assurance_fmea_matrix` without `analysis_id` must now pass one.

## [0.11.3] — 2026-11-13

**[Full detail → `changelog-assets/0.11.3-detail.md`](changelog-assets/0.11.3-detail.md)**

### Fixed

- **Re-syncing a diagram whose type this installation does not provide no longer fails.** On an
  installation without the confidential assurance store, the assurance diagram types (bow-tie, control
  structure, UCA and FMEA matrices) are not registered. Since 0.11.1, `artifact_edit_diagram` with
  `puml='auto-sync'`, and the bulk write and bulk delete when they re-sync a diagram their changes touch,
  failed on such a diagram with `No diagram type registered with name …`. The diagram is now re-rendered
  from its stored state, as a diagram drawn from its own records is.
- **The ArchiMate completeness checks no longer apply to a diagram of an unknown type.** A diagram whose
  type is not registered, with an empty `diagram-entities`, was checked as if its body were reconciled
  from the model.

### Upgrading

- No data changes.

## [0.11.2] — 2026-11-11

**[Full detail → `changelog-assets/0.11.2-detail.md`](changelog-assets/0.11.2-detail.md)**

### Fixed

- **Deleting a record a diagram holds no longer deletes the diagram.** A swimlane, a sequence message, a
  datatype classifier, an argument node or an ArchiMate occurrence lives inside its diagram and has no
  file of its own; an entity delete addressed to one with no blocking references removed the whole
  diagram. Entity delete, edit, the enterprise edit, model connections to or from such a record, and
  promoting one on its own are now refused with the name of the diagram that holds it; change it with
  `artifact_edit_diagram`.
- **Reading a diagram by its id returns the diagram.** For a diagram holding such records, MCP
  `artifact_query_read_artifact`, `artifact_query_find_connections_for` and
  `artifact_query_find_neighbors` could answer one of its records instead. A record's short form
  (`DIAGRAM@epoch.random#type/local`) now also finds it.
- **An ArchiMate occurrence is no longer indexed as an entity.** A statement that a diagram draws a model
  element a second time appeared in listings and counts as an entity of type `occurrence`. Only what a
  diagram type declares its diagrams hold is indexed as a record.
- **An ArchiMate diagram carrying a label, occurrence or icon statement is checked like any other.** Such
  a statement switched the completeness checks `E314`–`E318` and `W307` off for the whole diagram. They
  now apply, and they resolve an occurrence's alias to the element it draws.

### Upgrading

- No data changes. A diagram that carried a label, occurrence or icon statement while violating
  `E314`–`E318` or `W307` is now reported.

## [0.11.1] — 2026-11-11

**[Full detail → `changelog-assets/0.11.1-detail.md`](changelog-assets/0.11.1-detail.md)**

### Fixed

- **A label or an icon on an ArchiMate diagram no longer changes who owns it.** A diagram whose
  `diagram-entities` held only display labels, occurrences or icons was treated as hand-authored: a
  membership change through `entity_ids` was refused, and a sync kept a connection the model no
  longer had. The diagram type now decides, and an ArchiMate diagram stays model-owned.
- **`arch-repair upgrade --commit` upgrades only the tiers the deployment owns.** In a container it
  rewrote the cloned enterprise mirror and left it dirty, so the next start refused it. The
  enterprise tier is now reported and left alone unless `--admin-mode` is given, and what the upgrade
  writes is committed as one commit when the repository was clean beforehand. `--enterprise-root`
  names an enterprise tier explicitly.
- **A GSN argument opens fitted to the viewer**, and **can be downloaded as PNG**. The PNG is drawn
  from its SVG at the resolution of other diagrams' PNGs, on a white background.
- **A matrix's sidebar lists its row and column entities.** It read "Entities 0" beside a full grid.
- **An and-junction is drawn filled and an or-junction hollow**, as ArchiMate draws them. Both were
  drawn as the same empty circle.
- **An activity decision asks its question with one question mark.** A condition written as a
  question was drawn with two, and an empty condition as "??".
- **The browser loads the new GUI after a rebuild or an update.** The page shell is served with
  `Cache-Control: no-cache`; the versioned assets are cached as before.
- **The graph explorer and toasts honour reduced motion.** With the system setting on, graph layouts
  land at once and toasts no longer slide in.
- **Layered exploration is linked from the Viewpoints page**, beside **Query model**.
- **A created ArchiMate diagram no longer changes on its first edit**, and an explicit body completed
  by the write path now passes the include check. Both now state the full generated header.
- **A diagram edit given short entity ids records each entity once, by its full id.**
- **MCP callers see why a write was refused.** A refusal from the write path or the authorization
  policy reached an MCP client as "Error executing tool"; it now carries the refusal's message.
- **A part that one whole already composes cannot be composed by a second.** The connection write
  and the bulk write refuse it with the rule the verifier reports as `E340`, instead of committing a
  model that fails a later full verification.
- **Asking for an image of a matrix answers 404 naming the kind.** `GET /api/diagrams/{id}/svg` and
  a lensed download answered 500.
- **The C4 editor groups a model-backed diagram's entities as the diagram draws them.** Components
  were listed under "Software Systems". The diagram context read now carries `derived_entities`, the
  rows the preview returns.

### Documentation

- The diagram viewer, the GSN preview in the assurance wizard and the withheld-content notice are
  described as they behave.

### Upgrading

- No data changes. A model in which one part is composed by two wholes already fails verification
  (`E340`); adding such a composition is now refused when it is written.

## [0.11.0] — 2026-11-09

**[Full detail → `changelog-assets/0.11.0-detail.md`](changelog-assets/0.11.0-detail.md)**

**Icons on diagram elements.** An ArchiMate or C4 element can show a product logo or a picture of your
own beside its name, and an ArchiMate element can be drawn as the picture itself. See
[Icons on diagram elements](docs/03-modeling/icons.md).

### Added

- **An icon library per repository.** An icon has a name, an attribution, the types or
  specializations it may be shown on, a default style and tags. **Icons** in the header lists the
  library, and each icon's card names the diagrams that show it. An icon can be added, edited, retired
  or reinstated, replaced by another across every diagram that shows it, and deleted once nothing uses
  it.
- **Icons in the diagram editor.** Each row of the entity list has an icon chip, as do the rows of the
  C4 editors. The picker states an icon for the element or for every element of its type on the
  diagram, in either style, from the library or uploaded for that diagram alone, and lists first the
  icons other diagrams already show for the element. The row shows the result at once and the preview
  draws it; nothing is written until the diagram is saved.
- **Which icon shows is decided in one place.** An element's own statement wins over a
  specialization's, a specialization's over its type's, and a type's over a specialization default
  named in `.arch-repo/specializations.yaml`. An icon that does not apply to the element is passed
  over.
- **Uploads are checked and stored in one form.** SVG, PNG, JPEG and WebP files up to 1 MB and
  4096 px are accepted. An SVG is rebuilt from an allow-list of elements and attributes and drawn in
  an isolated process; every icon is stored as a PNG at most 128 px high, 384 px wide and 32 KB.
- **An icon keeps its shape.** It is fitted into the room each style gives it, so a wide wordmark
  is drawn at the height of a square logo, and a tall picture is never taller than its element.
- **A diagram body carries the pictures it draws**, so it renders without the library, in an export
  or in any PlantUML.
- **A diagram's own icons** can be moved into the library from the diagram's page; the diagram then
  names the library icon.
- **Promotion takes a diagram's library icons along.** An icon whose picture the enterprise already
  holds is not copied; the promoted diagram names the enterprise's icon.
- **MCP tools** `artifact_create_icon`, `artifact_edit_icon`, `artifact_replace_icon`,
  `artifact_share_icon`, `artifact_delete_icon` and `artifact_query_icons`; `display_icons`,
  `type_icons` and `icons` in the diagram tools' `diagram_entities`; icon guidance in
  `artifact_authoring_guidance`.
- **REST routes** under `/api/icons`, and `POST /api/icons/preview`, which answers which icon each
  instance of a diagram shows, saved or not. The diagram-type ui-config gains `icon_styles`.
- **`arch-icons import <dir>`** adds a folder of icons to the library through the same checks, as a
  dry run unless `--commit` is given.
- **Semantic search in a container deployment.** `ARCH_SEMANTIC_SEARCH=true` in `.env` turns it on.
  The embedding model is downloaded once, on the first start, into a new `arch-models` volume, and
  read from there by every later start and rebuilt image. The demo turns it on.
- **Verifier codes** `E360`–`E365` and `W360`–`W362` for icon files and the icon statements of
  diagrams.

### Changed

- **The graph explorer draws the explored entity's relations.** Relations between two of its
  neighbours are drawn when **Relations between neighbours** is checked in the toolbar. Expanding a
  node adds that node's relations to what is drawn. A viewpoint's graph is drawn whole, as before.

### Security

- **Every request body is bounded by the operation it addresses.** An upload may be 2 MB and any
  other request 16 MB; a larger body is refused with `413 request_too_large` before it is read,
  whether or not it declares its length.
- **Dependencies with published advisories are updated.** Pillow, which decodes every uploaded icon,
  to 13.0.0; PyJWT to 2.15.1; urllib3 to 2.8.0; `mcp` to 2.3.0; filelock to 4.2.4; certifi to
  2026.10.23; and opentelemetry-api to 1.45.1. In the GUI, DOMPurify, which sanitises each diagram
  SVG before it is shown, to 3.4.17, and nanoid to 3.3.20. The build and test toolchain (Vite,
  Vitest, undici and others) is updated for the same reason, as are glob and minimatch under the
  lint and coverage tools, and msgpack among the development dependencies.

### Fixed

- **A backend started with a relative `--repo-root` or `--enterprise-root` promotes.** The roots were
  used as given; a promotion then failed and rolled back, and every enterprise artifact was listed as
  not global. They are now resolved against the directory the backend was started in.
- **`arch-backend --restart` starts this workspace's backend while another workspace's is running.**
  It reported "failed to restart backend pid None" and started nothing.
- **A write answers with `Cache-Control: no-store`.** A `PATCH` or `PUT` could take the directive of
  the read served at the same path.
- **Files written by a multi-file write keep normal permissions.** Each file was created readable by
  its owner only, so a repository mounted into a container under another user could not be read.
  Files already affected keep that mode until they are written again or changed with `chmod`.
- **Two MCP bridges starting one workspace's backend at once share it.** On a cold start the second
  bridge started a backend of its own, which refused to run beside the first one while that was still
  building its index, so the second bridge failed. Whatever starts a workspace's backend — a bridge,
  `arch-backend --daemon`, `arch-update` — now does so under a lock in the workspace's `.arch`
  directory; a second starter waits for the first and then uses its backend.
- **Deleting an attribute on an entity's page removes it.** The save reported success and the
  attribute stayed. Renaming an attribute left the old name in place, and changing an ad-hoc
  attribute's type back to text kept the old type. `PATCH /api/entities/{id}` now accepts `null` in
  `attribute_types` to remove a type, as it already did in `properties`.
- **An entity edited in a diagram's sidebar shows its saved values.** The sidebar went on showing
  the values from before the save until another element was selected. In a viewpoint diagram the
  sidebar did not refresh at all.

### Upgrading

- No data migration. Both new `diagram-entities` keys, `display_icons` and `type_icons`, are
  optional, and a repository without icons is unchanged.
- The installed environment gains Pillow 13 and resvg-py.
- Frontend development needs Node.js 24 and npm 11. `npm` now refuses to install the frontend under
  any other version; see [Installation](docs/02-installation.md#system-requirements).
- **Python 3.14 is required.** An installation from source needs Python 3.14 or later, and the
  container image is built and runs on 3.14. `uv` can install it: `uv python install 3.14`.

## [0.10.1] — 2026-09-24

**[Full detail → `changelog-assets/0.10.1-detail.md`](changelog-assets/0.10.1-detail.md)**

### Security

- **A PlantUML diagram body can no longer make the renderer read a server file or fetch a URL.** Up
  to 0.10.0, someone with write access to diagrams could put a PlantUML body in front of the
  renderer that read a file the backend can read, or fetched a URL it can reach, and receive the
  result in the rendered SVG. That applied to bodies submitted through the GUI, REST or MCP and to
  diagram files that reach a repository through git. The body check listed the directives it refused
  and missed several spellings (`!include_once`, `!include_many`, `<img:path>`,
  `$sprite="img:path"`), the create path did not run it, and PlantUML ran with its default security
  profile. Now a PlantUML body may include only the bundled standard library and the product's own
  generated fragments, and may embed images only as `data:image/…;base64`. The create, edit and
  preview paths refuse anything else, the renderer refuses to draw it, and the verifier reports it
  as `E353` without rendering it. Every PlantUML run also uses PlantUML's sandbox profile, so a
  spelling the check does not know still reads nothing. Upgrading is recommended for any deployment
  that serves more than one user.

### Fixed

- **The assurance baselines list works once a baseline has been sealed.** It answered with a server
  error for any store holding a baseline; the list now also carries each seal's RFC 3161 timestamp
  token when one was requested.
- **Editing a GSN argument's nodes re-renders it.** The new nodes were saved but the diagram kept
  drawing the old ones, `auto-sync` included; an argument looked right only until its first edit.
- **A GSN argument no longer draws one side node over another, or joins one to the wrong node.** A
  goal with two contexts above a strategy with a justification drew the second context under the
  justification, and an assumption on a goal that was not rightmost in its row was joined by a line
  through the goal beside it. Each row is now as tall as the side nodes it carries, and a node with
  side nodes is placed next to them.

### Upgrading

- No data changes. A PlantUML diagram body that relied on including a file other than the bundled
  standard library or the generated fragments, or on an image from a path or URL, is now refused;
  embed the image as `data:image/png;base64,…` instead.

## [0.10.0] — 2026-09-17

**[Full detail → `changelog-assets/0.10.0-detail.md`](changelog-assets/0.10.0-detail.md)**

**Update an installation with one command.** `arch-update` checks the published releases, verifies
the newest one and reports what an update would do; `arch-update --commit` performs it and puts the
deployment back the way it was if anything fails. Releases from this version on carry the built GUI,
a checksum file and a signed tag.

### Added

- **`arch-update`.** A dry run by default: it reads the release record, verifies the tag's
  signature, the release commit and every asset digest, runs the *next* version's `arch-repair
  upgrade` dry run in a throwaway worktree against this deployment, and prints the plan with
  every step, every credential it will ask for and every reason it would refuse. `--commit` runs
  the plan as journaled phases: stop the backend, move the checkout, sync the environment, install
  the GUI bundle, migrate, start the backend on the same port with the same flags, re-authorize the
  store, verify the served version. A failure rolls back through every phase, including a committed
  migration. `--status`, `--rollback` and `--resume` act on an update in flight. Exit codes follow
  `arch-repair upgrade`. See [Updating an installation](docs/reference/software-update.md).
- **A compose deployment updates from its host.** On a checkout whose compose project runs the app,
  `arch-update --commit` builds the image for the new checkout, stops the container, migrates
  inside the new image, starts it and verifies the served version; the previous image is kept
  under its version so a rollback retags instead of rebuilding.
- **`arch-repair upgrade --commit` takes a safety point before it writes.** Each repository is
  pinned under a git ref and each operational target copied; `--restore <set>` returns every
  target to it and `--list-checkpoints` shows the one set that is kept. The `--json` report names
  the set and whether each finding blocks a commit.
- **Signed, published releases.** Tags from this version on are signed with the maintainer's SSH
  key and verified against `.github/release-signers`; a release publishes the built GUI bundle,
  `SHA256SUMS` and a build-provenance attestation.

### Fixed

- **A data upgrade's checkpoint no longer fails on a repository that ignores its own `.arch/`.**
  The staging rule every enterprise commit and checkpoint uses is a glob exclude git accepts
  whether or not the directory is ignored. A checkpoint set that cannot be completed now leaves no
  ref and no directory behind, and the command exits 21 having written nothing.

### Upgrading

- This release is installed by hand, as before: pull, `uv sync`, rebuild the GUI, run
  `arch-repair upgrade --commit` with the backend stopped. Every later release is installed with
  `arch-update --commit`.
- `arch-repair upgrade`'s `--json` report is schema version 2: findings carry `blocks_commit`, and a
  committed run reports its `checkpoint_set`.

## [0.9.1] — 2026-09-17

**[Full detail → `changelog-assets/0.9.1-detail.md`](changelog-assets/0.9.1-detail.md)**

### Added

- **An element can be labelled differently on one diagram.** Each element in the ArchiMate diagram editor shows
  the label its box carries and offers to change it for that diagram alone; the element keeps its
  name on every other view. A hand-laid body that already calls an element something shorter shows
  that label and keeps it across a save. Through MCP the same statement is
  `diagram_entities.display_labels`, keyed by the entity's id or an occurrence id.

### Fixed

- **The diagram editor's entity panel no longer slides over the groupings beneath it.** The panel
  stays beside the canvas as the page scrolls, on the right like every other diagram surface, and
  its width can be dragged.

## [0.9.0] — 2026-09-11

**[Full detail → `changelog-assets/0.9.0-detail.md`](changelog-assets/0.9.0-detail.md)**

**Edit an artifact the enterprise repository owns, and put the edit in front of a reviewer.** An
engagement holds no enterprise content to write, so an edit to a promoted artifact is recorded as a
proposed change: visible wherever that artifact is read, submitted for review as one branch, brought
onto the current version when the baseline moves underneath it, and closed once the change is
upstream. Search can also retrieve by meaning where a deployment enables it, and every create and
edit page lets you say where an artifact is filed.

### Added

- **A proposed change.** Editing an artifact this repository does not own records what the edit asks
  for, against the artifact it changes. Nothing local is rewritten and nothing is silently blended
  into the baseline: a read shows what the enterprise repository says, with the proposal beside it.
- **Proposed changes, in one place.** Reached from **Changes** in the header. A row names the
  artifact rather than the change record, and for each changed field shows what the change asks for
  beside what the artifact says now, so a change can be acted on without opening anything else.
- **Submitting a set of changes for review.** Submit replays each recorded edit into the enterprise
  repository through its own authorised writer, verifies the whole tree, commits, and publishes the
  branch a reviewer reads — marking the changes submitted only once the remote confirms the ref. The
  branch is the unit of review, and it is the same working branch promotions accumulate on: one
  branch, one review, whatever it carries.
- **Bringing a stale change onto the current version.** When the enterprise artifact moves after a
  change was written, the change says so and offers to rebase onto the artifact as it stands. A
  change that can no longer apply is reported as conflicting rather than applied over.
- **Changes close themselves.** A change whose content is upstream is marked integrated, on startup
  and after each fetch, and a review branch is taken down once every change it carried has been
  taken up. What upstream says is asked of the remote, never of a local checkout that may carry its
  own unmerged work.
- **Taking a change back.** A draft is discarded outright. A change a reviewer is already looking at
  is withdrawn, which settles everything the branch was carrying at once rather than leaving part of
  it stranded.
- **An artifact says what is proposed about it, wherever it is read.** The marker names which fields
  are proposed and whether anyone upstream has been asked yet, in the GUI, over REST, through MCP and
  on the CLI.
- **Search by meaning.** A second retriever finds artifacts whose wording differs from the query but
  whose meaning matches, and the two rankings are fused so a term match and a meaning match compete
  on one list rather than one being appended to the other. Off by default; it needs a model asset
  acquired once with `uv run get-embedding-model`, and a deployment without it answers exactly as it
  does with the setting off.
- **Choosing where an artifact is filed.** Every create page offers a home and defaults it to
  wherever you were browsing; every edit page can move an artifact to another one. Entities,
  documents and diagrams alike.
- **Element-kind colours can be turned down instead of off.** Reading an attribute used to mean
  choosing between two colourings shouting at once and discarding one of them. Muted kinds stay told
  apart, the attribute is unmistakably the reading, and the legend still names them.

### Changed

- **A stop request is recorded in the backend's own log** — which process asked, its parent, and its
  working directory — so a backend that stopped cleanly can still say what asked it to.
- **Dependency floors are enforced where they hold.** A locked Python pin younger than 24 hours fails
  the supply-chain gate; npm's own `min-release-age` does the same at resolution. Neither gate
  rewrites the lock it judges.
- **The MCP server runs on `mcp` 2.x**, and the toolchains the build and the gates run — Vite,
  Vitest, vue-tsc, typescript-eslint, zuban, ruff, pytest — moved with it.

### Fixed

- **A group rename no longer strands a diagram collection's rendered output.** The sources moved and
  the PNG and SVG stayed under the old slug, so every PNG download in that collection answered
  "not yet rendered — save the diagram first" for a diagram that was saved. Repositories already in
  that state are repaired by `arch-repair upgrade`.
- **Every navigation destination stays on the bar.** The primary links were the first thing to give
  way when the header ran out of room, which at an ordinary laptop width cut one destination in half
  and left another unpainted. The status chip yields first now, then the search box.
- **A symmetric connection can be deleted from either endpoint**, not only from the one that
  declared it.
- **A bulk edit applies every field it accepts**, rather than most of them.
- **An ETag is a promise the process can keep.** A read could answer "not modified" against a
  validator it would no longer honour.
- **A detail read serves no system-managed artifact**, and no reader is shown a cross-repository
  reference where the promoted artifact itself can be linked.

## [0.8.3] — 2026-08-31

**[Full detail → `changelog-assets/0.8.3-detail.md`](changelog-assets/0.8.3-detail.md)**

**Opening a signals-store connection no longer fails because another one is writing.**

### Fixed

- **A concurrent open of the security-signals store no longer reports "database is locked".** Each
  open set the store's journal mode, which changes the database file and needs an exclusive lock —
  and SQLite refuses that lock immediately rather than waiting, so no timeout could absorb it. A
  process opening a connection per thread could therefore fail on the open itself. The mode is now
  set on the file rather than on every connection, and the per-connection settings, which need no
  lock, are applied first and always.

## [0.8.2] — 2026-08-31

**[Full detail → `changelog-assets/0.8.2-detail.md`](changelog-assets/0.8.2-detail.md)**

**Colour a diagram by a value set that has an order, and read the result.** An attribute whose values
run from one end to another is now coloured along a gradient rather than from a palette of unrelated
hues, the element-kind colours can step out of the way while you read one, and the legend names element
kinds the way the modelling language does.

### Added

- **A gradient for an ordered value set.** Colouring by an attribute like a maturity level spreads its
  members along a gradient in declared order, so a picture shows which elements are further along and
  not merely that they differ. Choose between a red-to-green gradient and a yellow-to-blue one that a
  red/green colour-blind reader can separate; the choice sits beside the per-member colour pickers and
  previews itself. Setting a member's colour by hand still overrides the gradient.
- **A gradient can run the other way.** `green-red` and `blue-yellow` are offered beside the two
  above, for a scale whose high end is the bad one — a risk band rather than a maturity ladder.
- **An unassessed element is drawn white.** The value a schema declares as its `default` takes no
  place on the scale — it is what appears on something nobody has assessed, and putting it at the
  bottom of a scale would paint an unknown as the worst case.
- **The element-kind colours can be removed while an attribute is read.** A diagram normally shows
  both colourings at once: the attribute's palette on the elements that carry a value, each element
  kind's own fill on the rest. `Element-kind colours → Remove` gives every element the attribute says
  nothing about the same colour as its unset value, so the fill shows one thing. Available whenever a
  colouring is on, beside the legend control.

### Fixed

- **A hand-laid diagram's reference lists can be corrected without resending it.** Pass
  `connection_ids` or `entity_ids` alongside `puml="auto-sync"` and the recorded lists become what you
  passed, with the body untouched. Previously the correction W307 named required restating the whole
  body, which for a hand-laid diagram is tens of kilobytes. A sync that regenerates the body refuses a
  stated set, since that body decides what it records.
- **Saving from a fullscreen diagram's sidebar stays fullscreen.** Editing an element's metadata
  reloaded the diagram, which replaced the canvas and dropped the reader back to the page.
- **The legend names element kinds as the language does** — Application Component, Strategy Grouping,
  Assignment — and a value stream's boxes are named as the stages they are.
- **The legend no longer names a fill that is off the picture.** A diagram whose every element of one
  kind was recoloured by an attribute still got a row for that kind's own colour, sending a reader to
  look for something that was not there.
- **A scale with stops between its ends colours the diagram.** A gradient declaring more than two
  colours was read as declaring none, so nothing on the diagram was coloured and nothing said why.

## [0.8.1] — 2026-08-28

**[Full detail → `changelog-assets/0.8.1-detail.md`](changelog-assets/0.8.1-detail.md)**

**A diagram keeps what you did not ask it to change, and an activity loop is either drawn or refused
with a reason.** The fixes below share a shape: something the product knew was dropped without
saying so — a field, a nested grouping, a returning flow, or a reference no operation could correct.

### Fixed

- **An activity loop whose body branches is drawn.** A retry whose body holds a decision, a fork, a
  partition or a note is now rendered as a loop. So are two loops in sequence.
- **A loop the notation cannot carry is refused, with the reason and the remedy.** Nested loops, a
  body arm reaching a step that belongs after the loop, a loop crossing a swimlane, a return path of
  more than one step, and two flows returning to the same step each say what cannot be drawn and what
  to change. A loop is drawn only when its whole cycle sits in one swimlane, because a loop crossing
  a lane has its way back drawn through the steps it returns past.
- **A diagram rewrite keeps the frontmatter it was not asked to change.** Deleting a model project no
  longer strips a referencing diagram's keywords, groupings, bindings, edge labels, viewpoint, format
  version, hand-layout flag or classification.
- **A nested grouping survives a sync.** A box nested inside another kept its members instead of
  being discarded.
- **A grouping member counts as a reference.** Deleting an entity that a diagram places in a grouping
  is reported before the delete and cleaned up by it, instead of leaving an id pointing at nothing.
- **A diagram's recorded connections can be corrected.** Pass `connection_ids` alongside `puml` and
  the recorded list becomes exactly that — which is how a view re-cut to a narrower scope drops the
  wider view's references without regenerating a hand-laid body.
- **A reference no arrow in the body could reach is reported.** `artifact_verify` names it (W307)
  when an endpoint appears in neither the body nor `entity-ids-used`, and says how to correct it.
- **A group's description can be set after it is created**, through `artifact_group`'s `update`
  action. `rename` now refuses a description and names the action that stores one, rather than
  accepting it and doing nothing.

### Changed

- **Diagram guidance explains how recorded references are decided** — that passing `entity_ids` or
  `connection_ids` with a body states the set, that omitting them reads the body conservatively, and
  why a hand-laid ArchiMate body cannot be read that way. Available through
  `artifact_authoring_guidance`, the write tool's own description, and the diagramming
  documentation.
- **Activity guidance says what a drawn loop may hold** — how a loop is closed, and the three limits
  a repeat imposes.

## [0.8.0] — 2026-08-26

**[Full detail → `changelog-assets/0.8.0-detail.md`](changelog-assets/0.8.0-detail.md)**

**Read a diagram your own way, find what you named, and be told what a picture cannot say.** A
diagram can be coloured and annotated by any attribute for the length of a visit, without changing
it; searching for a title finds it; and several things the product knew but kept to itself are now
reported.

### Added

- **Read a diagram by an attribute.** Colour its elements by any attribute the drawn entities
  declare, and print values alongside them. The reading lasts a visit and is never written to the
  diagram — reload and it is gone.
- **Choose the colours.** A gradient's two ends and every member of a value set are editable with a
  colour picker, for any attribute, with no rule to author first. A download exports exactly what is
  on screen.
- **A legend, drawn into the image.** One control adds a key explaining the notation the diagram
  actually uses — colours, corner shapes, glyphs, relationship lines drawn as the marks themselves,
  and the containment that stands for a relationship where one element is drawn inside another. It
  covers only what the picture contains, exports with the SVG or PNG, and follows the display
  options: colour by an attribute and the legend explains that instead of element kinds.
- **An entity says where it appears** — the documents, diagrams and scratchpads that reference it,
  with links, on its page and through MCP alike.
- **An activity diagram can draw a loop.** A flow that returns to an earlier step is drawn as a
  repetition rather than silently dropped.

### Changed

- **Searching for a title finds it.** An exact title match ranks first across every kind of artifact,
  and a scratchpad is findable by its own name.
- **A scratchpad is a record of its own** in the index, rather than being reachable only through its
  notes.

### Fixed

- **Diagram labels stay legible at every zoom.** Text vanished from the picture at some fit scales.
- **Fullscreen releases the sidebar.** Editing an entity from a fullscreen diagram left the sidebar
  unreachable until the page was reloaded.
- **The sidebar scrolls under the pointer** instead of zooming the diagram behind it.
- **The activity step editor keeps what a diagram declares.** It wrote a step twice when two branches
  met at it, and dropped the edge that closed a loop.
- **Display options appear only where there is something to adjust**, and say what that is.
- **A diagram refresh corrects a reference naming an artifact by a slug it no longer has.**
- **Declared step edges an instance cannot carry are reported (W048)**, as are returning flows it
  cannot express (W049).
- **Two files claiming one identity are refused (E319).** The backend already declined to start on
  this; verification was silent about it.

## [0.7.1] — 2026-08-25

**[Full detail → `changelog-assets/0.7.1-detail.md`](changelog-assets/0.7.1-detail.md)**

**Fixes for cases where the product stated one thing and did another** — a diagram drawing fewer steps
than its model declares, an audit archive silent about the operation that empties it, a preview that
wrote, and findings computed and then withheld from every reader entitled to them.

### Fixed

- **An activity diagram draws every step its model declares, exactly once.** Four causes, from a step
  two branches reach to a graph containing a loop.
- **A declared step the stored body does not draw is reported (W045)** — every rule read the model and
  none the picture; `puml="auto-sync"` answers it.
- **A swimlane header selects its lane**, as an action, a decision and a partition already did — the
  renderer emitted the anchor and the viewer resolved none of it.
- **A decision whose merge edge names its own branch is reported (W047).** It draws that step, and
  everything after it, twice.
- **`connection-ids-used` records the connections a diagram draws, and no others.** An edit replacing
  the body kept the old references, and that surface answers which views show a connection.
- **A relation `connection-ids-used` lists but the body does not draw is reported (W307).** On a
  hand-edited diagram the wrong claim never heals.
- **An `artifact` may be assigned to any technology host.** The table permitted ArchiMate's deployment
  relation into an `artifact` from nothing at all; the aggregation path is still read.
- **A deployment host is drawn as a node whether or not anything is drawn inside it.** A host holding
  nothing fell through to the generic container shape — a volume rendered as a deployed application.
- **A container deployed on more than one host is drawn inside the host a view is showing.** One
  placement was kept per container, by id order, so a narrowed view could lose the container.
- **Replacing the assurance graph is recorded in the audit archive.** `import` and `seed` empty the
  store and appended nothing; one entry now lands in the same transaction.
- **An analysis with no architecture anchor can be given one.** Optional at creation and immutable
  afterwards left no route. Moving or clearing one is still refused (`anchor_immutable`, HTTP 409).
- **A factor judgement cannot be recorded against a basis that was never assembled.** Its digest was
  a hash no reader holding the model would compute.
- **An element inside an analysed controller is no longer reported as unanalysed (W511).** Containment
  carries that finding's control-structure half, not its per-component failure-mode half.
- **Coverage findings reach the API and the GUI.** The exposure filter kept an issue only when its
  subject was an assurance node, and every coverage finding names an architecture element.
- **A constraint answered by argument is no longer asked for evidence of a control.** An
  `alarp-justified` constraint argues that residual exposure is as low as reasonably practicable;
  there is no control whose working could be evidenced.
- **A `format` facet says what it accepts** — the `Source Repository` description called it
  informative while the checker refused values.
- **A tag the sanitiser rejects is shown, not deleted** — `projects/<slug>/model/` had rendered as
  `projects//model/`.
- **The security-findings page renders.** Its route mounted the per-entity view with no entity. It
  lists the assessed anchors instead.
- **Search finds a diagram by its title.** Its four indexed columns ranked equally, so a diagram named
  for the query ranked level with one that merely drew something of that name.
- **A scratchpad note is returned for its own words, and only while it is still a thought.** It
  answered any query its *pad's* title matched, kept answering after a lift, and was dropped outright
  when the two repository roots were merged.
- **A search window belongs to the ranking that filled it.** `/api/search` asked for three times its
  limit and re-cut afterwards, spending the round-robin and the minority-kind floor on unseen rows.
- **`artifact_group` honours `dry_run` for every action.** It defaulted to true and was read by one
  branch of one action; the answer now names `dry_run` and `wrote`.
- **Content filed under a group nothing declares is reported (W046).** An artifact created into an
  undeclared project was absent from everywhere a person browses.
- **A part composed by two wholes is reported (E340)** — this ontology defines composition as
  exclusive and no rule enforced it.
- **A batch commit that cannot carry all of its changes publishes none of them** — a staged change
  outside the managed subtrees was dropped after the write said it wrote.
- **A bound element shows what it corresponds to in the model**, as a link, on every diagram type that
  declares one. Two further consumers read a shorthand the persist path strips, so an ArchiMate
  occurrence lost the entity it redraws: the renderer resolved none, the editor saw none as an instance.

### Changed

- **An ArchiMate grouping is drawn as an open container** — no fill, dashed border — instead of taking
  its domain's colour. It holds other elements, so a fill put a coloured plane behind them.
- **Type checking is deterministic.** `zuban check` reported a type error on roughly four runs in ten
  on an unchanged file: two modules named each other's types. The values now sit in a shared module.

### Known limitation

- A fork whose branches sit in different swimlanes renders with its edges turning against the bar and
  overlapping it; PlantUML's activity layout honours no spacing parameter. And a `step-flow` that
  closes a loop is not drawn — every step of the loop is, which is new, but not the edge back.

### Upgrading

- Nothing to run. A repository whose stored activity bodies have the affected shape starts reporting
  **W045**; `artifact_edit_diagram(puml="auto-sync")` on each named diagram clears it.
- A repository materialised before 0.7.1 holds the older `Source Repository` description; the upgrade
  reports it as an operator customisation and never overwrites it.
- A diagram listing a connection its body does not draw starts reporting **W307**.
  `artifact_edit_diagram(puml="auto-sync")` redraws the edge; removing the entry is right if the
  relation should not be there.
- `arch-repair upgrade` now rewrites the generated `_archimate-*.puml` includes. It never did, so an
  upgraded repository still carried the appearance declarations of whenever it was last initialised.
- On the next `puml="auto-sync"`: a stored activity diagram's lane headers become selectable, and a
  `c4-deployment` view redraws an empty host as a node and rehomes a multi-hosted container.
- An assurance store carries its archive across `seed` and `import`, so the first re-seed after
  upgrading appends an entry. Imports that already happened get none invented for them.
- Three new diagnostics on existing content. **W046**: content under a group its axis does not
  declare — `artifact_group(action="create", target=<slug>)` clears it. **W047**: a decision naming
  its own branch as its merge target — remove the `step-flow` edge or retarget it. **E340**: two
  wholes composing one part, an error that blocks a write — all but one is an aggregation, or wrong.
- `artifact_group` previews by default: a caller relying on `create` writing without an explicit
  `dry_run=False` now gets a report and no change.

## [0.7.0] — 2026-08-17

**[Full detail → `changelog-assets/0.7.0-detail.md`](changelog-assets/0.7.0-detail.md)**

**A document type can now ask for a diagram or another document, not only an entity.** C4 gains the
portfolio altitude above its zoom and a deployment view beside it, and arc42 ships as a template
whose twelve sections say what model content each one expects.

### Added

- **Required and suggested references reach all three vocabularies.** A document type, and a section
  within it, declares terms under `required_connections` and `suggested_connections`. A bare term
  names an entity type, `@class` an element class, `doc:<type>` a document type and
  `diagram:<type>` a diagram type. `doc:@all` and `diagram:@all` mean any of that kind. The
  entity-only spelling is still read, so no schema file has to be rewritten.
- **A term naming a diagram type this deployment does not register is a warning (W159), not an
  error.** The assurance diagram types need the confidential store, and a stored diagram of such a
  type still satisfies the requirement, so a shipped template stays usable on a host that cannot
  create one.
- **C4 System Landscape** — the altitude above a system context. It is scoped by a *set* of systems
  (`_scope_entity_ids`), draws them together with the people and third-party systems around all of
  them, and drills down into the system context of whichever one you click.
- **C4 Deployment** — where one system's containers run. It draws the same containers a container
  view draws, placed on the technology hosting them, so it sits beside the zoom rather than below it,
  and the navigation offers each as a lookup from the other. Hosting is read along ArchiMate's path,
  `technology-node --aggregation--> artifact --realization--> application-component`; a container
  with no artifact is left out rather than given an invented host.
- **A diagram can be bound to several entities at once.** `bindings[].target` accepts `entity_ids`
  beside `entity_id`, which is what a landscape's scope is. A diagram still has at most one
  diagram-level `scoped-by` binding (E405), the plurality is in its target, and an unresolved member
  is **E414**.
- **arc42**, as a document type every repository is scaffolded with: twelve sections in the
  standard's order, each declaring the model content it expects. Only *Architecture Decisions*
  (`doc:adr`) and *Quality Requirements* (`requirement`) require anything, so a skeleton is writable
  the day it is created. Section structure from arc42 by Dr. Gernot Starke and Dr. Peter Hruschka,
  CC BY-SA 4.0, carried on the document type and shown on the create form.
- **`THIRD-PARTY-NOTICES.md` inventories shipped content**, not only dependencies — a new
  "Shipped content" section, generated from `licenses/content.json`.
- **`data-store`, a specialization of `application-component`**, with its own attribute profile:
  source of truth, consistency model, retention, backup and recovery. C4 counts a data store as a
  container, so one the model declares is drawn with the cylinder notation — from the declaration
  rather than from a keyword in the technology string.
- **A grouping is drawn as a C4 group** — a boundary around the elements it holds, rather than an
  element of its own. A group holds one level of abstraction, so members the level does not draw are
  left out, and a group with no drawn members is not drawn.
- **`_direction` on a generated C4 body**, `left_to_right` (the default) or `top_to_bottom`, for a
  view that nests boundaries and hits a GraphViz layout failure.
- **A `format` facet on attribute declarations**, so a value can say what it *addresses*. `uri`
  accepts a reference, absolute or relative; `date` is a calendar date. Both are enforced, and a
  schema declaring a format nothing checks is refused at startup.

### Changed

- **`GET /api/document-types` and the document schemata serve `required_connections` /
  `suggested_connections`** in place of the `*_entity_type_connections` pair, plus `attribution`
  where a type reproduces a third-party template. Repository schema files keep whichever spelling
  they carry.
- **A C4 diagram's navigation carries two axes.** `current_level` orders containment (0 landscape,
  1 context, 2 container, 3 component) and is `null` for a deployment view;
  `deployment_diagrams` and `subject_diagrams` name the other axis in each direction.
  `scope_entity_ids` and `scope_entity_names` accompany the singular fields.
- **A sibling container is drawn with ordinary notation.** Zooming into one container puts the rest
  of the same system outside the frame; the external marker is reserved for software the
  architecture does not own.
- **A dependency edge carries a label only where the label adds something.** Serving and association
  were labelled "uses", which the arrow already says. Flow, triggering and access keep their verbs,
  and an author's `edge_labels` entry is used whatever the type.
- **A C4 view collects a dependency on any part of another drawn element** and raises the edge onto
  the box standing for it. A container whose only relations ran to something nested inside a sibling
  was drawn with no edges at all.
- **A drill-down badge on a container with several component views opens a menu.** Where a container
  is documented one concern at a time, the badge offered no way to say which view was meant.
- **The datatype type catalog reports what each classifier declares itself to be.** Every row
  carried the constant `classifier`, so a repository's own `classifier_kind: primitive` was
  indistinguishable from a structured type. The `kind` filter selects on the declared kind,
  `primitives` lists the built-ins then the repository's own, and the picker offers one beside
  `String` and `Integer`.
- **An authoring input honours a declared format and the declared bounds.** A `date` attribute gets
  a date control, a `uri` attribute a hint and a check, and `minLength`, `maxLength` and `pattern`
  now report — they were served and bound to the control and shown by nothing.

### Fixed

- **An entity-type requirement is no longer satisfied by a linked document or diagram.** The reading
  behind it reported every linked artifact's `artifact-type`, so a linked diagram contributed the
  literal type `diagram` to the set an entity term was matched against.
- **Promotion refuses a selection that would leave a required *document* or *diagram* reference
  dangling**, and names the artifact — as it already did for a required entity. The engagement and
  enterprise schema comparison also compares document-level terms, which it had never done.
- **A diagram whose layout crashes is refused (E350) rather than written**, from every write path.
  An edit used to answer `valid: true` over a picture that was a stack trace. The previous good
  render is kept.
- **No edge is drawn onto a C4 boundary.** A boundary is not an element and cannot be an endpoint of
  a relationship, which holds for the scope wrapper, a group and an occupied deployment node alike.
  The containment is still recorded; only the arrow is declined.
- **A viewpoint result past the renderer's entity ceiling says so on screen**, with the counts and
  what to use instead. The refusal reached the page as a generic failure message.

## [0.6.0] — 2026-08-16

**[Full detail → `changelog-assets/0.6.0-detail.md`](changelog-assets/0.6.0-detail.md)**

**A picture now says what the model says.** Colour and corner shape are declared by the
meta-ontology and drawn the same way everywhere. A graph shows every relationship among the
elements it draws, with a filter — built from the same declarations — to keep that readable.
Three renderers stopped losing content that the source contained.

### Added

- **Colour and corner shape are declarations.** The meta-ontology states one colour per domain and
  assigns each corner style — square for structure, rounded for behaviour, cut for motivation — to
  the element classes its types already carry. Borders and container tints derive from the declared
  colour. Every surface draws from that one statement, so an element looks the same in a rendered
  diagram and in the graph explorer, and a second meta-ontology brings its own palette and
  categories without code changes.
- **`GET /api/ontology/element-appearance`** answers colour per domain and corner style per entity
  type, resolved, so a client renders without knowing the class vocabulary.
- **`GET /api/ontology/classification-levels`** answers how elements and relationships are
  classified, keyed by concept kind, with every level id an opaque string.
- **`GET /api/connections/among`** answers the connections whose endpoints are both in a set of
  entities.
- **A filter for graph exploration**, built from the levels the meta-ontology declares and the graph
  you have loaded. Values are grouped by what they classify and offered only where the loaded graph
  actually has them, so the choices follow exploration. Excluding an element takes its relationships
  with it, and excluding a relationship type removes the elements it leaves with nothing to show —
  except one that had no relationships to begin with, and except the element being explored. The
  collapsed control reports what it is hiding — `Filter · 1 excluded · 22 of 27 shown` — and the
  selection lives in the address, so a filtered graph is a link. A meta-ontology declaring a
  different chain is offered its own levels under its own labels, with no code change. A level's own
  exclusions are offered alongside what is present, so filtering is undoable one value at a time.
- **The graph viewport has the chrome a diagram's has**: fullscreen, a docked sidebar, a floating
  toolbar, blank-space deselection, and a snapshot of the current frame as SVG or PNG through the
  download menu a diagram already carries. Spacing means something in every layout, each frames
  itself, and free exploration opens in radial.
- **A collaboration gathers the roles that participate in it.** Assignment states allocation and
  association states a link; neither states membership.
- **The declarations a legend reads**; the legend itself is not in this release.

### Fixed

- **A filtered graph keeps what is reachable from the element being explored.** A cluster with no
  path back was drawn one ring beyond the farthest connected element.
- **A C4 container or component diagram draws the system's own services inside it**, not with the
  external-system notation.
- **A diagram whose grouping boxes nest can be read back**; it answered its own request with a 500.
- **Deleting a connection reconciles every diagram that draws it**, whichever way that diagram
  spells the connection's endpoints. Reconciling a diagram also names the relations it leaves
  undrawn: a relation added between two elements it already draws no longer goes unreported.
- **The graph's download control has an accessible name.**
- **The graph explorer draws every relationship among the elements it shows.** What is drawn no
  longer depends on the order you expanded in.
- **An `alt`/`else` guard keeps its first word.** Multi-word guards on sequence diagrams were
  written into the source in brackets, which PlantUML reads as link syntax, so `features computed`
  rendered as `computed`. Single-word guards were unaffected, which is why this went unnoticed.
- **A fork's branches end at the join.** Activity diagrams walked every branch to the end of the
  graph instead of stopping where the branches converge, so everything after the join was repeated
  once per branch and nested forks multiplied it. The continuation is drawn once.
- **Every relationship is drawn with the line style it declares.** `archimate-access` declared a
  dotted line and drew a solid one; twelve further types across the assurance and datatype modules
  declared nothing and drew something else. The declaration and the instance are now derived from
  one another and held equal by a gate.
- **The relationship macros a diagram body may call are generated from the ontology.** Nine of
  twelve ArchiMate relationships had one; a body calling another drew nothing.
- **A diagram takes the colours, corners, glyphs, line styles and label width the renderer states
  today.** A body carries its own copy so the `.puml` renders on its own, and that copy was
  refreshed only when the whole picture was regenerated, so a diagram whose content had not changed
  went on drawing the palette it was authored with. The header is refreshed on every edit, and a
  check reports any diagram that disagrees.
- **A scratchpad's version is the store's.** A client omitting the in-document version drove the
  stored version backwards, after which two writers could each overwrite the other indefinitely
  without either being detected as stale. A save that stores what is already stored is no longer a
  write, so a drag too small to move anything leaves no modified file and invalidates nobody's
  token.
- **A frame's declared domains survive being edited.** Reading a scratchpad and handing it back —
  which the canvas does on every save — erased what each frame declared, so a frame's type picker
  stopped narrowing.
- **A matrix keeps its axes when its body is edited.** Upserting a matrix through the write path
  dropped the entity axes and the connection-type configuration, which no caller could restate.
- **A matrix's axes must name entities that exist**, and its links must resolve. Both are now
  verified.
- **An FMEA factor's justification can be read back.** The rationale a judgement is refused without
  was recorded and then unavailable through every read surface.
- **Relationship markers at the source end are visible.** Graph edges stopped short of the target
  only, so composition and aggregation diamonds and the assignment ball were drawn underneath their
  own node.
- **A custom primitive resolves the same way every time.** Where two share a label, resolution
  followed dictionary order and could refuse a reference an enterprise declaration satisfies.

### Changed

- **Diagram colours.** Every ArchiMate element's fill, border and container tint changes with the
  new declaration. Nothing about a model changes; the pictures are re-rendered.
- **What a document's prose refers to has one reading.** Four readings of the same markdown link
  disagreed; the one in the cascade-delete preflight could not see a link into a section, so a
  document linking to part of an entity was invisible to the check that finds what a deletion
  breaks.

## [0.5.4] — 2026-08-13

**[Full detail → `changelog-assets/0.5.4-detail.md`](changelog-assets/0.5.4-detail.md)**

**Containment survives the picture.** An element drawn in two containers no longer loses one of
them, and a containment the notation cannot nest is drawn as the relation it is.

### Fixed

- **An element with two containers is drawn once, and the containment that cannot be nested is drawn
  as an arrow.** PlantUML containment is a tree: a second `as ALIAS` is read as a *reference* to the
  element already declared. So an element aggregated by two parents was built inside the first, the
  second container rendered **empty**, and that containment left the picture — while `artifact_verify`
  accepted the body, because every id in it still resolves. The duplication was recursive: a
  twice-parented element took its whole subtree with it. Nesting remains the default, and what cannot
  be nested is now drawn as its own typed arrow.
- **A containment cycle no longer empties a diagram.** With A aggregating B and B aggregating A,
  every element counted as nested and none was left to declare, so the generated body held no
  elements at all. An element aggregating itself did the same.
- **Composition and aggregation draw their ArchiMate diamond** where nesting cannot draw the
  containment — a second parent, a cycle, or a member an authored group has claimed. Both types
  declare a diamond in `notation` and both spelled `puml_arrow: "-->"`, so the graph canvas drew the
  diamond and the diagram drew an anonymous arrow. `notation` is now honoured by every ontology
  loader rather than the ArchiMate one alone, which is why `dt-aggregation` and `dt-composition` drew
  their diamond in a diagram but not in the graph.

### Added

- **`artifact_verify` refuses a body that declares an alias twice (E318).** An error rather than a
  warning: PlantUML reads the second declaration as a reference, so the container it opens renders
  empty and the containment it draws is lost with nothing to see. Scoped to bodies written in the
  element-declaration vocabulary — a diagram type that owns its entity types carries prose that no
  reading of `as ALIAS` can tell from code.

### Changed

- **One insertion of a direction into a PUML arrow token**
  (`application.puml_arrow_tokens`), replacing three that had each been written against the arrow
  forms in use at the time. All three left the containment forms `o--` and `*--` undirected, so a
  composition or aggregation arrow lost its layout rank on both the render and the layout-optimiser
  paths.

## [0.5.3] — 2026-08-12

**[Full detail → `changelog-assets/0.5.3-detail.md`](changelog-assets/0.5.3-detail.md)**

An ArchiMate view that draws a junction could not be authored. Nothing changes an API or a contract.

### Fixed

- **A diagram body may decorate a declaration, and the diagram it writes still verifies.** A junction
  is drawn as a coloured circle (`circle " " as JNA_x #252327`), and the reader that derives
  `entity-ids-used` required the alias to *end the line* — so the junction was dropped from the
  frontmatter while the verifier, resolving drawn aliases another way, refused the diagram for omitting
  it (**E315**). Not a junction problem: a coloured `rectangle` failed identically, and the renderer
  itself appends a colour for any entity carrying a specialization notation. Two latent defects went
  with it — a coloured *container* declaration was read as neither container nor leaf, losing its
  nesting, and a coloured grouping-open lost its label.
- **`artifact_create_diagram` no longer discards an `entity_ids` passed alongside a `puml` body.** It
  routed on `entity_ids and not puml`, so ids the caller named were silently dropped in either id form,
  and nothing said the diagram could not verify. Membership is now honoured and merged with what the
  body infers.

### Changed

- **One reading of what declares a PUML alias** (`application.puml_alias_declarations`), replacing five
  that disagreed about trailing decorations, about whether a hyphen belongs to an alias, and about
  whether quoted prose can look like one. The tolerant reading already existed in one of the five.
- **Every syntax this project reads now has a registered owner**
  (`tests/architecture/test_each_syntax_has_one_reader.py`). The same class of defect had been fixed
  three times, each as an instance with its own test, and between them they enumerated nothing — so a
  fourth had nowhere to be a missing row. Four syntaxes are registered, and the register immediately
  found eight second readers of the connection-declaration section — the syntax every connection in
  the model is written in. **Three are converted here**: the verifier's shape check no longer accepts a
  header its own parser declines, and two more stop hand-rolling the multiplicity stripping the parser
  already does. Five are exempt, shrink-only and each with a reason — three *rewrite* files (cascade
  delete, promotion retarget, cleanup) and need primitives the owner does not expose yet.
- **One reading of how a connection may be named**, and the register found the worse half of it. Three
  functions parsed `source type → target` into a three-string tuple, and two of them had **target and
  type transposed** — a caller moved between them would have swapped the fields with nothing to catch
  it, since both type-check and both read correctly. They also disagreed on `split` versus `rsplit` and
  on stripping. `artifact_id.parse_connection_reference` now answers a `ConnectionReference` record, so
  the transposition is unspellable rather than merely fixed.
- `AGENTS.md` states the rule the register serves: name the owner before writing a parser, and where the
  project both writes a syntax and reads it back, test the pair — over what the syntax permits, and
  verified against the old behaviour before it is trusted.

## [0.5.2] — 2026-08-12

**[Full detail → `changelog-assets/0.5.2-detail.md`](changelog-assets/0.5.2-detail.md)**

Nothing here changes an API or a contract. Two observable behaviours do change, both about what the
product does when something it depends on goes away: a stdio bridge whose backend stopped now answers
and exits instead of hanging, and a backend's log is bounded instead of growing without limit. Every
item was reproduced before it was fixed.

### Fixed

- **A stdio MCP bridge whose backend goes away answers its pending calls and stops.** Measured before:
  a `tools/list` issued after the backend stopped got **no answer for 45 s** and the bridge was still
  running — no reply, no error, no EOF, so a client had nothing to react to. That is the five-hour park
  observed live. Measured after: a JSON-RPC `CONNECTION_CLOSED` (-32000) naming the reason, in 10 ms,
  then exit status 3 so the client relaunches a bridge that re-runs its health and workspace-identity
  checks. The reported cause was wrong about the mechanism — the transport failure never reaches the
  read stream — which is why the reproduction came first.
- **A fetch against an unreachable remote is deferred instead of retried every minute.** Doubling from
  the poll interval to a ceiling of half an hour, and one success clears the record. Twenty minutes of
  a failing origin costs five attempts rather than twenty, and git's stderr is carried once per episode
  instead of six lines a minute — 7.3 MB of one identical failure was observed on an instance whose key
  needed an agent.

### Changed

- **The backend log is bounded.** Past `backend.log_max_bytes` (16 MiB) it rotates, keeping
  `backend.log_generations` (3) as `backend.log.1` … `.3` — at most 64 MiB, where before it reached
  **62 MB over 491,225 lines** and had to be truncated by hand. Only a backend whose own stdout *is*
  the log rotates it, so a foreground run on a terminal keeps its console.
- **A request is logged once, not twice.** uvicorn's access line was the third line per request and
  carried the least — no duration — so it is off. The register that measures which operations the
  running application has executed reads both formats now, because its history is all in the old one.
- **`tests/architecture/` runs in 42 s again, not over ten minutes.** The retired-route scan was
  reading 841 MB of istanbul coverage output that had appeared in `tools/gui/.nyc_output`.

### Model

- **`FMD@1785065977`'s occurrence judgement is re-recorded with the right date** — its rationale put
  the analysis baseline at 2026-08-26 where the baseline is 2026-07-26. Value unchanged at `unlikely`,
  same basis digest, revision 1 retained; the prior text's unreproducible commit count is dropped
  rather than repeated.

## [0.5.1] — 2026-08-11

**[Full detail → `changelog-assets/0.5.1-detail.md`](changelog-assets/0.5.1-detail.md)**

Nothing here changes an API, a contract, or observable behaviour.

### Fixed

- **A malformed `local:` in `arch-workspace.yaml` is refused by name instead of crashing.** A bare
  `local:` key, a list or a mapping raised an unhandled `TypeError` at startup; it now reports
  `ERROR: <label>.local must be a non-empty string`, as every other mistake in that file already did.
  An empty string is refused too — `Path("")` resolves to the workspace root.
- **`assurance_list_vulnerabilities` reports one `assessed_entity_id` per entity.** The entity-scoped
  read echoed the caller's argument while the unscoped read reported the stored canonical id, so
  joining the two result sets on that field matched nothing. Both now report the stored id.
- **A killed render no longer leaves a `tmp*.puml` in the diagram catalog.** Cleanup ran in a `finally`,
  which a SIGKILL or OOM kill skips; each render now discards scratch files older than 300 s first.

### Changed

- **One loader parses all YAML** (`domain.yaml_documents.parse_yaml`), using `libyaml` where the
  install has it and falling back to the pure-Python loader where it does not. 77 call sites chose the
  slow loader independently. Measured: 9.5× on this repository's YAML corpus, 2.73× on a full
  verification pass (516 ms → 189 ms); 0 of 1,514 stored documents parse differently.
- **One definition of the frontmatter block** (`domain.repository.frontmatter`), replacing fourteen that
  disagreed — the verifier and the document write path held the two loosest, so a file could be
  verified under one delimitation and rewritten under another. The surviving reading is the most
  tolerant of the fourteen: CRLF, trailing whitespace on either fence, and a closing fence that may end
  the file. Measured: across 975 files the old readings disagree on zero, and all agree with the new one.
- `_DEFAULT_PASS_WORKERS` stays 1, for a re-measured reason. The 63 s pass its justification cited is
  now 0.19 s: single acquisition removed the re-reading (200,574 YAML documents → 1,472; 982,904
  `realpath` calls → 3,392), so there is no pass left to divide.
- **Coverage measures what it gates.** `.vue` files leave the unit-coverage population — v8 measures a
  component's compiled render function while the E2E flag measures its source through istanbul, and the
  two disagree about line numbers. Frontend coverage reads 53.0% → 68.3% once they stop double-counting,
  and `src/ui/components` and `src/ui/views` turn out to be at 95.8% and 92.1% rather than 18.7%. Every
  frontend directory now carries a floor, and the backend ratchet moves 74 → 85.
- `tools/gui/package-lock.json` records the current version; it had read `0.3.0` since that release.

## [0.5.0] — 2026-08-10

**[Full detail → `changelog-assets/0.5.0-detail.md`](changelog-assets/0.5.0-detail.md)**

Supersedes 0.4.0. No GitHub release exists for 0.4.0 and none should.

### Changed

- **BREAKING — `artifact_submit_for_review` takes `dry_run`, defaulting to `true`.** The bare call now
  reports the branch it would push and pushes nothing. **Pass `dry_run=false` to submit.**
- **Deselecting a diagram entity: clicking the same entity no longer clears the selection.** Click away
  from any entity, connection or sub-part to clear. Applies to every diagram view. Panning unaffected.
- `destination` is imported from the domain by every contract that declares it. The file reader heals
  an unrecognised value to `undecided`; the request boundaries reject one, against the caller's own
  rows only.

### Added

- Fullscreen diagram views keep their sidebar: it moves inside the fullscreen element and animates in
  on selection, out on deselection. Honours `prefers-reduced-motion`. Entering fullscreen no longer
  remounts it.
- `analysis_id` on `assurance_stats`, `assurance_coverage`, `assurance_risk_register`,
  `assurance_stpa_complete`, `assurance_cast_complete` and `assurance_grc_complete`. Omit it for the
  whole store. Scoping is by node; edges follow their endpoints.
- Typed request contracts for the scratchpad delta body, the whole-document body, and the MCP write
  tools' parameters.

### Fixed

- A scratchpad holding an unrecognised `destination` is readable again.
- Four diagram types were not exercised in CI; their suite is no longer parametrized over
  environment capabilities.
- `assurance_scan_ai_candidates` now reads `artifact_id` / `artifact_type` / `summary` as well as
  `entity_id` / `entity_type` / `description`, so arch-repo-read output yields identified candidates.
- A `src/domain/**` coverage floor and an IPv4/IPv6 bind mismatch.

### Notes for maintainers

- MCP tool returns remain `dict[str, object]` with an open `outputSchema`.
- Four tools take no parameters by design, recorded in a two-way register: `assurance_store_status`,
  `artifact_help`, `assurance_security_stats`, `assurance_verify`.
- MCP tools named literally in tests: 69 → 86.

## [0.4.0] — 2026-08-10

**[Full detail → `changelog-assets/0.4.0-detail.md`](changelog-assets/0.4.0-detail.md)**

**Somewhere to think before anything is typed.** The typed model asks a contributor to name an
element type before they have decided anything, and that question is the wall this removes.

### Added

- **A scratchpad tier.** Notes and links on one canvas with four labelled frames, no ontology
  involved: a note needs only a title, and which frame it is in is where it sits. The canvas saves
  at most once a second after editing settles, so the endpoint sees a save and never a drag.
- **Refinement, one level at a time**, down the meta-ontology's own classification levels — which
  `classification_levels` now lets a module declare rather than every consumer hard-code. Or bind a
  note to an element the model already has, and it takes that element's type.
- **A link carries its verdict.** A refusal at the level relationships are keyed on (**E126**) blocks
  a lift; a specialization narrowing (**W128**/**W129**) warns. A refusal leads with *Reverse the
  link* when the reverse is the permitted one.
- **Lift, preflighted.** A selection becomes ordinary verified model content through the same write
  path as any other authoring, into a model-project chosen **per frame**. The dialog says what would
  be created, what is refused and why, what is already in the model, and which links reach outside
  the selection; a refusal blocks the whole lift, because the write is one transaction. A lift never
  writes back, so a second one creates only what is new. Documents are a destination too, and a lift
  can draw a view of what it made.
- **Nothing is permanent until it is lifted.** A note, a link or any refinement can be taken back on
  every surface. Removal never retracts model content: deleting a realized note leaves the entity.
- **`PATCH /api/scratchpads/{id}` and `scratchpad_edit` change a scratchpad by delta** — the same
  write as `PUT`, at a payload proportional to the edit rather than to the canvas. A patch is a merge
  patch: a key left out keeps its stored value, `null` clears it, an unknown id creates the row.
- **Scratchpad notes are searchable**, and rank below model content, documents and diagrams — a note
  is a half-formed thought and an entity is a commitment. A hit opens the canvas it sits on.
- **Focus mode**, and a canvas operable without a pointer: the notes layer is a real multi-select
  listbox, every gesture has a key, and what is selected is announced rather than only drawn.
- **Seven MCP tools and seven REST operations, held equal by a parity test.** The scratchpad is the
  lowest-barrier surface, so a human-only version would make the one place newcomers start the one
  place an agent cannot help.
- **A diagram can fill the screen**, from a control beside Reset, and Esc gives the page back. The
  view is re-framed against the space it gains and the space it loses.

### Fixed

- **A diagram can be dragged by the boxes on it.** Panning was declined outright wherever the press
  landed on something selectable, so a dense view could only be moved by its auto-created grouping
  boxes. Travel now separates the two gestures: a press that stays put selects, a press that moves
  pans and does not also select what it started on.
- **A C4 element is selectable again, and its drill-down badges are back.** The write path strips
  `entity_id` from every item because the `bindings` block is what disk holds; nothing put it back
  for the three readers that need it, and every test built its fixtures with the shorthand present
  — describing a shape no persisted diagram has ever had.
- **A render that fails is reported as a failure.** A PlantUML crash was returned as
  `valid: true` with the stack trace filed under warnings; it is now an **E350** error. The hidden
  ordering chains that caused the crash are dropped above 24 boxed members, and `puml="auto-sync"`
  refuses an edit that carries anything else rather than silently discarding it.
- **A network stall stops being reported after the network returns.** A failed fetch was cleared
  only by a poll that reached a fully grounded state, so one timeout stayed visible across every
  later healthy poll.
- **An ArchiMate box is no longer as wide as its widest unwrapped label.** All seven `archimate-*`
  types emitted no `skinparam wrapWidth`; on one diagram 2545×798 became 1671×952. All 32 committed
  diagrams were re-rendered and every one still lays out.
- **Every diagram-owned type now says how to author one.** Guidance described the schema of
  `diagram_entities` and said nothing about the authoring protocol, which had to be
  reverse-engineered from an existing `.puml` — silently, since the diagram still rendered.

## [0.3.1] — 2026-08-08

**[Full detail → `changelog-assets/0.3.1-detail.md`](changelog-assets/0.3.1-detail.md)**

**Nothing the product serves changed shape.** A cold verification no longer takes the backend with it.

### Fixed

- **A whole-repository verify no longer blocks every other request for its duration.** It held the
  workspace gate for the whole pass and ran on the event loop; it now reads under exclusivity (192 ms
  for 880 files) and evaluates outside it. Identity p95 during a pass went from 5.9x idle to 1.5x.
- **Verification could deadlock a promote or a cascade-delete**, which verify while holding the
  non-reentrant write gate. A full pass reached from the incremental path also swept the tree twice,
  recording files as verified at contents they never held. A waiting writer was unreachable under
  sustained reads, and lock ownership was mirrored in a thread-local that offloading invalidates.
- **A second backend on one machine served its MCP tools from the *first* workspace's repository**,
  while reporting its own roots on `/api/backend-identity`: the MCP layer resolved its default
  repository from where the code lives, not from what the backend serves, so reads, writes and
  deletes could land in a neighbour's model. Only multi-workspace deployments were affected.
- **A diagram no longer draws a domain box for a domain an authored grouping emptied**, which a
  grouping spanning several domains leaves behind for each domain it draws from.

### Changed

- **`artifact_verify` refuses an unconfirmed full pass** in milliseconds, naming which of four
  conditions requires it and how many files it would read; pass `confirm_full_pass=true` or set
  `ARCH_MODEL_VERIFY_MODE=full`. A concurrent pass is refused, not queued; a cancelled one leaves no
  state. It **verifies one file at a time now** — the pool cost 4x the wall clock and 4.4x the CPU
  for the same files; `ARCH_VERIFY_WORKERS` opts back in.

## [0.3.0] — 2026-08-08

**[Full detail → `changelog-assets/0.3.0-detail.md`](changelog-assets/0.3.0-detail.md)**

Several workspaces can now run on one machine without reaching into each other. An entity can be
drawn more than once on a diagram and connected differently in each place. And `arch-repair upgrade`
repairs references that name an artifact by a name it no longer has.

### Added

- **A diagram can draw an entity more than once and connect each instance differently.** Each drawing
  gets its own row in Included Entities, with its own connections and its own related-entity list. A
  relation may be drawn once per pair of drawings, so a cluster duplicated to keep arrows untangled
  reads as a complete unit in each copy. Existing diagrams are unaffected.
- **Diagrams can draw labelled boxes the model does not hold, and the boxes style themselves.**
  `authored_groupings` reaches `artifact_create_diagram`, `artifact_edit_diagram`, the REST write
  routes and a Groupings panel in the GUI; the key rendered before but was reachable only by
  hand-editing the file. The look is derived from the members. A member may name an occurrence id, so
  an entity drawn twice sits in a different box each time, and boxes nest.
- **`arch-repair upgrade` respells references that name an artifact by a former slug** — in
  repository files and in the confidential store's architecture references. Dry-run by default,
  `--commit` to apply; both steps decline where a stem has two current spellings rather than guessing.
- `--workspace` / `ARCH_MCP_WORKSPACE` for the MCP bridges, for clients that cannot set a working
  directory. A bridge with no backend of its own exits with the reason instead of attaching to one
  that is not its.
- **A goal realized through the goals it aggregates is no longer a gap.** `motivation-coverage` now
  declares the whole-part edge it composes over (`rollup`), so an aggregate carries its constituents'
  obligations instead of one of its own, at every level.
- **`assurance_guidance` teaches the five UCA guidewords the software applies**, and says why the
  Handbook's second is split in two. New topic `stpa-loss-scenarios` covers the step that had no
  guidance at all. Every STPA answer states how its six step numbers map onto the Handbook's four.

### Fixed

- **`arch-backend --daemon --port` could fail to start**, because the daemon matched its own launcher
  as an instance already serving that port. Startup now waits for the process to begin serving rather
  than for a fixed number of seconds, so a large repository's first index build no longer times out.
- **A preview now shows the diagram the write will save.** Authored groupings reached both writes and
  never the preview, and the two rendered different input, so a box was invisible until saved.
- **Six further fixes**, each with its own section in the detail file: connection ids minted from a
  hyphen-free alphabet, so a composite id no longer splits in the wrong place; AND/OR junctions no
  longer a dead end for tracing (`RJ3`); a junction refused a relationship its participants could not
  hold (**E128**/**E129**); a diagram naming an artifact by a former slug reported
  (**W305**/**W306**); a batched rename rewriting its referring files, as a single-entity rename
  always did; and `entity_ids` on `artifact_edit_diagram` setting what the diagram draws, as it
  always has on create.
- **A rename now reaches the confidential assurance store, when it is unlocked.** A registered
  follower retargets the stored references, matching on the stem so an older spelling heals too. A
  locked or unconfigured store means no failure.
- **A batch item carrying a field its operation does not accept is refused, not performed
  differently.** An item passing `mode: "remove"` had that field ignored, ran as an update, and
  reported `wrote: true` for a removal that never happened. Every op declares its accepted fields.
- **"Browse" no longer carries a diagram type into the entity browser as a filter.** Arriving from a
  diagram page set the entity-type filter to a value no entity matches, showing an empty list.
- **A grouping's realization now reaches its members, as a visible inference** carrying
  `diagnostic_code: potential_realization` — a relationship of a whole only potentially holds of each
  part (`PDR12`). An empty grouping still realizes nothing.
- **A client reaches the backend serving its own workspace, or none.** Endpoints are chosen by what a
  backend reports serving (`GET /api/backend-identity`), not by which port answers.
- **`arch-write-cli` refuses to write** to a backend that does not serve the `--repo-root` it was
  given, rather than trusting a recorded port another instance may have taken over.
- **`arch-assurance unlock` authorizes only this workspace's backend.** Addressed by port, it could
  reach a neighbour's — one workspace's unlock ceremony granting access to another's store.
- The GUI dev proxy and the browser suite follow `ARCH_BACKEND_PORT`, so developing against a second
  workspace no longer renders the first one's model.

### Security

- **Five advisories closed before release** — `cryptography` to 50.0.0, `nanoid` to 3.3.18,
  `dompurify` to 3.4.13, and `js-yaml` to 3.15.1 and 4.3.1. Two arrived as dependency PRs; the
  other three are transitive and had none, so `js-yaml` needed an override scoped to
  `@redocly/openapi-core` rather than a global pin, which would have broken `nyc`'s 3.x
  requirement. Both audit surfaces report clean, and the product's own supply-chain ingest was
  re-run against live OSV data for the backend and the GUI — 114 and 384 components, no findings.

### Breaking — what you must change

- **`artifact_bulk_write` answers with one object for the batch, not a list of items.** Read
  `payload["items"]` where you read the list. New `return_mode` defaults to `'summary'` (only items
  with a warning or error); pass `return_mode='full'` to keep the previous per-item detail. The batch
  states `operation_id`, `counts`, `item_count`, `failed_count`, `committed` and `refs` once instead
  of repeating them per item, so correlating an alias to its id no longer depends on input order.

## [0.2.1] — 2026-08-04

**[Full detail → `changelog-assets/0.2.1-detail.md`](changelog-assets/0.2.1-detail.md)**

**Nothing the product serves has changed** — no API, no payload, no behaviour. `0.2.0` was tagged
against a CI run that then went red; this release carries the fixes and closes the gap that let it
happen.

### Fixed

- Three defects in tests and build configuration: a frontend coverage floor that was no longer
  enforced, a dev-proxy test that bound one address and connected to another, and an index-close test
  failed by connections other tests had leaked.

### Quality

- `AGENTS.md` now names every gate CI runs, and a fitness function fails when `ci.yml` gains one it
  does not. Nine were missing — including `npm run test:coverage`, which is the only command that
  applies the frontend coverage thresholds.

## [0.2.0] — 2026-08-03

**[Full detail → `changelog-assets/0.2.0-detail.md`](changelog-assets/0.2.0-detail.md)** ·
**[Route map → `changelog-assets/0.2.0-route-map.md`](changelog-assets/0.2.0-route-map.md)**

The release makes the REST surface something you can generate a client against and trust: every
response body is a declared, closed contract, every operation is addressed by one canonical path, and
one error vocabulary covers REST and MCP alike. That consolidation is what the breaking changes buy —
**there are no aliases and no redirects**, so every consumer moves once, here. Persisted local data is
migrated non-destructively; nothing else is.

### Added — typed bodies and a navigable contract

- **Every response body is a closed, declared model.** No operation publishes an untyped body any
  more: the 69 that answered `additionalProperties: true` behind a shared placeholder are gone, and
  the ledger that tracked them is empty. A body the contract does not describe now fails on the server
  rather than reaching a client that was promised otherwise. The open maps that remain are *named*
  fields whose keys are repository or module data — `attributes`, `properties`, `extra`,
  `display_blocks`, `metadata` — each rostered with its reason.
- **The OpenAPI document is an oracle you can build against.** It is generated from those models, and
  the frontend's own decoders are held against it every commit, so a generated client and the server
  cannot drift apart silently. `operationId` is stable across this release's renames, so a client keyed
  by operation id needs only the new paths.
- **`/docs` is navigable.** Every one of the 166 operations carries exactly one tag — 59 had none, so a
  third of the surface sat under "default" — and the assurance surface subdivides into six sections.
  `/docs/architecture` and `/docs/assurance` render the same document filtered, with
  `/openapi/{section}.json` beside them. The contract itself is not split: one document, one client.
- **Every response carries `X-Request-ID`**, echoed from the request when supplied; every error
  response carries `Cache-Control: no-store`.
- **The document's version is the package version.** It read `0.3.0` against a `0.1.0` package, so a
  client pinning the document version was pinning a number nothing produced.

### Breaking — what you must change

- **79 routes are renamed.** `operationId` is unchanged across the renames, so a generated client keyed
  by operation id needs only the new paths. The route map lists every one with its replacement.
- **Every error body changes shape.** `detail` is an object, not a sentence:
  `{"detail": {"code", "message", "details", "request_id"}}`, with `code` a closed vocabulary.
  **Anything parsing `detail` as a string must change** — including on the assurance surface, which had
  an error vocabulary of its own, so a client branching on `detail.code` fell through on every refusal
  it made.
- **Partial updates are `PATCH`, whole-resource replacements are `PUT`; `POST …/edit` is gone.**
  Deletions return `204` with no body — except a dry run, which returns `200` with its envelope.
- **Four operations split or collapsed** and so cannot appear as renames: `GET /api/ontology` became
  `…/classification` and `…/pairs`; the four `*-complete` endpoints became one method-discriminated
  `…/completeness`; `POST /api/assurance/security-snapshot-delete` became two addresses; the unscoped
  FMEA matrix is gone.
- **An assurance node is created inside its provenance analysis**, and provenance is mandatory.
  Participation is an idempotent relation on `…/participating-nodes/{node_id}`, not a collection post.
- **A concept's specializations are one field.** The scalar `specialization` is gone from every response
  and every write input; `specializations` is the ordered set (ArchiMate §15.2 permits several). Send
  `["x"]` where you sent `"x"`, `[]` to clear; read `specializations[0]` where you read the scalar. The
  on-disk frontmatter key keeps its singular name and its scalar-or-list value, so **no repository
  migration is needed**, and the `?specialization=` selector on `GET /api/entity-schemata/{type}` is a
  different thing and unchanged.
- **`assurance_create_node` requires `analysis_id`**, and MCP execution errors now report the REST
  error vocabulary — one word per failure across both surfaces.
- **`dry_run` defaults to `true` on every write.** The three document routes and
  `DELETE /api/viewpoints/{slug}` defaulted to committing; they now plan. Pass `dry_run: false` (body)
  or `?dry_run=false` (query) to commit, as the other 25 operations always required.
- **Document writes answer 404 for an absent artifact and 400 for a malformed payload**, not 500.
- **`POST /api/identifiers/allocate` no longer accepts `owner_kind`.** It was in the schema, hard-coded
  by every caller, and read by nothing. `diagram_type` and `entity_type` remain required.
- **A rejected viewpoint parameter's `message` no longer carries a retired code word.** Branch on
  `detail.code` and read the parameter from `details.field_errors[].field` (`path` on MCP).
- **`arch-gui-server` is gone.** It raised `ModuleNotFoundError` on any invocation; use `arch-backend`.

### Fixed

Eleven defects, every one reachable in ordinary use and invisible to the gates that existed when it
shipped; all eleven are listed in the detail file. The two that affect deployments rather than the
UI: **security-signal ingest refused every anchor unless the server ran from its workspace
directory** (any deployment configuring `ARCH_REPO_ROOT` without a workspace config — a mode the
shipped container supports), and **a domain card on the Home page opened the last-browsed project**
rather than the repository-wide list its count was computed over.

### Quality

Every REST operation and every MCP write tool is now exercised over its own transport, against a
disposable repository and a disposable confidential store, and the register that tracked
never-requested operations is empty — the reason to trust a release which renames 79 routes.

## [0.1.0] — 2026-07-29 — first public release
- Typed, git-versioned architecture repository (ArchiMate 4) with GUI, REST, and MCP surfaces
- Two-tier engagement/enterprise model with reviewed promotion (plan-time closure, git-transactional rollback)
- Generated diagram catalog with authored-grouping preservation and manual-layout protection
- Confidential assurance tier (STPA/CAST/GRC/FMEA/GSN) on an encrypted store with tamper-evident history
- Viewpoint query engine with diagram/matrix/table representations

[0.14.2]: https://github.com/mbauer83/architectonic/compare/v0.14.1...v0.14.2
[0.14.1]: https://github.com/mbauer83/architectonic/compare/v0.14.0...v0.14.1
[0.14.0]: https://github.com/mbauer83/architectonic/compare/v0.13.0...v0.14.0
[0.13.0]: https://github.com/mbauer83/architectonic/compare/v0.12.2...v0.13.0
[0.12.2]: https://github.com/mbauer83/architectonic/compare/v0.12.1...v0.12.2
[0.12.1]: https://github.com/mbauer83/architectonic/compare/v0.12.0...v0.12.1
[0.12.0]: https://github.com/mbauer83/architectonic/compare/v0.11.5...v0.12.0
[0.11.5]: https://github.com/mbauer83/architectonic/compare/v0.11.4...v0.11.5
[0.11.4]: https://github.com/mbauer83/architectonic/compare/v0.11.3...v0.11.4
[0.11.3]: https://github.com/mbauer83/architectonic/compare/v0.11.2...v0.11.3
[0.11.2]: https://github.com/mbauer83/architectonic/compare/v0.11.1...v0.11.2
[0.11.1]: https://github.com/mbauer83/architectonic/compare/v0.11.0...v0.11.1
[0.11.0]: https://github.com/mbauer83/architectonic/compare/v0.10.1...v0.11.0
[0.10.1]: https://github.com/mbauer83/architectonic/compare/v0.10.0...v0.10.1
[0.10.0]: https://github.com/mbauer83/architectonic/compare/v0.9.1...v0.10.0
[0.9.1]: https://github.com/mbauer83/architectonic/compare/v0.9.0...v0.9.1
[0.9.0]: https://github.com/mbauer83/architectonic/compare/v0.8.3...v0.9.0
[0.8.3]: https://github.com/mbauer83/architectonic/compare/v0.8.2...v0.8.3
[0.8.2]: https://github.com/mbauer83/architectonic/compare/v0.8.1...v0.8.2
[0.8.1]: https://github.com/mbauer83/architectonic/compare/v0.8.0...v0.8.1
[0.8.0]: https://github.com/mbauer83/architectonic/compare/v0.7.1...v0.8.0
[0.7.1]: https://github.com/mbauer83/architectonic/compare/v0.7.0...v0.7.1
[0.7.0]: https://github.com/mbauer83/architectonic/compare/v0.6.0...v0.7.0
[0.6.0]: https://github.com/mbauer83/architectonic/compare/v0.5.4...v0.6.0
[0.5.4]: https://github.com/mbauer83/architectonic/compare/v0.5.3...v0.5.4
[0.5.3]: https://github.com/mbauer83/architectonic/compare/v0.5.2...v0.5.3
[0.5.2]: https://github.com/mbauer83/architectonic/compare/v0.5.1...v0.5.2
[0.5.1]: https://github.com/mbauer83/architectonic/compare/v0.5.0...v0.5.1
[0.5.0]: https://github.com/mbauer83/architectonic/compare/v0.4.0...v0.5.0
[0.4.0]: https://github.com/mbauer83/architectonic/compare/v0.3.1...v0.4.0
[0.3.1]: https://github.com/mbauer83/architectonic/compare/v0.3.0...v0.3.1
[0.3.0]: https://github.com/mbauer83/architectonic/compare/v0.2.1...v0.3.0
[0.2.1]: https://github.com/mbauer83/architectonic/compare/v0.2.0...v0.2.1
[0.2.0]: https://github.com/mbauer83/architectonic/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/mbauer83/architectonic/releases/tag/v0.1.0
