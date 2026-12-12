# How a change reaches the model and the enterprise

The same file is bundled by every skill that makes or explains changes. It says how a change travels; the skill that
sent you here says what to change and when.

## Who owns what you are changing

Read the artifact with `repo_scope="engagement"`. Found: the engagement owns it, and an edit writes it. Not found, but
found with the default scope: it is **enterprise content** promoted earlier, and an edit is recorded as a **change**
instead of written. `artifact_query_caller_access` answers your roles: writing needs a writer role in the engagement;
saving, candidates and group management need it on the whole engagement, not one space.

## The routes

| Situation | Route | MCP | REST | GUI |
|---|---|---|---|---|
| Your engagement's content, written | **Save**: commit, and push by default | `artifact_save_changes(message="…")` (`push=false` commits only) | `POST /api/sync/engagement/save` | **Save Changes** in the **Changes** menu |
| Enterprise content you edited | The edit is a **change**; list, then **submit** for review | `artifact_list_changes`, `artifact_submit_changes(artifact_ids=[…])` | `GET /api/changes`, `POST /api/changes/submit` | **Changes › Proposed changes** |
| A change whose artifact moved upstream (`condition: stale`) | **Rebase**: clean, already upstream (discard it), or conflicting | `artifact_rebase_change(artifact_id=…)` | `POST /api/changes/{id}/rebase` | **Bring onto the current version** |
| A change you take back | **Discard**; a submitted one leaves the branch first | `artifact_discard_change(artifact_id=…)` | `DELETE /api/changes/{id}` | **Discard** |
| Engagement content the enterprise should hold | **Promote**: plan, resolve, execute; then save to the enterprise branch and **submit for review** | `artifact_promote_to_enterprise(entity_id=…)` (a plan until `dry_run=false`; execute with the `plan_digest` the plan answered), `artifact_save_changes(message="…", target="enterprise")`, `artifact_submit_for_review(dry_run=false)` | `POST /api/promote/plan`, `/api/promote/execute`, `/api/sync/enterprise/save`, `/api/sync/enterprise/submit` | **Promote**, **Changes** |
| Enterprise work not yet submitted, to be dropped | **Withdraw** (destructive) | `artifact_withdraw_changes(confirm=true)` | `POST /api/sync/enterprise/withdraw` | **Changes › Discard** |
| References to enterprise artifacts the enterprise no longer holds | **Clean up**: plan, then remove the references and the relations naming them | `artifact_cleanup_broken_references()` (a plan until `dry_run=false`) | `POST /api/connections/cleanup-broken-refs` | **Changes › Proposed changes › Check for broken references…** |
| Where a save or a review stands, and whether a clone is ahead of or behind its remote | Read the sync state (`upstream` on each repository) | `artifact_query_sync_status` | `GET /api/sync/status` | the repository status chip and the **Changes** menu |

Every write here is the person's decision. Show the dry run or the list first, say what will be committed or
published, and act only when asked. A save is verified first and refused while an error stands.

Promotion plans again when it executes. Pass the `plan_digest` its dry run answered: an execution whose plan changed
since is refused, naming what changed, and nothing is written. `accept_current_plan=true` carries out the plan as it
then stands; with neither, the answer warns that nothing was compared.

The cleanup of broken references keeps a reference whose rejected promotion can still be taken back
(`awaiting_take_back`), and refuses, its plan too, while the enterprise checkout is behind its remote: update the
enterprise copy first. An enterprise clone ahead of its remote on `main` is not synchronised until its commits are
published or dropped.

## Review

Submitting pushes a branch to the enterprise remote; the answer carries the branch and, for GitHub, GitLab and Azure
DevOps remotes, `review_url`, the page that opens the pull request. A person opens it there. The product notices the
merge by content and closes the changes as `integrated`; a branch that went away unmerged returns its changes to
`draft`.

Review inside the application is being built. On the deployment that serves the enterprise repository, a person with
the role `enterprise-maintainer` lists the open review branches with `artifact_list_reviews` (`GET /api/reviews`):
per artifact, what `main` says beside what the branch would make it say. Accepting and rejecting there are not
available yet; until they are, the reviewer accepts on the git host. Elsewhere the list answers that the deployment
reviews nothing.

## Lifecycle words

The product's status words differ by kind. When a person says:

| They say | An element | A decision record | A candidate architecture | A recorded change |
|---|---|---|---|---|
| draft, proposed | `draft` | `draft` | `draft`, or `candidate` when offered | `draft`, `submitted` |
| released, approved, in effect | `active` | `accepted` | `integrated` (applied) | `integrated` |
| archived, retired, replaced | `deprecated` | `superseded` (or `rejected`) | `rejected`, `superseded` | `abandoned` |

Status is set with the edit of the artifact itself. A whole area is retired by archiving its group.
Promotion to the enterprise is a separate step from any status: an `active` element may stay in its engagement.

## Without a write role

A reader cannot save, edit or propose. Write the finding for the element's owner instead: the elements by name with
their GUI addresses (`<deployment>/entities/<id>`), what the model says, what you found, why it matters, and the
change you suggest. Hand it to the person to pass on. The product holds no finding record yet.
