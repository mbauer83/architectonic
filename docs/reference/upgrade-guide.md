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
- [What a clean report does and does not mean](#what-a-clean-report-does-and-does-not-mean)
- [Updating from 0.11.x](#updating-from-011x)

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

0.13.0 adds accounts. An installation updated from 0.12.x keeps running without them
(`auth.mode: none`) and needs nothing new. Before the first start with `auth.mode: required`, create
the identity pepper and name it in `ARCH_IDENTITY_PEPPER_FILE`; a backend with accounts does not
start without it. [An installation updated from 0.12](access-configuration.md#an-installation-updated-from-012)
lists the steps, and [Docker Compose Deployment](docker-compose.md#secrets-are-files) the secret
file for a container.
