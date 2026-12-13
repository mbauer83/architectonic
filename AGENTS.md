# Agent Instructions

Conventions and gates for ALL coding agents working in this repository (`CLAUDE.md` is a
symlink here). Humans: start with `CONTRIBUTING.md`, which these rules complement.

## Coding guidelines and style

On any coding or code-review task, if the `arch-repo-read` MCP server is available, query it for coding guidelines, best practices, and style guides before writing or reviewing code. Read any matching documents in full and apply them. Search with terms like "coding guidelines", "best practices", "style guide", "conventions".

## Architectural discipline

**Always choose the principled solution, never a workaround.**

When something is missing from a class or interface, add it at the correct layer. Do not route around the gap using a different, less appropriate API.

Examples of workarounds to reject:
- A facade is missing a delegation method → do not reach through to the underlying store using a different, less efficient call; add the delegation.
- A protocol/port declares a method the implementing class lacks → implement it; don't call an alternative that happens to return equivalent data.
- A test setup is brittle because the production code has an incomplete contract → fix the contract, then write the test against it.

After every such fix: add a unit test verifying the delegation, and a regression test reproducing the original failure scenario.

## Reading a syntax: name the owner before you write a parser

**Before writing or extending anything that reads one of this project's own syntaxes — a frontmatter
fence, a PUML declaration or arrow, a connection declaration, an id form — find the module that owns
reading it and call that. A second reader is a defect, not a convenience.**

`tests/architecture/test_each_syntax_has_one_reader.py` is the register: it names each syntax, its
owning module, what to call instead, and the incident that earned the row. Adding a syntax is a row;
adding a *reader* without one fails that test. Use it as the lookup — if a syntax has no row, that is
the question to answer, not a licence to spell it again.

The rule exists because the same class of defect has been fixed three times and the third arrived from
a user: `yaml.safe_load` at 77 call sites, **fourteen** readings of a frontmatter fence, and **five**
readings of a PUML alias declaration that disagreed about whether a trailing `#colour` still declares
one — so a body drawing a junction lost it from `entity-ids-used` while the verifier, reading aliases
another way, refused the diagram for omitting it. Each of the five knew something the others did not;
the tolerant reading already existed, in the layout preserver, and nobody looked.

**Where this project both writes a syntax and reads it back, test the round trip.** Not the writer
against a fixture and the reader against another — the *pair*, asserting they agree. That is the test
nobody had, and no amount of testing either side alone would have found this: the renderer emitted a
trailing colour for specialised entities and the reader could not see past it. Two cautions, both
paid for:

- state the round trip over what the syntax **permits**, not over what the writer emits *today* — the
  first version of this gate passed against the broken reading, because the shipped specialization
  catalogue happens to declare no colours;
- verify the new test fails against the old behaviour before trusting it. Neuter the fix, re-run, and
  read the count.

## Quality gates

**This list is CI.** `tests/architecture/test_local_gates_match_ci.py` fails when
`.github/workflows/ci.yml` runs a command this section does not name, so "green locally, red in CI"
cannot be a surprise about *which* commands exist. It went unchecked once and CI caught two real
defects — a coverage floor and an IPv4/IPv6 bind — after a release was tagged.

**The toolchain is CI's too.** The same commands on a different Node, npm or Python are different
gates. Each toolchain is declared once and everything reads that declaration rather than restating it:
Node and npm in `engines` of `tools/gui/package.json` (one major each; `engine-strict` in
`tools/gui/.npmrc` makes npm refuse to install, and so to write the lock, on anything else), Python in
`.python-version` (uv builds the venv from it). CI reads both through `node-version-file` and
`python-version-file`; the `Dockerfile`, which can read neither, is held to them by
`tests/architecture/test_toolchain_is_declared_once.py`, as is `@types/node` and the installation
guide's requirements table. So:

- **never write a version into a workflow or the Dockerfile by hand** — change the declaration, then the
  image tags the test names;
- **if npm refuses with `EBADENGINE`, change your toolchain, not the declaration.** The refusal is the
  point: on 2026-11-09 a lock written by npm 12, with range-keyed `overrides` that npm 10 resolves
  differently, passed every local gate and failed every CI job that installs the frontend — after the
  release commit had been pushed;
