# Git Sync & Promotion

Architecture changes accumulate as file edits, then reach git in two explicit steps: *saving*
(committing locally) and, for enterprise changes, *submitting for review* (pushing a branch).
Promotion moves selected content from an engagement repo up to the enterprise baseline.

&nbsp;

## Promotion

Promotion is a one-way transfer of an explicitly selected set of entities and connections from
engagement to enterprise.

- **Conflict detection** matches by both `(artifact_type, normalized_name)` and
  `(artifact_type, id_suffix)`. The same entity renamed in one repo is caught by the ID match;
  the same name with a different ID is caught by the name match.
- **Resolution strategies** — accept engagement version, accept enterprise version, or manual
  merge.
- **Blocked** when the engagement repo's schemata are not supersets of the enterprise schemata
  (per-violation error) — covers attribute/frontmatter/document schemas, and, for a promoted
  entity or connection carrying a specialization, the specialization itself plus its attached
  profile (inline attributes or attachment schema file): a specialization declared only in the
  engagement repo's own `.arch-repo/specializations.yaml` (not shipped by the ontology module
  and not also declared in the enterprise repo) blocks promotion with an actionable message.
- **Blocked** when a promoted diagram or matrix carries a `viewpoint:` application referencing
  an engagement-only [viewpoint](../03-modeling/viewpoints.md) definition: the definition, at
  the exact pinned version, must be promoted alongside it. The match is **exact-version** — a
  newer enterprise definition does not by itself satisfy an older engagement pin; re-pinning to
  the enterprise version is a separate, explicit promotion step. A promoted viewpoint
  definition is itself validated transitively (its own scope/query attribute references must
  resolve in the enterprise repo).
- **Asymmetric references** — enterprise entities may reference only enterprise entities;
  engagement entities may reference both. The verifier enforces this.

Run promotion through the `↑ Promote` GUI view, the `artifact_promote_to_enterprise` MCP tool,
or REST.

### Relations that go along

A promoted entity takes every relation it owns along, to a target that is promoted with it or
that the enterprise repository holds. The plan names them under `connection_ids`. They are not a
selection: a request names entities, documents and diagrams, and the `↑ Promote` view offers no
connections to tick. The specialization of every relation that goes along is checked against the
enterprise repository, as an entity's is. REST and the MCP tool answer the same plan.

### Relations that cannot go along

A promoted entity is replaced in the engagement by a reference to its enterprise copy, and a
reference is never the source of a directed relation. A relation the entity owned to an entity that
stays in the engagement therefore cannot go along. The plan lists each one under
`leaving_relations`, with what happens to it:

| Outcome | Applies to | Effect |
| --- | --- | --- |
| `rehome` | A relation that says the same of both ends, such as an association | The relation is stored with the engagement entity instead, unchanged. Applied without asking. |
| `downgrade` | A directed relation, where the ontology permits an association between the two types and the engagement entity does not state one already | An association owned by the engagement entity stands for the relation. |
| `leave_behind` | A directed relation | Nothing stands for the relation. |

State `downgrade` or `leave_behind` per relation in `relation_outcomes`, keyed by the relation's
id; each row's `choices` names what may be stated for it. A plan with a directed relation that has
no stated outcome is refused with a schema error naming the relation, and nothing is written. The
`↑ Promote` view shows the same list with no choice preselected and keeps **Promote** disabled until
each relation has one. Adding the relation's target to the selection carries the relation to the
enterprise repository with both ends, and it leaves the list. A relation is never reversed.

