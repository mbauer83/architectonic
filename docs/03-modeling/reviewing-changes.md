# Reviewing Proposed Changes

An engagement proposes work to the enterprise repository by promoting artifacts and by
[submitting changes](proposing-changes.md) to promoted content. Both arrive as a working branch on
the enterprise remote. A reviewer reads that branch in the application, accepts the part that is
ready, and rejects the rest with a reason the engagement is shown.

Merging the branch on the git host still works. A change that reaches `main` that way reads as
accepted here.

&nbsp;

## Who reviews, and where

Reviews are answered by any deployment that can carry a decision out: its enterprise repository is a
clone with an `origin` remote, the one the engagements publish to, because an acceptance is pushed to
`main` there. A deployment that cannot answers each review operation with what it lacks and how to
provide it ([Reviewing proposed enterprise changes](../reference/access-configuration.md#reviewing-proposed-enterprise-changes)).
Admin mode plays no part in it.

Reading and deciding a review takes the deployment role `enterprise-maintainer`. No reader, writer
or admin role reaches it, and neither does being a system administrator; see
[Reviewing proposed enterprise changes](../reference/access-configuration.md#reviewing-proposed-enterprise-changes).
On an installation without accounts the one user reviews.

**Changes** in the header holds the **Reviews** entry for those who may review, with the number of
reviews that have anything left to decide. Where the deployment cannot carry a review out, a holder of
the role sees the entry with what is missing instead.

&nbsp;

## The list

**Reviews** lists every review with anything left to decide, oldest submission first. A row names
the engagement, who submitted and when, how many changes of which kinds the review carries, and how
many are open, accepted, rejected or cannot be accepted. A review leaves the list when its last
change is decided.

&nbsp;

## One review

A **change** is one artifact: an entity, a relation, a document, a diagram or an icon. A relation is
a change of its own, so a reviewer can take an entity without a relation that points at it. A file
on the branch that is no artifact, such as a group definition, is listed as a repository file.

Each change says where it stands:

| Standing | Meaning |
| --- | --- |
| open | `main` still says what the branch forked from. The change can be accepted. |
| already on main | `main` says what the branch says, through an earlier decision here or a merge on the git host. |
| main changed it after it was proposed | `main` moved under the change. It cannot be accepted; the engagement brings it onto the current version and submits again, or it is rejected. |
| accepted, rejected | A decision here named this change as it is now. |

The page shows the change in focus field by field: what `main` says now beside what the branch
would make it say. An added artifact is shown by the fields it fills.

### What a change needs

A change **needs** another when it cannot be on `main` without it:

- a relation needs the entities at its ends and the entities its associations name;
- a diagram needs the entities and relations it draws;
- a document needs the artifacts its prose links to;
- an entity needs the artifacts its address-valued attributes name;
- a removal needs the changes to everything on `main` that still refers to what it removes.

Only what the branch adds counts. A relation to an entity already on `main` needs nothing. A
repository file is needed by every other change, so the first acceptance takes it.

### Selecting

Checking a change also checks what it needs. Those rows say *included: needed by …* and are listed
again, under their own heading, when you confirm. Unchecking a change also clears what was included
for it and what needs it, and the page says what it cleared and offers **Undo**. The box in the
list's header selects every change that can be accepted.

A change that cannot be accepted has a disabled box and its reason on the row. A change that needs
it is disabled too and names it.

&nbsp;

## Accepting

**Accept** first shows what would be committed: the changes you chose, the ones included for them,
and whether the repository still verifies with them on `main` as it is now. Nothing is written
until you confirm.

An acceptance is one new commit on `main`. Artifacts are taken from the branch exactly as proposed;
relations are carried one by one, because a relations file may hold others you left open. The whole
repository is verified as on every enterprise save, and the commit is pushed without force. Its
message names the engagement, the branch it was reviewed from and the decision, and an optional
note of yours.

An acceptance is refused, with nothing written, when:

- a chosen change is different on the branch from what you read — read the review again;
- a chosen change is no longer open;
- the selection leaves out something it needs, or needs a change that cannot be accepted;
- the selection takes an entity and leaves out an open relation the entity owns (see below);
- the repository would not verify — the answer carries the verifier's findings;
- `main` moved twice while the commit was being pushed.

You can accept several times. What is left stays open.

### An entity and the relations it owns

An entity is decided together with the relations it owns. Accepting the entity while one of its
relations stays open would leave that relation stated nowhere once the rest is rejected: `main` would
hold the entity without it, and the proposing engagement holds only a reference to the entity, which
cannot own a relation. So the acceptance is refused, naming each such relation by its two ends, and
the dialog offers three ways on:

- **Accept the relations too** — the relations are checked, with the entities at their other ends;
- **Leave both for the rejection** — the entity, and anything else the relation needs, is unchecked;
- **Drop the relations** — the entity is accepted and the relations are rejected in the same act.
  They are listed under *Dropped* before you confirm, the review's history records the rejection,
  and the proposing engagement's notice names them.

&nbsp;

## Rejecting

**Reject** covers everything still open, including changes `main` moved under, and requires a
reason. Nothing reaches `main`. The engagement is shown the reason.

A rejection is of a change as it was read. If the engagement changes the same artifact again and
submits, the new version is open and gets its own decision.

&nbsp;

## After the last decision

When nothing on a review is open, its branch is deleted on the remote. The review can still be read
at its address: every change with how it was decided, and the history of decisions. The fields of a
change are no longer shown, because the branch that held them is gone.

&nbsp;

## What the engagement sees

In the proposing engagement, an accepted change closes as `integrated`, as it does after a merge on
the git host. A rejected change closes as `rejected` and keeps who rejected it, when and why.

Each rejection also appears as a notice at the top of **Proposed changes**: the reviewer, the
reason, and the changes and promotions it named. **Dismiss** removes the notice for the whole
engagement. A notice that is not dismissed goes after `reviews.rejection_notice_days`. The header
counts the notices still shown. The rejected changes keep the reason after the notice is gone, and
a rejected promotion can still be taken back
([Taking a rejected promotion back](proposing-changes.md#taking-a-rejected-promotion-back)).

&nbsp;

## The decision record

Every decision is recorded on the branch `arch/review-decisions` of the enterprise remote, one
small file per decision: the review, who decided, when, the changes, and the reason of a rejection
or the commit of an acceptance. The branch has a history of its own and is never merged into
`main`. Proposing deployments read rejections from it.

The reviewing deployment compacts the branch once a day: decisions older than
`reviews.decision_retention_days` are dropped and the branch's history is replaced, so the logins
and reasons it holds are kept for one retention period. The accept commits on `main` are ordinary
commits and stay.

&nbsp;

## Settings

In `config/settings.yaml` ([Configuration](../reference/configuration.md#configsettingsyaml--backend)):

| Setting | Default | Applies on | Meaning |
| --- | --- | --- | --- |
| `reviews.rejection_notice_days` | 90 | proposing deployments | Days an engagement is shown a rejection it has not dismissed |
| `reviews.decision_retention_days` | 365 | the reviewing deployment | Days a decision is kept on `arch/review-decisions` |

&nbsp;

## On every surface

| Act | REST | MCP tool |
| --- | --- | --- |
| List the reviews | `GET /api/reviews` | `artifact_list_reviews` |
| Read one review | `GET /api/reviews/{review_id}` | `artifact_read_review` |
| Accept | `POST /api/reviews/{review_id}/accept` | `artifact_accept_changes` |
| Reject what is open | `POST /api/reviews/{review_id}/reject` | `artifact_reject_changes` |
| List the engagement's notices | `GET /api/change-notices` | `artifact_list_change_notices` |
| Dismiss a notice | `DELETE /api/change-notices/{notice_id}` | `artifact_clear_change_notice` |

A review is addressed by its id, the branch name without `arch/work-`. A decision names each change
by its kind, its id and the digest the review read gave for it, so nothing is decided that was not
read. An accept takes exactly the changes named unless `include_needed` is set, which also takes
the open relations the chosen entities own; `drop_relations` names relations owned by an entity
being accepted that are rejected in the same act, and the answer lists them under `dropped`;
`dry_run` answers what would be committed and changes nothing.

&nbsp;

*Next: [Views & exploration →](views-and-exploration.md)*