- **run every tool through `uv run` or `npm run`.** A bare `ruff` is whichever one the machine has on
  `PATH` — on one box a miniconda ruff 0.8.6 against the locked 0.16.5 that CI runs — so the gate it
  reports is not CI's;
- **Graphviz is declared in `get-diagram-runtime`**: `GRAPHVIZ_VERSION`, the one the image builds, and
  `GRAPHVIZ_MIN_VERSION`, the oldest supported. CI's jobs install Ubuntu's, which is 14 as well. An older
  one, such as 2.43, crashes laying out shapes 14 draws, and the renderer then draws them without
  what GraphViz failed on and warns (`drawn_crash.RECOVERIES`), so a test about a picture's lines or
  ordering asserts only what holds on any Graphviz;
  `tests/architecture/test_the_image_carries_a_supported_graphviz.py` holds the image, the register and
  the guide to the declaration;
- **moving a toolchain is a stage of its own** — a different runtime invalidates every verdict, so it
  takes Tier 3 in full and the browser suite, not the focused tier of whatever prompted it.

**The list is complete; the tier is when you run it.** Every gate before every commit costs more than
the work it guards — on a developer box the backend suite is ~3.5 minutes, and `npm run lint` was 10 to
20 until it was split into two processes (~40 seconds since) — and a cadence nobody can afford is one
that gets skipped without saying so. Run one at a time, never concurrently.

| Tier | When | What |
| --- | --- | --- |
| **1** | every commit | `uv run ruff check src/ tests/`, and the focused test file(s) for what changed. For a commit touching the GUI, `npm run typecheck` and the focused `vitest` file. Seconds. |
| **2** | a commit that can invalidate a generated artefact | that generator's `--check`, and only that one. What invalidates what is below. |
| **3** | the end of a stage of related work | `uv run zuban check` and the full `uv run pytest`, always. The frontend gates — `npm run test:coverage` and the typed `npm run lint` — only when the stage touched the GUI, its API payloads, or model content the GUI renders. `lint:fast` skips the type-aware rules, so a stage that ran only it once left 18 errors for CI's lint job. |
| **4** | release closure | the whole list, including the full `npm run lint`, `npm run test:e2e`, every `--check` generator, both licence ecosystems with the notices, and the media re-shoot (`npm run media`, then `npm run media:accounts` for the figures of a deployment with accounts). When the self-model's assurance analysis changed, refresh its seed from the unlocked store with `uv run arch-assurance export --output engagements/ENG-ARCH-REPO/architecture-repository/.arch-repo/assurance-seed.json` and commit it. |

**Tier 2 — what invalidates what.** Run the one generator the change can break, by its number below:

- the ontology → 7, then `git diff --exit-code` on the committed frontend types, and 8 for the
  generated diagram includes
- a route, its response contract or its parameter descriptions → 13; and 4 when the route-policy
  manifest moved with it
- a REST operation added, renamed or removed → `src/application/access/access.cedarschema` is stale:
  regenerate it with `uv run python -m src.application.access.policy_schema`, and run
  `tests/infrastructure/access/test_the_policy_engine_conforms.py`, which holds it
- an MCP tool's registration, name, arguments or description → 5. The same generator writes the
  skills reference from frontmatter, so run it when a skill or one of its files is added or
  removed, a skill's `name` or `description` changes, a `SKILL.md` names a different shared
  reference, or anything under `skills/_shared/` changes
- a dependency added, removed or re-locked → 9 and 10, after `uv sync --all-groups --all-extras` (the
  licence gate reads installed metadata, and an extra CI installs — `cloud-archive` — reads as
  `UNKNOWN` when it is missing); and for npm, `npm ci` in `tools/gui/`, which installs from the lock
  exactly as CI does. An override or a lock that only `npm install` accepts is the incident above
- the toolchain declaration (`engines`, `.python-version`) → Tier 3 and the browser suite; see
  "The toolchain is CI's too"
- a documentation link, anchor or media reference → 6; **and a group rename**, which moves every
  file of that group and so silently invalidates any hand-written link in `docs/` that named the old
  directory. The write path heals links *inside* the repository it is writing, which is the right
  boundary — it has no business editing the product's published prose — so gate 6 is the only thing
  that catches the other side. One reached `main` and sat there.

**Three standing exceptions, because they are cheap and they have each cost a release:**

- **A capability-sensitive file runs alone** whenever it is touched, as well as in the suite — MCP
  registration, the assurance capability gate, a stored diagram's type. Gate 1 says why a green
  sharded run is not proof.