The reference records where the artifact lay in the engagement, the engagement commit it was
promoted on, and the original of each relation in the list, under `promoted-from` in its
frontmatter. Taking a rejected promotion back reads that record
([Proposing changes](../03-modeling/proposing-changes.md#when-a-reviewer-rejects)).

### An entity the enterprise repository already holds

Where a selected entity matches an enterprise entity of the same type and name, the plan lists it
under `conflicts`, and `conflict_resolutions` states which version is kept: `accept_enterprise`,
`accept_engagement`, or `merge` with the merged fields. Whichever is kept, the engagement's entity
is replaced by a reference to the enterprise entity, named by the enterprise's id for it, and its
relations follow the rule above:

- a relation whose target the enterprise repository holds goes along and is owned by the
  enterprise entity;
- a relation both versions state is kept once. The enterprise's statement stands, except under
  `accept_engagement`, where the engagement's replaces it. A warning names the statement that is
  not kept;
- a relation whose target stays in the engagement is listed under `leaving_relations` and needs
  its outcome like any other.

Where the engagement already held a reference to the enterprise entity, that reference is used and
is not rewritten. A warning names each relation whose original could therefore not be recorded.

### When the plan changes before it is carried out

Execution plans again from the selection, so the enterprise repository can have changed since the
plan was read: an entity of the same name may have arrived and turned an addition into a conflict.
Every plan answers `plan_digest`, a digest of what it would do: the artifacts added, the relations
that go along, the relations that leave and their outcomes, the conflicts with the enterprise
artifact each is held as and what it holds, and the originals to replace. Send it back with the
execution (`plan_digest` over REST and MCP), and an execution whose own plan differs is refused with
nothing written, naming the parts that changed: `409` over REST, an error over MCP. To carry out the
plan as it then stands, state `accept_current_plan`. An execution that sends neither is carried out
and its answer warns that nothing was compared. The `↑ Promote` view sends the digest of the plan it
shows, and reads the plan again after a refusal.

### When the enterprise side fails

A promotion whose enterprise side fails verification, or stops partway, is undone in the
enterprise checkout: each file it copied in is removed and each file it changed is put back.
Nothing else in the checkout is touched, so a file another writer saved there meanwhile stays.
Work left unsaved before the promotion is unsaved again afterwards. If another writer committed
in the checkout while the promotion ran, the commit stays where it is, and a warning in the
answer says so.

### When the engagement side does not complete

The enterprise side of a promotion is verified and committed first. Each promoted engagement
artifact is then replaced by a reference. The enterprise side is not undone if that second step
fails, because the copies it holds may be the only ones left. The answer lists every promoted
artifact under `replacements`, as `replaced` with its reference or `still_original` with the
reason, and a warning names each original still held. The `↑ Promote` view shows both.

Promoting the same selection again completes the step. The plan lists each selected artifact the
enterprise holds while the engagement still holds the original under `originals_to_replace`, and
executing it replaces each with a reference without writing to the enterprise repository again.

&nbsp;

## Saving — engagement

| Surface | How |
|---|---|
| GUI | "Save Changes" → commit message; optional immediate push |
| MCP | `artifact_save_changes(message="…", target="engagement")` |
| REST | `POST /api/sync/engagement/save` `{"message": "…", "push": true}` |

With `push=true` (default) the commit is pushed to the remote branch immediately.

&nbsp;

## Enterprise — branch-based review workflow

Enterprise changes follow a three-step lifecycle that works with any git host without API
integration:

```
 promote artifacts ──► save (commit) ──► submit for review (push branch → open PR manually)
   [accumulating]        [accumulating]         [pending]
                                                   │
                              [synced] ◄───────────┘  auto-detected when the branch
                                                       content lands in origin/main
```

- **Accumulating** — the first enterprise write creates an isolated working branch (e.g.
  `arch/work-20260425-143012`); later promotions accumulate on it. The enterprise read view
  always reflects branch content.
- **Saving** — commits the working branch without pushing
  (`artifact_save_changes(target="enterprise")` / `POST /api/sync/enterprise/save`). Save
  commits (engagement and enterprise) run the artifact verifier over the whole working tree
  first — a tree holding a malformed manual edit rejects the save with no commit and no
  state change. Submit's push and Discard's branch cleanup are the content-neutral
  exceptions: they introduce no artifact content and skip verification.
- **Submitting** — pushes with upstream tracking and marks pending; the returned branch name
  is used to open a PR (`artifact_submit_for_review()` / `POST /api/sync/enterprise/submit`).
  Where the push URL is on GitHub, GitLab (gitlab.com) or Azure DevOps, in its ssh or https form,
  the response carries `review_url`, the platform's page for opening the pull request from that
  branch against `main`. The GUI shows it as **Open the pull request** after the submit and in the
  **Changes** menu while the submission awaits review. An ssh host alias such as
  `github.com-personal` is linked only when `~/.ssh/config` gives it a `HostName` on one of these
  platforms. Other remotes, self-hosted instances among them, get no link.
- **Auto-merge detection** — the sync loop polls `origin/main`; when the branch content is
  detected there (content diff, so squash/rebase merges are handled), it checks out `main`,
  pulls, and transitions to *synced*.
- **Discarding** — `artifact_withdraw_changes(confirm=True)` /
  `POST /api/sync/enterprise/withdraw`. Discard requires a clean tree and rejects when there
  is nothing to discard (never a silent success). A pending discard is an idempotent
  desired-state transition — remote ref deleted, checkout `main`, local branch deleted,
  state cleared — where every already-satisfied step counts as success, so a retry after a
  partial failure converges. A promotion among the discarded changes is taken back in the
  same act: the engagement's original is restored, with its relations, and its reference is
  removed. The answer names each promotion taken back (`taken_back`) and anything that could
  not be restored (`not_taken_back`). Called without `confirm`, it names the promotions a
  discard would take back (`promotions_to_take_back`) and changes nothing; the GUI's Discard dialog lists them
  before you confirm.

The workflow controls live in the header's **Changes** menu next to the repository status
chip; each action appears exactly when the sync lifecycle offers it AND the backend's
per-intent authority allows it (a fetch/upstream fault still allows the local Save that
resolves a dirty tree while denying promotion, Submit, and remote-touching Discard).

State is persisted in `.arch/enterprise-sync.json` (versioned, with a typed sync-health
overlay) and survives restarts.

An engagement that holds no authority over enterprise content reaches this workflow a second way:
editing a promoted artifact records a change, and submitting the changes it is holding replays them
onto this same working branch and publishes it. See
[Proposing changes](../03-modeling/proposing-changes.md).

&nbsp;

## Continuous git sync

When a repo is configured as a git repo, the backend runs a background sync loop (default 60s).

**Engagement** — fetch every cycle; `git pull --ff-only` when clean and behind;
`git pull --rebase` when there are local commits; abort cleanly and emit a conflict event on a
rebase conflict.

**Enterprise** — *synced*: fetch + fast-forward; *accumulating*: fetch only, emit a divergence
event if `origin/main` moved ahead; *pending*: fetch + content-diff to detect a merge, then
transition to *synced*.

In all cases writes are briefly blocked during pull/checkout, the block auto-lifts after 60s
if a sync fails, and the artifact index refreshes (and the GUI is notified via SSE) after any
pull or transition.

&nbsp;

## Git authentication

SSH and HTTPS remotes are both supported. Credentials are never written to disk — they are
held in process memory and injected into git subprocesses via a temporary askpass helper.

`arch-backend` and `arch-init` probe configured remotes and prompt on the terminal only when
credentials are required. Both the fetch URL and every push URL of `origin` are probed, so a
remote that fetches over https and pushes over ssh is asked for both credentials. For `--daemon`, prompting happens in the foreground parent before
the daemon forks. For CI / non-interactive use, set environment variables to skip prompting:

```bash
export ARCH_GIT_SSH_PASSWORD="my passphrase"   # SSH key passphrase
export ARCH_GIT_HTTPS_TOKEN="ghp_…"             # personal access token (no username needed)
# …or an explicit username + password/token instead (takes precedence over the token):
export ARCH_GIT_HTTPS_USERNAME="my-user"        # HTTPS username
export ARCH_GIT_HTTPS_PASSWORD="my-token"       # HTTPS password or token
```

`ARCH_GIT_HTTPS_TOKEN` is the simplest option for GitHub/GitLab, which ignore the username
for token auth; the same variable works identically for `arch-backend`, `arch-init`, and the
container entrypoint, since they share one credential-resolution layer.

To keep the token out of the environment entirely, put it in a file and reference the path
— via `ARCH_GIT_HTTPS_TOKEN_FILE` or the CLI flag (a path, never the token value itself):

```bash
uv run arch-backend --daemon --git-token-file /run/secrets/git_pat
uv run arch-init    --git-token-file /run/secrets/git_pat
```

A daemon started this way inherits only the file *path*, then re-reads the file itself. The
other git secrets have the same file form: `ARCH_GIT_HTTPS_PASSWORD_FILE` and
`ARCH_GIT_SSH_PASSWORD_FILE`. A file that is named and cannot be read, or is empty, stops the
command with a message naming the variable.

> A PAT only authenticates `https://` remotes. SSH remotes use a key pair; the SSH-side
> secret is the key passphrase (`ARCH_GIT_SSH_PASSWORD`), not a token.

### Credentials asked for in the GUI

A backend started without a terminal, or with no credential for a protocol it later needs, may
have a save, submit or discard refused by the remote. The refusal is answered with the error code
`git_credentials_required`, which names the protocol (`ssh` or `https`) and the remote URL (with
any userinfo removed). The GUI then asks for the SSH key passphrase or the HTTPS token and an
optional username, and repeats the operation.

The GUI sends the credential once, to `PUT /api/sync/credentials`. The backend:

- accepts it only from the loopback with the `X-Arch-Operator-Request` header, the condition
  `arch-assurance unlock` is held to. A page from another origin cannot send that header, and a
  backend reached through a reverse proxy refuses the request;
- checks it against each configured remote that uses the protocol, over both the fetch and the
  push URL. A refused credential is answered with `git_credentials_required` and
  `rejected: true` and is not kept, and the GUI asks again;
- keeps an accepted credential in memory until it stops. It is never written to disk or to the
  log, and no response contains it.

There is no MCP tool for supplying a credential, by design: an agent session would have to hold the
secret in its context to pass it on. An MCP save or submit that the remote refuses returns the same
message, which tells the person to enter the credential in the GUI or to set
`ARCH_GIT_SSH_PASSWORD` / `ARCH_GIT_HTTPS_TOKEN` and restart the backend.

An SSH key held by a running `ssh-agent` needs no passphrase here.
