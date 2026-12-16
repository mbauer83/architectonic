# Upgrading a Deployment


Operator guide for `arch-repair upgrade`: bringing repositories and a deployment's
operational data (settings, guidance cache, signal stores, the assurance store) from an
older persisted format to the current one. For command syntax, flags, and exit codes,
see the [CLI reference](cli-and-backend.md#repository-maintenance); this page covers
how to run an upgrade safely and what the reports mean.

- [What gets upgraded](#what-gets-upgraded)
- [Check first, then commit](#check-first-then-commit)
- [Deployment identity — how targets are discovered](#deployment-identity--how-targets-are-discovered)
- [Credentials and locked stores](#credentials-and-locked-stores)
- [The safety point a commit leaves behind](#the-safety-point-a-commit-leaves-behind)
- [What `--commit` does, in order](#what---commit-does-in-order)
- [Quarantine and blocking findings](#quarantine-and-blocking-findings)
- [Partial completion and resuming](#partial-completion-and-resuming)
- [Docker: upgrade before serving](#docker-upgrade-before-serving)
- [Reading a report](#reading-a-report)
- [What the current rules refuse](#what-the-current-rules-refuse)
- [What a clean report does and does not mean](#what-a-clean-report-does-and-does-not-mean)
- [Updating from 0.11.x](#updating-from-011x)
- [Updating from 0.12.x](#updating-from-012x)
- [Updating from 0.13.x](#updating-from-013x)

&nbsp;

## What gets upgraded

An upgrade run evaluates **targets**. Repositories are always in scope; operational
targets are discovered only when the run has a deployment identity (next section):

| Target kind | What it is | Typical migration |
|---|---|---|
| Repository | An engagement or enterprise architecture repo | Frontmatter/format rewrites, e.g. renamed keys |
| Deployment settings | The operator-owned `settings.yaml` | Reserved for future settings migrations (none ship in this release) |
| Guidance cache | The imported authoring-guidance cache | Structural rewrite into the current format, e.g. re-nesting each entity type under the domain its module declares |
| Public signals SQLite | The unencrypted security-signals database | Schema migrations |
| SQLCipher assurance store | The encrypted assurance/signals store | Transactional schema migrations (requires the store credential) |

Each target is one atomic unit — databases migrate in one transaction, text files by
atomic replace. There is deliberately **no cross-target atomicity**: targets commit in
a deterministic order, and a failure partway leaves earlier targets committed (see
[resuming](#partial-completion-and-resuming)).

### Modification stamps gain a time of day

Repositories written before the modification stamp carried a time record it as a date only
(`last-updated: '2026-01-01'`). A date cannot order two changes made on the same day, which is
what the browse lists' **Last modified** column has to do, so the stored form is now a full UTC
instant (`'2026-01-01T00:00:00Z'`).

The repository step upgrades each date-only stamp **to midnight UTC on that same date** — it
preserves the historic value and never re-stamps to "now", because the stamp is the only record
of when the artifact last changed. Stamps that already read back as a UTC instant are left
untouched (so re-running changes nothing), and a value no date parser can make sense of is
reported for a human to fix rather than guessed at. Artifacts with no stamp at all stay
unstamped; they show "—" in the column.

### One identity per file, now checked on every pass

Two files carrying the same rename-stable id — the `PREFIX@epoch.random` stem, without the slug —
are two artifacts claiming one identity, and a reference spelled with that stem resolves to whichever
the index happened to key. The backend has always refused to start on this. Verification did not
report it, so a rename that left the old file in place could sit unnoticed while the same content
would have stopped the process.

It is now an **error (E319)**, and repository-level rules run on every verification pass rather than
only a full one. A deployment that serves today holds no such pair, because the backend would not
have started; a repository that has not been served since a rename may. The remedy is to keep one
file and delete the other — no migration step touches this, because which of the two is wanted is an
authoring decision.

### Ranked attribute enums gain their marker

Some attributes are rated on a scale whose order matters — a severity, a likelihood, a TLP level.
The shipped attribute schemata now declare those enums as ranked (`"x-scale": "ordinal"`), which is
what makes a filter or a heat map order them **by rank rather than alphabetically**. Without the
marker, `catastrophic` sorts below `minor`, quietly and in the direction that understates risk.

A schema file in your repository is yours, so the step's behaviour depends on whether the members
still match the shipped ones:

| Your file's enum | What happens |
|---|---|
| Identical to the shipped members, no marker | The marker is added. No value and no ordering changes; re-running changes nothing. |
| Already marked | Nothing to do. |
| Members differ in any way — added, retired, or reordered | Reported as a finding that halts the run (non-zero exit) with the differences named in both directions, and **nothing is rewritten**. |

The third case is deliberate. Ranking a list this software did not define would assign an order
nobody chose, and a reordered enum is the most dangerous kind to mark silently, because every rank
would change while the file still looks familiar. Reconcile the members with the shipped vocabulary
the finding names, then add the marker yourself.

Note that drift is not always something you did: a repository can carry members a later release
retired. The finding says which members are yours and which are the shipped set's, so you can tell
the two apart without diffing the files by hand.

This advances the format contract to version `"4"`.

&nbsp;

This guide is about the *data*: repositories and operational targets moving to the format a version
reads. Moving the *software* to a release is [`arch-update`](software-update.md), which runs this
command for you at the right moment and restores its safety point on failure.

## Check first, then commit

The default invocation is a **dry run** — it never mutates anything and always exits `0`;
findings, blockers, and credential-uninspectable targets are report states, not errors:

```bash
uv run arch-repair upgrade --repo-root <path>            # inspect one repo
uv run arch-repair upgrade --workspace <path>            # inspect the workspace's repos
uv run arch-repair upgrade --deployment-root <path>      # inspect operational targets
                                                         # (repos come from --repo-root/--workspace)
uv run arch-repair upgrade ... --json                    # machine-readable report
uv run arch-repair upgrade ... --commit                  # apply
```

**The enterprise tier is not upgraded by a deployment that does not own it.** A
workspace's enterprise root (or one named with `--enterprise-root`) is evaluated and
reported, and left as it is: its format is changed where it is maintained, by running
the upgrade there and pushing. A backend reads an enterprise tier at an older format
correctly in the meantime. A deployment that does own it — one whose backend runs with
`--admin-mode` — passes `--admin-mode` here as well, and the Docker entrypoint does so
whenever `ARCH_ADMIN_MODE` is set.

**What `--commit` writes is committed as one commit** — "Upgrade the persisted
repository format" — when the repository is its own (not a directory inside another
checkout) and its working tree was clean before the upgrade. Otherwise the files are
left written and the report says why, so your own uncommitted changes are never
folded into it.

The commit is local. The report names every repository whose branch is ahead of or
behind the branch it tracks, as last fetched, after the run's own commit
(`clones_off_their_remote` in the JSON report: `root`, `upstream`, `ahead`, `behind`).
Publish a clone that is ahead with `git push`. An enterprise clone the deployment only
pulls is not synchronised while it is ahead of its remote. Once the backend runs, the
sync status tells the same standing on every surface (`upstream` in `GET /api/sync/status`
and `artifact_query_sync_status`, and the Changes menu in the GUI).

Read the dry-run report, resolve anything it marks blocking or manual, back up
(below), then re-run with `--commit`. A deployment already on the current format is a
true no-op under `--commit`: no writes, no index rebuild, no config change — safe to
run unconditionally.

&nbsp;

## Deployment identity — how targets are discovered

Without an explicit deployment identity, the command touches **repositories only** —
`--workspace` alone can never reach a guidance cache or a signal store, so a test
workspace cannot accidentally migrate your real deployment's data.

Operational targets are discovered when the run identifies its deployment through one
of (first hit wins):

1. `--settings <path>` — the operator-owned settings document, explicitly;
2. `--deployment-root <path>` — the directory whose `settings.yaml` is the settings
   document;
3. the `ARCH_SETTINGS_PATH` environment variable (the Docker entrypoint sets this to
   the container's live settings file).

The source-tree `config/settings.yaml` fallback is read-only and never a migration
target; if operational migrations are pending and only that fallback is selected, the
report carries a blocking "no operator-owned deployment settings" finding with
instructions to create one under the deployment root.

Individual operational paths can be overridden within an identified deployment
(`--guidance-cache`, `--signals-db`, `--assurance-store`), and
`--exclude-target <kind>` skips one target kind for an operator-run partial command —
the report then states that deployment readiness is **not** certified.

&nbsp;

## Credentials and locked stores

Only the SQLCipher assurance store requires a credential. A locked store whose schema
version cannot be read is a **blocking unresolved migration** (exit `3` under
`--commit`) — it is never assumed current. Provide the credential through the
non-interactive secret path — the OS keychain, or the
`ARCH_ASSURANCE_MASTER_PASSWORD`-protected vault on headless hosts — and re-run. Keys
never appear in reports or logs.

&nbsp;

## The safety point a commit leaves behind

`--commit` records every target it is about to write, as it was, after the backend-not-serving gate
and before its first write. This is the checkpoint set, named by a UTC timestamp and reported at the
end of the run (`checkpoint_set` in `--json`).

| Target kind | Recorded as | Returned by |
|---|---|---|
| Repository | Its working tree, uncommitted edits and untracked files included, pinned under `refs/arch-repair/pre-upgrade/<set>` in the repository's own git objects | `--restore <set>` |
| Guidance cache of this deployment (a deployment root's, or `deployment.guidance_cache_root`) | A copy of the directory | `--restore <set>` |
| Public signals SQLite | A copy of the file and its write-ahead log | `--restore <set>` |
| SQLCipher assurance store | An encrypted copy of the file and its write-ahead log; the key stays in the OS keychain or vault | `--restore <set>` |
| Deployment settings document | A copy of the file | `--restore <set>` |

A repository is not copied. Its snapshot is git objects, so a repository with many thousands of files
costs one object per changed file, and the pinned ref keeps them through garbage collection without
moving the branch or leaving anything to push.

The default guidance cache, `~/.config/arch-repo/guidance-cache`, belongs to the operating-system
user and is read by every installation of that user without a cache of its own. It is inspected and
migrated, but not recorded in a set and not restored: putting it back would roll back the other
installations too.

The set records the settings document the commit ran with, so a restore reaches the same
operational targets without naming it again:

```bash
uv run arch-repair upgrade --workspace <path> --list-checkpoints   # what is recorded
uv run arch-repair upgrade --workspace <path> --restore <set>      # every target back as recorded
```

After a successful commit the set also records the state the commit left. A `--restore` compares
the targets with it and refuses while anything changed since — a document written, a candidate
architecture created, the settings edited — listing each path. Save what you need, then add
`--discard-later-work`. The assurance store and the signals database are not compared: a backend
rewrites their files each time it starts, so the restore names them before it puts them back as they
were before the upgrade. `arch-update` prints the restore command for the set its migration took.

`--restore` uses the same backend-not-serving gate as `--commit`. Copies live under
`.arch/upgrade-checkpoints/<set>/` in the workspace, or beside the deployment settings document when
the run has a deployment identity and no workspace. One set is kept: a successful commit prunes the
one before it. A run that finds nothing to write takes no set, so a current deployment stays a true
no-op. A dry run never takes one.

&nbsp;

## What `--commit` does, in order

1. **Backend-not-serving — the only hard, non-overridable gate.** Probes
   `GET /api/backend-identity` on the configured backend port. A backend that responds
   but predates this endpoint fails closed — assume it might be serving the target
   repo. A backend serving an *unrelated* repo never blocks. This is the actual
   consistency invariant: two writers must not touch the same files.
2. **Stale temp-file sweep.** Removes orphaned atomic-write temp files a previous,
   killed run may have left behind.
3. **Transaction recovery.** Runs the same idempotent recovery the backend itself runs
   at startup, so upgrade steps always see a consistent repo regardless of
   git-sync/promotion history.
4. **Applies.** Git status is deliberately *not* a gate — an out-of-date, actively-used
   repo routinely has uncommitted edits to the very files that need migrating. Every
   step reads whatever is on disk right now and carries it into the rewrite, so an
   uncommitted edit is never lost or clobbered regardless of git state. When a touched
   file does have an uncommitted local edit, `--commit` prints an informational note
   naming the files so you know to review the combined diff before committing — it
   never refuses.

On success, each repo's `.arch-repo/config.yaml` records `format_contract_version` and
the applied step ids. These stamps are reporting metadata only: detection always
re-probes real content, so a hand-edited or stale stamp self-heals on the next run
rather than causing an incorrect skip.

&nbsp;

## Quarantine and blocking findings

Some findings are never auto-applied:

- **Rows above TLP:WHITE in the public signals database** must never be handled by an
  automated rewrite of an unencrypted file: move them into the co-located encrypted
  store (secure import) or retire them explicitly. This release ships no automated
  quarantine migration — treat any such contamination as a manual operator task.
- **`signals_backend: encrypted`** is a legacy settings alias for
  `sqlcipher-colocated`. The runtime tolerates the alias; update the settings document
  to the explicit value yourself — this release ships no automated settings rewrite.
- **Unknown, newer, or malformed formats** (e.g. a guidance cache written by a newer
  version) block with a manual finding rather than risking a partial rewrite. So does a
  guidance cache whose meta-ontology this software does not know: without that module's
  declared hierarchy there is no way to tell which domain an entity type belongs under,
  so the cache is reported for a manual `arch-import-guidance` re-import instead of being
  rewritten half-correctly.
  Downgrades are explicitly unsupported — older software fails clearly on newer
  formats rather than dropping fields.

&nbsp;

## Partial completion and resuming

`--commit` may be interrupted at any point — killed process, crash, power loss — and
safely re-run from scratch. Every step re-derives its finding from actual content, and
writes are atomic (temp file + rename), so a re-run picks up exactly the remaining
work. A run that fails after an earlier target committed exits `20` with an exact
partial report; re-running resumes from real state. Exit `21` means an
infrastructure or credential failure before anything was committed.

A repository whose git index is locked (`.git/index.lock`) is refused with exit `21`
before anything is written. The message names the file, since when it has existed, and
the process that holds it: a process of this machine that has the file open, or a git
process working in the repository. Where no process holds it, the message gives the
command that removes it.

The lock is removed without asking only where its holder is provably gone: the file is
empty, it has existed for at least ten minutes, no process of this machine holds it or
works in the repository as git, and every git process could be asked. The run says that
it removed the lock and continues. A lock that an index was being written into is never
removed automatically. Saving a repository's changes from the product follows the same
rule.

Where git refuses the
commit after the steps have written, the run exits `20` and says so; run the command
again once the cause is removed and it commits what the first run wrote, provided
the working tree is as that run left it.

&nbsp;

## Docker: upgrade before serving

The container entrypoint runs `arch-repair upgrade --commit` against the resolved
workspace **before starting the backend** — so the backend-not-serving gate always
passes (this is the process about to start that backend), and a current deployment
boots with zero writes. The entrypoint exports `ARCH_SETTINGS_PATH` pointing at the
container's live settings file, giving the run its deployment identity; a configured
active target is never excluded. The exit mapping is strict — the container **halts
with the report** instead of serving on stale formats:

| `arch-repair upgrade` exit | Entrypoint behavior |
|---|---|
| `0` | Proceed to serve |
| `1` repository step errors | Halt |
| `3` unresolved blocking migration (nothing written) | Halt — resolve the listed choices |
| `20` partial apply | Halt — re-run (restart) to resume |
| `21` infrastructure failure before any commit | Halt |

Set `ARCH_REPAIR_UPGRADE=false` to skip the startup upgrade and run it manually
instead. See [Docker Compose deployment](docker-compose.md#operations).

&nbsp;

## Reading a report

A dry run against a deployment one release behind (an outdated guidance cache and a
public signals database on the previous schema) produces a report like this
(`--json`; paths shortened):

```json
{
  "report_schema_version": "1",
  "outcome": "success",
  "repos": [],
  "deployment_preflight": {
    "operator_owned": true,
    "settings_document": "/srv/arch/settings.yaml",
    "settings_source": "deployment_root_default",
    "pre_existing_repairs": [],
    "notes": []
  },
  "operational_targets": [
    {
      "kind": "guidance_cache",
      "display_location": "/srv/arch/guidance-cache",
      "state": "pending",
      "current_version": 3,
      "credential_requirement": "none",
      "committed": false,
      "findings": [
        {
          "step_id": "guidance-0003-hierarchy-shaped-document",
          "finding_id": "guidance-format-outdated:core.guidance.yaml",
          "severity": "warning",
          "auto_migratable": true,
          "outcome": "skipped",
          "description": "core.guidance.yaml: guidance_format 3; the current format is 4",
          "rewrite_summary": "restructure into the current format: one workspace text, each entity type under the domain node its module declares, each meta-ontology context on its alias"
        }
      ]
    },
    {
      "kind": "signals_sqlite",
      "display_location": "/srv/arch/.arch-assurance/security-signals.db",
      "state": "pending",
      "current_version": 1,
      "credential_requirement": "none",
      "committed": false,
      "findings": [
        {
          "step_id": "signals-0002-signal-snapshot-schema-public",
          "finding_id": "signals-schema-outdated",
          "severity": "warning",
          "auto_migratable": true,
          "outcome": "skipped",
          "description": "security-signals schema is at version 1; version 2 adds the signal-snapshot aggregate",
          "rewrite_summary": "apply the ordered signals migrations (signal-snapshot tables + version stamp)"
        }
      ]
    },
    {
      "kind": "deployment_settings",
      "display_location": "/srv/arch/settings.yaml",
      "state": "current",
      "credential_requirement": "none",
      "committed": false,
      "findings": []
    }
  ]
}
```

How to read it: each operational target reports its `state` (`current` needs nothing;
`pending` has findings), each finding says whether it is `auto_migratable` (applied by
`--commit`) or carries `manual_instructions`, and in a dry run every finding's
`outcome` is `skipped` — nothing was written. `deployment_preflight.operator_owned`
confirms the settings document is a real migration target, not the read-only
source-tree fallback. After a successful `--commit`, the same targets report
`committed: true` and the applied outcomes.

&nbsp;

## What the current rules refuse

A release can hold existing content to a verification rule that an earlier release did not apply.
The files are already in the current format, so no upgrade step has anything to report or rewrite,
and the content verifies with errors from then on. The upgrade report lists these, in a dry run and
after `--commit`, under **Findings of the current rules**:

```text
Findings of the current rules
  These are findings of this version's verification rules on content that is already there. They
  are not format steps: the upgrade changed nothing for them, and each one is resolved by editing
  the artifact as its sentence says.
  /srv/arch/engagement: 1 error(s) in 1 artifact(s)
    diagram-catalog/diagrams/ACT@1796838367.lAPPW2o.handle-a-request.puml
      E309: entity-ids-used references 'APP@1796838367.xl6C2j9.bystander', which the diagram does
      not draw: ... Draw it, bind a part to it (a lane, a step, a lifeline), or take it off
      entity-ids-used
  /srv/arch/enterprise (enterprise tier, not written): every artifact verifies without an error
  under this version's rules
```

Each repository of the run is listed, including an enterprise tier the deployment does not write. A
repository with nothing refused takes one line. A refused artifact is named by its path inside the
repository, and each of its errors by rule code and the rule's sentence, which states the remedy.
Only errors are listed; warnings and advice are read with `artifact_verify`.

The upgrade never edits content for one of these findings, and they do not change its outcome or
exit status. Resolve each with the ordinary authoring tools, then run `artifact_verify` on the file
to confirm.

`--json` carries the same rows under `rule_findings`:

```json
"rule_findings": {
  "note": "These are findings of this version's verification rules on content that is already there. ...",
  "content_changed": false,
  "repositories": [
    {
      "repo_root": "/srv/arch/engagement",
      "tier": "maintained",
      "files_verified": 412,
      "pass_mode": "full",
      "errors": 1,
      "unverifiable": null,
      "artifacts": [
        {
          "path": "diagram-catalog/diagrams/ACT@1796838367.lAPPW2o.handle-a-request.puml",
          "findings": [{"code": "E309", "message": "entity-ids-used references ..."}]
        }
      ]
    }
  ]
}
```

`tier` is `maintained` or `enterprise_left_alone`. A repository that could not be verified has
`unverifiable` set to the reason and no artifacts listed, which says nothing about its content.

The pass is the one `artifact_verify` runs over a whole repository: it reads every artifact and
renders every diagram, which takes minutes on a large repository the first time. A later run
answers from the verifier's cache. The command says so on standard error before the pass starts.
`--skip-rule-findings` leaves the pass out, and `rule_findings` is then `null`. The container
entrypoint passes that flag so that a start over a current deployment stays a no-op; run
`arch-repair upgrade` without `--commit` in the container to read the report.

&nbsp;

## What a clean report does and does not mean

The upgrade tool covers known format changes from the point migration tooling was
introduced, forward — not every shape a very old repository might contain. Every
report states this (`coverage_note` in `--json`): **a clean report means "no known
issues," never "fully current."** A dedicated scan step flags frontmatter that matches
neither a current shape nor any known legacy pattern as an always-manual,
low-confidence finding — so an old or drifted repo's report looks honestly incomplete
rather than falsely clean. That step never rewrites anything; closing such a gap means
a new migration once the shape is understood, or manual repair through the ordinary
authoring tools.

---

*See also: [CLI & backend](cli-and-backend.md) · [Docker Compose deployment](docker-compose.md) · [Configuration](configuration.md)*

&nbsp;

## Updating from 0.11.x

`arch-update` runs as the installed version until it hands over to the new one, so the step from
0.11.x to 0.12.0 is checked by 0.11.x's updater. That updater refuses a checkout whose tracked files
carry edits, which includes an edited `arch-workspace.yaml` or `config/settings.yaml`, and it cannot
fast-forward a `main` that has commits of your own. 0.12.0 leaves both files unchanged, so the edits
can stay in place while git is told to ignore them for this one update:

1. **Find your edits.** `git status --short` lists the modified tracked files. Only
   `arch-workspace.yaml` and `config/settings.yaml` may appear; commit anything else to a branch of
   your own first.
2. **Turn configuration commits back into edits.** If you committed configuration on `main`
   (`git log --oneline v0.11.5..main` lists commits, using your installed version's tag), run
   `git reset --mixed v0.11.5`.
3. **Hide the edits from the 0.11.x check** — name only the files step 1 listed:

   ```bash
   git update-index --skip-worktree arch-workspace.yaml config/settings.yaml
   ```

4. **Update** as usual: `uv run arch-update` (the plan must show no `refused` line), then
   `uv run arch-update --commit`.
5. **Clear the flag** once the update has finished, whether it completed or rolled back:

   ```bash
   git update-index --no-skip-worktree arch-workspace.yaml config/settings.yaml
   ```

From 0.12.0 on, `arch-update` keeps these edits itself and refuses an update while either flag is
still set, naming the command in step 5.

&nbsp;

## Updating from 0.12.x

0.13.0 adds accounts. An installation without them keeps running without them: `auth.mode` stays
`none`, the single local user owns everything, and nothing below about roles, clearance or request
limits applies to it. The exception is the Docker Compose deployment, which serves accounts by
default from this release.

- [Before you update](#before-you-update)
- [Docker Compose](#docker-compose)
- [Turning accounts on in any other installation](#turning-accounts-on-in-any-other-installation)
- [Behind a reverse proxy](#behind-a-reverse-proxy)
- [Repositories](#repositories)
- [The assurance store](#the-assurance-store)
- [REST clients](#rest-clients)
- [MCP clients](#mcp-clients)
- [Development builds of 0.13.0](#development-builds-of-0130)

### Before you update

- Back up the assurance store (`arch-assurance backup`) and the security-signal store. 0.13.0
  upgrades both when it first opens them, and an earlier release is not supported on an upgraded
  store.
- Read your `config/settings.yaml` for stray or misspelt keys. A section or setting that the
  settings document does not define is refused when the backend starts, and by every command that
  reads the settings; the message names the key and the setting it most resembles.
  `arch-backend --status` and `--stop` report the fault and still work.

### Docker Compose

- **Accounts are served by default.** Take the release's `docker-compose.yml` and `.env.example`.
  Before the first start, set `ARCH_PUBLIC_ORIGIN` in `.env` to the address browsers use, create
  `secrets/identity-pepper`, and name it with
  `ARCH_IDENTITY_PEPPER_FILE=/run/secrets/identity-pepper`. After the first start, create the first
  system administrator with `docker compose exec app arch-identity init-administrator --login <name>`.
  With accounts on, the start stops with a message when `ARCH_PUBLIC_ORIGIN` is not set. See
  [The intranet setup](docker-compose.md#the-intranet-setup).
- **To keep serving without accounts**, on a network that guards the address itself, set both
  `ARCH_AUTH_MODE=none` and `ARCH_ALLOW_REMOTE_WITHOUT_AUTH=true` in `.env`. `ARCH_PUBLIC_ORIGIN` is
  then not needed. With the release's files, either line alone leaves the backend refusing to
  listen beyond the container's loopback.
- **The image's settings no longer opt in** to listening beyond the loopback without accounts
  (`backend.allow_remote_without_auth` is gone from the image's `settings.yaml`). A compose file of
  your own on the 0.13.0 image must state one of the two set-ups above, or the container stops at
  start with a message naming both. A settings file of your own, mounted over the image's, that
  keeps `backend.allow_remote_without_auth: true` still opts in while `auth.mode` is `none`; the
  release's compose file sets `ARCH_AUTH_MODE=required` over it unless `.env` says `none`.
- `ARCH_ALLOWED_HOSTS` is required: compose refuses to start without it.
- **Secrets are files.** Put each secret in `./secrets`, readable by uid 10001, and name it in
  `.env` with the variable ending in `_FILE` (`ARCH_GIT_HTTPS_TOKEN_FILE`,
  `ARCH_GIT_HTTPS_PASSWORD_FILE`, `ARCH_GIT_SSH_PASSWORD_FILE`,
  `ARCH_ASSURANCE_MASTER_PASSWORD_FILE`). The inline variables still work, and the entrypoint logs
  a warning for each one set. `ARCH_ASSURANCE_MASTER_PASSWORD` together with its `_FILE` form is
  refused. A `_FILE` variable that names an unreadable or empty file stops the start. See
  [Secrets are files](docker-compose.md#secrets-are-files).
- The container's root filesystem is read-only. The live settings document is
  `/run/arch/settings.yaml`, written on every start from the template at
  `/app/config/settings.yaml` and the `.env` toggles; a settings file of your own is mounted
  read-only over the template.
- A compose file kept from 0.12 has neither of the volumes `arch-identity` and
  `arch-identity-journal`, which hold the identity store and the revocation journal. Take the
  current file or add both.
- The compose network has a fixed subnet (`172.30.53.0/24`) and Caddy a fixed address in it
  (`172.30.53.10`), the one proxy whose forwarding header is believed. Change
  `ARCH_NETWORK_SUBNET` and `ARCH_CADDY_ADDRESS` if the subnet collides with a network on the
  Docker host. Another reverse proxy is named in `ARCH_TRUSTED_PROXIES`.
- The Caddy profile is called `https`; `proxy` still selects it.
- The container is limited to `ARCH_MEMORY_LIMIT` (default `3g`). The image caps each PlantUML
  process at a 512 MB heap (`ARCH_PLANTUML_MAX_HEAP`) and stops an idle one after 60 seconds
  (`ARCH_PLANTUML_IDLE_SECONDS`); a diagram that needs more heap is reported as not drawn. See
  [Resource limits](docker-compose.md#resource-limits).
- The app's log keeps three files of 10 MB. Point Docker's log driver at your collector to keep
  more.
- **Backups.** `docker/backup-volumes.sh backup <directory>` backs up a serving deployment and
  `restore` puts it back. Add `./secrets` to your own backup, the identity pepper included: without
  the pepper every session and token stops working. Restore an identity store only through the
  script or `arch-identity restore`; the backend does not start over one that was copied back by
  hand. See [Volumes and backup](docker-compose.md#volumes-and-backup).

### Turning accounts on in any other installation

- Create the identity pepper, set `ARCH_IDENTITY_PEPPER_FILE`, set `auth.mode: required` with
  `auth.transport` and `auth.public_origin`, start the backend, and run
  `arch-identity init-administrator`. A backend with accounts does not start without the pepper.
  See [An installation updated from 0.12](access-configuration.md#an-installation-updated-from-012).
- Ordinary roles and system administrators do not reach the assurance store. Give a clearance
  (`clearance-green`, `clearance-amber`, `clearance-amber-strict` or `clearance-red`) and, for
  writing, `assurance-writer`, in every engagement, to the people who work in the store; giving
  either on one engagement or space is refused (`422`, `deployment_only_role`). See
  [The assurance store and clearance](access-configuration.md#the-assurance-store-and-clearance).
- Over plain HTTP with accounts, the store serves nothing above TLP:GREEN until a system
  administrator states another level under **Administration › Assurance store** or with
  `PUT /admin/api/access/assurance-transport`.
- Command-line tools and stdio bridges that reach a backend with accounts need a personal access
  token in `ARCH_TOKEN_FILE`. `GET /api/backend-identity` tells the backend's repository roots
  only to an account that administers the deployment, and answers `repo_roots: null` to anyone
  else. A tool that confirms which backend it reaches by those roots refuses when it is not told
  them: `arch-repair upgrade --commit` while a backend answers on the configured port, and
  `arch-write-cli` unless `ARCH_MCP_BACKEND_URL` names its backend. With a system administrator's
  token both are told the roots.
- Back up the identity store with `arch-identity backup`, and with it the revocation journal and
  the pepper file, which that command does not copy.

### Behind a reverse proxy

The backend reads a forwarding header only from the proxies named in `auth.trusted_proxies`. A
reverse proxy on the same host that was not declared there must now be named, for example
`trusted_proxies: ["127.0.0.1"]`; otherwise the proxy's address is taken as the address of every
client. The compose deployment names its Caddy container already.

On a backend without accounts, `arch-assurance unlock` and `lock` and the git credential the GUI
supplies are accepted only from the machine the backend runs on. A request that carries a header a
proxy adds (`Forwarded`, `X-Forwarded-For`, `X-Forwarded-Host`, `X-Forwarded-Proto`, `X-Real-IP`,
`Via`) is refused for them, also when the proxy runs on that machine: run the command line against
the backend's own port, not through the proxy.

### Repositories

- **Run `arch-repair upgrade --commit`** on every repository; the container does it on start.
  Format 8 renames the sequence message key `deactivate_target` to `deactivate_source` in stored
  sequence diagrams. Clients that write sequence messages must send `deactivate_source`.
- Activity, sequence and data-type diagrams declare structure rules. The verifier reports a stored
  diagram that breaks one as a warning (W430–W449), and a write of such a diagram is refused only
  for a rule the write itself breaks. See
  [Structure rules](../03-modeling/diagramming.md#structure-rules-of-activity-sequence-and-data-type-diagrams).
- An activity partition is a grouping of the steps it names with `step-contains`, and no flow
  starts or ends at one. A stored diagram with a flow at a partition is reported with W432, and no
  upgrade step rewrites it: name each grouped step with `step-contains` and let the flow run
  between the steps.
- Activity diagrams whose decision arms have no label are drawn without "yes" and "no" at their
  next render.
- Git hooks and a `core.fsmonitor` program configured in a served repository are no longer run by
  the backend.
- Where the backend holds a git credential, a repository whose origin is plain `http://` is not
  fetched, pulled or pushed (`409` over REST). Use an `https://` or SSH remote.
- `arch-init` no longer regenerates the diagram include files of an enterprise repository the
  deployment only pulls. A deployment that maintains the enterprise repository passes
  `--admin-mode` (the container does when `ARCH_ADMIN_MODE` is set).

### The assurance store

- The store (schema 7) and the security-signal store (schema 4) upgrade when first opened.
  Analyses, nodes, edges, groups, security snapshots and VEX assessments gain the engagement they
  belong to.
- On a server that serves one engagement, the store writes that engagement into every record that
  has none when it opens, and the assignment is kept. On a server that serves several, such records
  are shown only to readers of every engagement until a system administrator gives them to one,
  under **Administration › Assurance store** or with `POST /api/assurance/assign-engagement`
  (`{"engagement": "<name>", "dry_run": false}`).
- `TLP:AMBER+STRICT` is a level of its own between AMBER and RED. 0.12 did not know the level and
  treated content that carried it as TLP:RED. `TLP:CLEAR` names the lowest level and `TLP:WHITE` is
  still accepted. `storage.assurance.max_classification` takes the same names.
- **A VEX assessment is read and recorded only where its finding is seen.** The list and the
  record of the assessments of a component and vulnerability answer `404` unless a snapshot the
  caller may read reports that vulnerability in that component at that element. An assessment whose
  pair no remaining snapshot reports, for example after its snapshots were deleted, can be neither
  read nor revised until a scan reports the pair again. An assessment is recorded under the
  canonical vulnerability id that the findings list answers, not under an external identifier such
  as a CVE number.
- `arch-assurance backup` writes one file and refuses a target that exists.

### REST clients

- Lists and searches are paged: `limit` (default 50, at most 200) and `cursor`, answered as
  `{items, next_cursor, total}`. This covers entities, documents, connections, diagrams and a
  diagram's entities and connections, the searches, changes, candidates, scratchpads, icons, and
  the assurance lists (analyses, nodes, edges, groups, baselines, diagrams, publications,
  verification, coverage, risk register, completeness gaps, security components, findings and VEX
  revisions). A list key that had its own name (`usages`, `changes`, `candidates`, …) is `items`,
  and `count` is `total`. The entity and document lists no longer take `offset`. See
  [Response size](rest-api.md#response-size).
- List and search rows no longer carry `path`; detail reads keep it, relative to the repository
  that holds the file. A reference-search hit's `path` is relative too.
- `GET /api/assurance/nodes` rows no longer carry `attributes_json`, `content_text` or
  `created_at`; read them from `GET /api/assurance/nodes/{id}` or
  `GET /api/assurance/node-records?node_id=…` (at most 50 ids).
- The FMEA matrix is paged by element (`{rows, next_cursor, total}`); each failure mode names its
  occurrence evidence by `evidence_key` in a table stated once, and a cell lists every failure mode
  it holds.
- `GET /api/authoring-guidance` with no parameter answers `{type_index: …}`; with `domain=`,
  entries omit `permitted_connections`, which a request naming the type returns.
- `POST /api/viewpoints/execute` no longer answers `entity_ids`, `connection_ids`, `witness_steps`
  or an aggregation edge's `member_connection_ids`; it takes and answers `connection_limit`, capped
  by the new setting `viewpoints.execution_max_connections` (1000).
  `POST /api/viewpoints/execute-projection` answers only what an execution with the same limits
  returns, with the counts and `truncated`.
- A read whose answer exceeds its budget is refused with `422 response_too_large`; the details name
  `budget_bytes`, `response_bytes` and `narrow_by`.
- Security component and finding lists answer `visibility_limited` (boolean) in place of
  `withheld`, and the vulnerability impact answers it in place of `withheld_count`. Their rows
  carry `engagement`; the security metrics carry `basis_engagement`.
- A refused GSN publication may answer `effective_tlp: null`.
- Sync events name a repository as `"engagement"` or `"enterprise"` in `repo`, where they carried
  its path.
- `GET /api/entities/{id}` answers `404` for an id that is not an entity's.
- `GET /api/backend-identity` may answer `repo_roots: null`; see above.
- `POST /api/connections` to an enterprise element answers `201` or `200`, where it answered `500`,
  and its answer may carry `gar_source_id`, `original_source`, `gar_artifact_id` and
  `original_target`: the reference the connection was written through, and the element it stands
  for.
- `GET /api/sync/changes` lists a promoted element in one row, under its own id and type, where it
  listed the engagement's reference to it under an id of the reference's own.

### MCP clients

- Restart or reconnect MCP clients after the update to pick up the new tools and arguments.
- With accounts, the tool listing names the tools the caller may call at that address, so a client's
  tool list depends on who it signs in as: an account without clearance is listed no assurance
  tools.
- `detail` replaces `mode` on `artifact_query_read_artifact` and `assurance_fmea_matrix`, and
  `return_mode` on `artifact_verify` and `artifact_bulk_write`; the answer key follows. The old
  names are accepted for this release, and a call naming both is refused.
- List and search tools answer `{items, next_cursor, total}`, default 50 rows
  (`assurance_fmea_matrix` 15, `artifact_query_search_artifacts` 10). A field every row of a page
  shares is stated once under `every_row`. Rows no longer carry the file path or `repo_scope`;
  `artifact_query_read_artifact` states the path.
- Nulls are omitted from every tool answer, except a page's `next_cursor` and keys the output
  schema requires.
- `artifact_query_viewpoint(action='execute')` defaults to 10 entities and 20 connections (was 200
  entities; settings `viewpoints.execution_default_entity_limit_mcp` and
  `execution_default_connection_limit_mcp`), drops `entity_ids`, `connection_ids` and
  `witness_steps`, and includes the aggregation only with `detail='full'`. Read a chain with
  `artifact_query_witness_chain`.
- `artifact_query_viewpoint(action='list')` answers summary rows; `action='read'` answers one
  viewpoint whole.
- `artifact_authoring_guidance` with no argument answers `type_index`.
- An answer over its budget (32 KB for most tools) is refused in band with `response_too_large`.
- `assurance_list_nodes`, `assurance_list_bom_components`, `assurance_list_vulnerabilities` and the
  vulnerability impact answer `visibility_limited` in place of `withheld` or `withheld_count`.
- `artifact_query_list_artifacts` lists no enterprise-reference proxies unless their type is asked
  for. Neighbour and connection reads name a promoted element by its original id to a reader who
  reads the original.

### Development builds of 0.13.0

A security-signal store at schema 4, 5 or 6 and an assurance store stamped "8", written by a
development build of 0.13.0, must be recreated. No upgrade path is provided for a shape no release
wrote. Stores written by 0.12.2 upgrade in one step.

&nbsp;

## Updating from 0.13.x

0.14.0 changes no setting an installation must state. The steps below concern repositories, the image, the
access policy and clients.

- [Repositories in 0.14.0](#repositories-in-0140)
- [One backend per data directory](#one-backend-per-data-directory)
- [The Docker image in 0.14.0](#the-docker-image-in-0140)
- [Reviews and take-back in the access policy](#reviews-and-take-back-in-the-access-policy)
- [Viewpoints in 0.14.0](#viewpoints-in-0140)
- [REST and MCP clients in 0.14.0](#rest-and-mcp-clients-in-0140)
- [The assurance store in 0.14.0](#the-assurance-store-in-0140)

### Repositories in 0.14.0

**Run `arch-repair upgrade --commit`** on every repository; the container does it on start. It takes a
repository from format 8 to format 18:

- Format 9 removes `repo_roots` from the parameters of stored `viewpoint_execution` view derivations: it held
  an absolute path of the machine that wrote the diagram. A write that states it stores the derivation without
  it and answers a warning.
- Format 10 removes the rows of an entity's Properties table whose value is empty. They state nothing and have
  not been written since 0.13.0, so an older file made its first edit change the table as well; every other
  line is kept, and a table left with no rows takes the `(none)` placeholder row.
- Format 11 moves a C4 diagram's direction to its `direction` rendering option.
- Format 12 adds the source-evidence attributes (`Source Repository`, `Source Revision`, `Source Paths`) and
  `Lifecycle State` to the repository's copies of the attribute schemata of the structure and behaviour element
  kinds, and the first three to the metadata schemata of the ArchiMate relationships. A declaration the
  repository already makes under one of those names is kept as it is.
- Format 13 settles a repository viewpoint whose slug the product now ships: a definition with the shipped
  one's content is removed, and one with other content is kept under `<slug>-local`, with the diagram and
  matrix applications, pins and forks naming it respelled. The newly shipped slugs are
  `intent-to-implementation`, `requirements-without-realization`, `components-without-trace`,
  `group-overview`, `deployment` and `data-access`.
- Format 14 declares a role's `Assurance Clearance` in a role schema the repository already holds.
- Formats 15 and 16 state the box switches on every ArchiMate diagram. A diagram that states a ruled grouping
  states both `layer_boxes` and `type_boxes` as `own`; every other diagram that states no type box switch
  states `type_boxes: automatic`, so a diagram drawn with type boxes keeps them. A new diagram draws none
  until its author switches them on.
- Format 17 retypes a technology node's or device's aggregation of an artifact to assignment, with every
  diagram that records it. The report names those diagrams. The upgrade draws a generated diagram again; a
  hand-drawn one keeps its body, and the report says how to redraw it.
- Format 18 declares an entity's `specialization` as one slug or a list of them in an entity schema the
  repository holds as an earlier release shipped it.

The upgrade also removes an abandoned git index lock, reports a held one with its holder and since when, and
names clones that are ahead of or behind their remote (`clones_off_their_remote`).

After the upgrade, `artifact_verify` may report E309 on a diagram that records an element it neither draws nor
binds. Draw the element, or remove it from the diagram.

### One backend per data directory

A second `arch-backend` on the same workspace state or assurance data directory exits 1 and names the process
that holds it. Each directory holds a `.backend-serving.lock` file while a backend serves it. Stop an old backend
before starting the new one, and give each instance its own data directories.

### The Docker image in 0.14.0

The image carries GraphViz 14.1.5 built from upstream source, and a Java runtime cut to the modules PlantUML
uses. Other Java programs cannot run in it. A build downloads GraphViz's source from gitlab.com. The entrypoint
still runs the repository upgrade with `--skip-rule-findings`. Outside the image, the minimum GraphViz is
2.49.0; an older one draws with a warning.

### Reviews and take-back in the access policy

Enterprise reviews are decided by the `enterprise-maintainer` role. `--admin-mode` no longer grants it, and a
system administrator does not reach reviews without it. Give the role to whoever reviews. Taking a rejected
promotion back is the action `changes_take_back_promotions`: name it in a policy where it should be allowed.

### Viewpoints in 0.14.0

- **`requirements-coverage-gaps` and `component-traceability-gaps` are retired.**
  `requirements-without-realization` and `components-without-trace` replace them and return the
  gap list itself, read from modelled connections. A pin naming a retired slug is no longer listed,
  and is dropped when the pins are next saved; a diagram or matrix applying one is reported by the
  verifier as naming an unknown viewpoint, and a fork of one reports its origin as missing.
- **Viewpoints carry `role`** (`question` or `diagram-scope`), and every catalogue listing puts
  questions first. The 25 ArchiMate example viewpoints are diagram scopes.
- **`goal-realization`, `outcome-realization` and `requirements-realization` draw modelled
  connections only** (version 3). A diagram applying version 2 reports the version drift.

### REST and MCP clients in 0.14.0

Reconnect MCP clients after the update. Every answer-shape change is listed in
[the release's detail file](../../changelog-assets/0.14.0-detail.md#answer-shapes), and the retired REST
addresses in [the route map](../../changelog-assets/0.14.0-route-map.md). In short:

- REST refuses a query key a route does not declare (`422`), and the `among` reads are `POST`.
- Promotion takes no `connection_ids`, `exclude_connection_ids` or `exclude_connections`, and refuses a plan that
  states no outcome for a directed leaving relation.
- Withdrawing changes without `confirm` answers a preview.
- Several reads are paged or trimmed by default and take `detail` for the full shape.
- **`assurance_fmea_factors` no longer takes `detail`.** It has stated the evidence a page at a time
  since 0.13.0, and `detail` has had no effect since. A call that still passes it is refused; drop
  the argument and follow `next_cursor` for the rest of the evidence.
- **An occurrence judgement names the evidence rows it rests on.** `assurance_set_fmea_factor` and
  `POST /api/assurance/nodes/{id}/factor-assessments` take `cited_facts` for occurrence and refuse a
  `basis_digest` for it; the factor report publishes an empty digest for occurrence and states the
  rows in `occurrence_evidence.rows`. `rationale_draft` is now `fact_lines`. Occurrence judgements
  recorded before stay in force, rest on no cited row and report `awaits_review`.

### The assurance store in 0.14.0

- The store's schema moves to 8 on its next unlock: a factor judgement records the kinds of fact it
  rests on and whether its author's view was limited. Nothing needs to be run.
- New records default to TLP:CLEAR; a stored TLP:WHITE still reads as the lowest level.
- A `private-git` store has no unlock on the command line, and its recovery key exports only for a SQLCipher
  store.