- **The suspect-file rule.** A file whose test passed in the suite but which you have reason to doubt
  gets run on its own before you believe it.
- **Never truncate a gate's output.** `tail` or `grep` masks the exit code. Redirect to a file, take
  the status from the command, and read it whole.

### The gates

1. `uv run pytest -n 8 --tb=short -q tests --ignore=tests/tools`, then
   `uv run pytest -n 8 --tb=short -q tests/tools` — together the full suite; each must be 0 failures,
   and 0 warnings: `filterwarnings` makes an unrecognised warning an error, with each exception
   narrowed to one message and a reason. Not `python -m pytest`: `pyproject.toml` sets
   `addopts = "-n auto"`, and only `uv run` resolves pytest-xdist, so the bare form dies with
   `error: unrecognized arguments: -n` before running anything. On a developer box, run the two
   halves rather than the whole suite: the single full-width run stalled a 16 GB WSL machine four
   times under ordinary load, and at `-n 8` on 20 GB it finishes but breaks the timing budgets in
   `tests/tools/test_a_single_write_stays_fast.py`. `-n 8` needs about 13 GB for the first half
   (measured 2026-12-03: 514 s and 273 s, against 1,003 s and 397 s at `-n 6` on 16 GB); with less
   memory, use `-n 6`. Keep the default distribution: `--dist worksteal` gains a little on the
   first half and doubles the second. CI's sharded jobs are unaffected.
   **A green run is not proof that a capability-gated path works.** The module registry is
   `lru_cache`d per process, so whether the assurance modules are registered depends on which test
   built it first in an xdist worker — and CI's pytest job has no confidential store at all (only
   the e2e job initialises one). A defect in code that resolves a *stored* diagram's type therefore
   passed the full suite here and produced 88 errors in CI, from a file that reproduced them
   immediately when run **alone**. Running a suspect file on its own is the cheap check;
   `tests/architecture/test_stored_diagram_types_may_be_unregistered.py` is the standing one.
2. `uv run ruff check src/ tests/` — must be 0 errors (including E501)
3. `uv run zuban check` — must pass
4. `uv run tools/openapi/generate_timeout_policy.py --check` — the frontend's committed timeout
   policy still matches the manifest
5. `uv run tools/docs/generate_mcp_docs.py --check` — the generated MCP documentation still matches
   the registered tools
6. `uv run python tools/docs/check_doc_links.py` — documentation links, anchors and media references
7. `uv run tools/ontology/generate_types.py`, then `git diff --exit-code -- tools/gui/src/domain/types.generated.ts`
   — the committed frontend types are the ontology's current output
8. `uv run python -m src.infrastructure.rendering.generate_static_includes engagements/ENG-ARCH-REPO/architecture-repository --check`
   — the generated diagram include files still match the ontology
9. `uv run python tools/licensing/check_licenses.py --ecosystem python --check`, the same with
   `--ecosystem npm`, and `uv run python tools/licensing/generate_notices.py --check` — no denied,
   unknown or unacknowledged licence, and `THIRD-PARTY-NOTICES.md` regenerates identically
10. `uv run tools/supplychain/check_supply_chain.py --ecosystem python --check`, and the same with
   `--ecosystem npm` — no known vulnerability in the shipped closure or in the one CI executes, and
   for Python no locked pin younger than 24 hours. npm's floor is enforced at resolution by
   `min-release-age` in `tools/gui/.npmrc`, so there is nothing to re-check over its lock; uv has no
   setting that is safe to leave on, so the Python floor lives here. It fails closed: a lock source
   the reader does not recognise is refused rather than skipped. When re-locking, pass
   `--exclude-newer "24 hours"` to the `uv lock` that changes pins and then run a plain `uv lock`: the
   first writes an `[options] exclude-newer` block into `uv.lock`, which would make every later bare
   `uv sync` re-resolve; the second removes it and leaves the pins as they are. Run the BDD file
   (`tests/tools/test_model_write_tools.py`) after any pytest move — pytest-bdd reads pytest internals.

CI enforces the backend coverage ratchet over the *combined* shards (`coverage report`), which a
single local run already satisfies because it covers everything at once.

CI also refuses to shard over a stale `.test_durations`: `uv run pytest -n 0 --collect-only -qq --splits 3
--group 1` fails when more than a tenth of the collected tests have no recorded duration
(`tests/support/shard_durations.py`). The remedy it names is a full re-measure,
`uv run pytest -n 6 --store-durations -q`, committed on its own. Re-measure as well after a change that
moves a lot of test time between files, even when the gate is quiet — it counts tests, not seconds.

From `tools/gui/`, for a stage that touched the GUI, its API payloads, or model content the GUI
renders:

11. `npm run typecheck` and `npm run build`
12. `npm run test:coverage` — **not** `npm test`. Both run the same 1600 tests; only this one applies
    the per-directory thresholds in `vite.config.ts`, which is what CI runs. Running the bare form is
    how a `src/domain/**` floor breach reached CI after the tag: six type-level `*.test-d.ts` contract
    files counted as 0%-covered source and took the directory from ~90% to 71.9%.
13. `npm run contracts:check` — the committed `openapi.generated.ts` matches the backend, and the
    hand-written effect schemas match it. Self-contained: it builds the application in-process, so it
    needs no running backend and writes nothing. When it reports staleness, run
    `npm run contracts:generate` and commit the result.
14. `npm run test:e2e` — run `npm run build` first: the default base URL is `http://localhost:8000`,
    where `arch-backend` serves the built SPA, which is what CI drives and what ships. Pass
    `E2E_BASE_URL=http://localhost:5173` to iterate against a Vite dev server instead.
    `npm run test:e2e:accounts` is the second browser suite: it starts a backend of its own under
    `auth.mode: required`, addressed over HTTP by a host name that is not a secure context, and
    stops it afterwards. It needs the same build and no running backend.
15. `npm run lint` — read the output in full; never pipe it through `tail` or `grep`, which masks the
    exit code. It runs `lint:ts` and then `lint:vue` as **two processes**, ~40 seconds together, and
    they must stay two: in one process typescript-eslint's project service re-checks the type
    program every time a `.vue` script block is admitted between `.ts` files, and the same rules over
    the same files took 15 minutes (measured 2026-09-17: 944 s together, 24 s + 13 s apart). Do not
    pass `--concurrency auto` on a developer box: each worker builds its own type program, and
    twenty of them exhausted 15 GB and stalled the machine. `npm run lint:fast` is the cached
    syntactic tier for the inner loop.

For deployment changes, install the tools declared in `deploy/toolchain.env`.

16. `uv run tools/deployment/generate_helm_values_schema.py --check` — the chart's generated settings schema.
17. `bash tools/deployment/check-helm.sh` — `helm lint` and `helm template` piped to
    `kubeconform -strict -summary` against the pinned Kubernetes version.
18. `bash tools/deployment/smoke-kind.sh` — build the image and exercise chart installation, health and
    persistent data in a disposable kind cluster.
19. `bash tools/deployment/check-terraform.sh` — `terraform fmt -check`, `terraform init -backend=false`,
    `terraform validate` and `tflint` for the worked Azure example and its modules.

The browser suite is the only one that exercises the real application, so leaving it to CI means UI
and content regressions are discovered after the fact rather than at the stage that caused them.
Run it at the end of a stage whose risk is in the read path, and at release closure.

## Public prose: `CHANGELOG.md`, `changelog-assets/`, `README.md`, `docs/`

**These files are published. Write what changed and what it means for a reader — nothing about how
the work went.** A `PostToolUse` hook in `.claude/settings.json` reminds an agent of this on every
edit to one of them; the rule is here because a reminder nobody can look up is not a rule.

Three things do not belong in any of them, and the first is not a style preference:

- **Provenance.** Never name where a defect came from, who reported it, or which engagement or
  client it surfaced in. A changelog ships with the release, and "reported from another engagement"
  identifies a third party's work to everyone who reads it. This reached two published entries.
- **Narration about the work.** How it was found, that it was reproduced before it was fixed, what
  an incoming diagnosis got wrong, how many tests ran. Where a wrong first diagnosis is worth
  recording, state it as a fact about the defect — *a coloured rectangle failed identically* — not
  as a verdict on whoever offered it. Gate counts belong in the commit body and the handover.
- **The stock AI cadence.** Tricolons reached for as rhythm, "not X, but Y" as a default sentence
  shape, pleonasm and padding, climax and countdown build-ups, and negative contrast ("it isn't
  just X — it's Y"). Plain declarative sentences.

The commit body is where the reasoning goes; `changelog-assets/<version>-detail.md` is for the
maintainer-facing mechanism. Neither is licence for the three above.

## Commit messages

**`Area: clause`, where the clause completes "When applied, this commit will …".**

```
Quality: empty the operation register — 38 assurance operations requested
REST: stop operations that return bytes advertising JSON
Assurance: refuse to delete a node another analysis references
```

- **One area, from the vocabulary below.** Pick an existing name rather than coining a synonym;
  a second word for the same concern makes the history unsearchable, which is the only thing the
  prefix is for.
- **Imperative, lowercase after the colon** — identifiers and numbers keep their own form, so a
  clause may open `` `--help` `` or `404`. "REST: typed contracts for the platform reads" is a
  label; "REST: type the contracts for the platform reads" says what applying it does.
- **One concern per commit.** Where a commit genuinely carries two, lead with the more prominent
  and name the second after a semicolon, with its own area:
  `Index: add the close() it never had; Model: withdraw a requirement pagination made impossible`.
  Three areas means it should have been two commits.
- **The body says why**, and quotes the numbers a register moved by. The subject says what.

**The vocabulary.** Layers and long-lived concerns, not a taxonomy to be extended per change:

| Area | Covers |
| --- | --- |
| `REST` | the HTTP surface: routers, response contracts, the served OpenAPI document |
| `Manifest` | the route-policy manifest itself, as distinct from what it governs |
| `GUI` | `tools/gui/` — views, client, generated types, browser suite |
| `MCP` | the MCP tool mounts and what they answer |
| `Assurance` | the confidential store and the STPA/CAST/GRC/GSN/security surfaces |
| `Backend` | the `arch-backend` process: startup, shutdown, runtime catalogs |
| `Viewpoints` | viewpoint execution and authoring |
| `Diagram types` | the diagram-type and datatype catalogues |
| `Groups` | the group lifecycle |
| `Sync` | diagram synchronisation |
| `Index` | the artifact index |
| `Domain` | `src/domain/` — the ontology and its projections |
| `Write` | the write path and its refusal vocabulary |
| `Quality` | gates, fixtures, walks, and the shrink-only registers |
| `Docs` | `docs/`, `README.md`, `CHANGELOG.md` and its assets |
| `Model` | repository content: entities, connections, requirements, verifiers |
| `Tooling` | `tools/` other than the GUI |
| `Consolidation` | removing a duplication that spans layers, so no single layer owns it |
| `Release` | the version bump and what advertises it |

`tests/architecture/test_commit_message_convention.py` holds the shape and the vocabulary. It exists
because the convention silently lapsed for 81 consecutive commits: a rule with no gate reads as
optional to whoever arrives next.

## REST routes and response contracts

Every REST operation has exactly one row in the route-policy manifest
(`src/infrastructure/rest/route_policy/`), and that row — not the decorator — is what the fitness
functions in `tests/architecture/` compare the served surface against. Adding or renaming an
operation means editing the row, and a handler that names an operation id the manifest does not
declare fails its request rather than only a test.

A rename moves its decorator, its manifest row, its `authorized_write` key, its cache-eligibility
template and its client/proxy timeout rule **in the same commit**. `route_policy/_retired.py` records
every address that was retired and the canonical operation that replaced it. It was called
`_pending.py` while it also carried the two migration ledgers — what was still served at its old
address, and what was not served yet. Both reached empty and were removed: an allowlist that must
stay empty is not a fact, it is a conditional in every consumer.

## Test assertions against live model content

Tests that read the real repository or the real assurance store must never assert an exact count,
an exact list, or a fixed position derived from that content. Authoring an entity, a connection, or
a guidance layer is the product working; a test that fails because of it is reporting a false
regression, and the failure surfaces far from the change that caused it.

Assert the invariant the count was standing in for instead:
- a neighbourhood is non-empty, and expansion adds to it — not that it holds four nodes
- a level appears exactly once, and every entry is labelled and non-empty — not that there is one entry
- a specific expected item is present — not that it is the third row

Exact counts are fine against fixtures the test itself creates, where the test owns the content.

## Model authoring

All model writes go through MCP tools (`artifact_create_entity`, `artifact_add_connection`, etc.). Never edit model files by hand. If a tool is wrong, fix the tool.
