# Proposing Changes to Promoted Content

An engagement repository holds a reference to each artifact promoted to the enterprise
repository, not the artifact itself. Editing one therefore has nowhere local to write. Instead of
refusing the edit, the repository records it as a **change**: a statement of what the artifact
should say, held here until somebody upstream accepts it.

There is no separate "propose" action. You edit; it is recorded, because that is the only thing
an edit to content you do not own can be.

&nbsp;

## The lifecycle

```
 edit a promoted artifact ──► draft ──► submitted ──► integrated
        [recorded here]                   │   │         [upstream carries it]
                                          │   └──────► rejected
                                          │             [a reviewer said no, with a reason]
                          draft ◄─────────┘  the branch went away undecided
```

| State | Meaning |
| --- | --- |
| `draft` | Recorded here. Nobody upstream has been asked to look. |
| `submitted` | Replayed into the enterprise repository and published on a review branch. |
| `integrated` | Upstream carries the change's effect. The record is kept, not deleted. |
| `rejected` | A reviewer rejected it. The record keeps who, when and the reason. |
| `abandoned` | Taken back. The record is kept as evidence it existed. |

A terminal record is never changed again, and never removed — a change somebody reviewed leaves a
trace whatever became of it.

&nbsp;

## Seeing what you are holding

**Changes** in the header opens **Proposed changes**, which lists every live change. A row names the artifact, not the change file: you
did not author that file and have no use for its id. For each changed field it shows what the
change asks for beside what the artifact says now, so a change needing attention can be acted on
without opening anything else.

![Proposed changes: a draft change on the current version of its artifact, showing the proposed summary beside the enterprise wording, and a submitted change whose artifact has moved on, offering to bring it onto the current version](../media/proposed-changes.png)

A promotion is not a change: it writes the promoted artifacts onto the enterprise working branch. While
that branch holds anything, **Proposed changes** shows where it stands above the list, with the step it
needs next. **Save enterprise changes** commits what the branch holds, and **Submit for review**
publishes it to the enterprise remote, where an enterprise maintainer reviews it
([Reviewing proposed changes](reviewing-changes.md)). The same actions are in the **Changes** menu. A
completed promotion links to this page.

An artifact carrying changes is marked wherever it is read. The marker says which fields are
proposed and whether anyone upstream has been asked yet — a read never silently blends a proposal
into the enterprise baseline.

&nbsp;

## Submitting

**Submit** on that page takes the changes you are holding, in the order shown, and:

1. replays each recorded edit into the enterprise repository through its own authorised writer;
2. commits the result on the enterprise working branch, verifying the whole tree first;
3. pushes that branch and marks the changes submitted — only once the remote confirms the ref.

The branch is the unit of review, and it is the same working branch promotions accumulate on: one
branch, one review, whatever it carries.

A submission is refused, with nothing written, when:

- **the enterprise repository has unsaved work** — the commit stages the whole tree, so submitting
  would publish that alongside the proposed changes;
- **upstream already says what a change asks for** — there is nothing to put in front of a
  reviewer, and the remedy is to discard the change;
- **a change no longer applies** to the artifact as it stands — rebase it first;
- **two changes write the same field of the same artifact** — whichever replayed second would
  silently overwrite the other, so the pair is refused rather than ordered.

&nbsp;

## When upstream moves

The enterprise branch moves while proposals wait, so a change going stale is the ordinary case
rather than an error. **Bring onto the current version** re-applies the recorded edit where it can
be judged and reports one of three outcomes:

- **clean** — it still applies and still verifies; the change now records the version it was
  proven against;
- **already upstream** — the artifact says what the change asked, so discard it;
- **conflicting** — the verifier's own refusal, and nothing is written.

Rebasing a change that has already been submitted does more: the branch a reviewer is reading
cannot be rewritten under them, so a replacement branch is opened on the current head, the whole
submitted set is replayed onto it, and it is published. The branch it replaces is retired once its
successor is established. Where the branch carries work the set does not account for — promoted
content, most often — the rebase is refused and says what it found, because a replacement would
not carry it.

&nbsp;

## Taking a change back

**Discard** ends a change and keeps the record. A change that is still a draft is taken back
directly.

A change already on a published branch is not: taking it back here would not take it off the
branch a reviewer is reading. Discard the submission first — the branch goes, and the changes it
carried return to `draft`, where each can be revised or discarded normally.

&nbsp;

## Integration

Whether upstream has taken up a change is decided by **content against `origin/main`**, never by a
commit id, so a squash or rebase merge is handled like any other. When the enterprise artifact
carries a change's effect, the change closes as integrated on the next reconciliation. A review
branch is taken down once upstream holds everything on it.

A change still submitted when no branch is published and no decision names it — the branch was
deleted on the git host, or merged in part there — returns to `draft`. It was not rejected and it
was not accepted; it is simply no longer in front of anybody, and you can revise it or send it
again.

&nbsp;

## When a reviewer rejects

A reviewer of the enterprise repository can reject what is open on your branch, with a reason
([Reviewing proposed changes](reviewing-changes.md)). On the next reconciliation each change the
rejection names closes as `rejected` and keeps who rejected it, when and why. A change you revised
and submitted again after the decision is not closed by it.

The rejection is also shown as a notice at the top of **Proposed changes**, naming the reviewer, the
reason, and the changes and promotions concerned. **Dismiss** removes it for the whole engagement;
otherwise it goes after 90 days, or the number the deployment sets in
`reviews.rejection_notice_days`. **Changes** in the header counts the notices still shown.

### Taking a rejected promotion back

A rejected promotion leaves the engagement holding a reference to an artifact that will not reach
the enterprise baseline. **Take back into this engagement** on the notice undoes every promotion
the notice names in one act:

- each artifact is restored from the rejected branch to the place it lay before it was promoted;
- its relations are restored as they were: a relation that had been stored with another engagement
  entity returns to it, an association that stood for a downgraded relation is replaced by the
  relation itself, and a relation left behind is stated again;
- every relation that named the reference names the artifact again, and the reference is removed;
- the artifact leaves the enterprise checkout where its working branch still holds it.

The button first shows what would be restored and where, with the number of relations each
artifact states again, and writes only when you confirm. While it works, the button is disabled and
says so; this holds for every long act on promotion and review: promoting, saving, submitting,
accepting, rejecting, taking back and removing broken references. Both repositories are verified
as a whole, and a finding the act would introduce stops it with nothing changed. A relation whose
target the engagement no longer holds is named as not restored, and so
is a rejected relation whose owning entity was accepted — the reviewer dropped it — because the
engagement holds only a reference to that entity, which cannot own a relation.

Withdrawing the enterprise changes before any review (**Discard Submission**) takes back the
promotions among them in the same act, in the same way; the dialog names them before you confirm.

A promotion of an entity the enterprise repository already held one like is taken back as well.
The engagement's own entity returns to the place it lay, as it was on the engagement commit it was
promoted on, with every relation it stated then, and the reference to the enterprise entity is
removed. The enterprise entity stays as it is. This needs the reference the promotion wrote: where
the engagement had referred to the enterprise entity before the promotion, the reference stays. A
rejected change the engagement recorded against an enterprise artifact is not a promotion and stays
as it is.

Dismissing a notice, or its expiry, does not end taking back. A dismissed or expired notice whose
promotions are not taken back stays at the top of **Proposed changes**, marked as no longer shown,
with **Take back into this engagement**; it goes once they are taken back. Over REST and MCP the
take-back accepts the notice's id whether the notice is shown or not, and the notice list names
such notices when asked with `with_take_back_left` (each with `shown: false`). This lasts as long as
the deployment holds the decision record (`reviews.decision_retention_days`). Every notice says
whether anything on it is left to take back (`take_back_left`).

A rejection concerns only the promotions made before it was decided. Once its promotions are taken
back, the notice offers nothing more, and promoting the artifact again does not change that: the new
promotion is not the rejected one. A take-back of a notice with nothing left is refused, over REST
with a 409 and over MCP with a `conflict` error, and the GUI says that nothing is left to take
back.

The cleanup of broken references removes the engagement's references to an enterprise artifact the
enterprise no longer holds, with the relations that name them. In the GUI it is **Check for broken
references…** at the foot of **Proposed changes**: it lists what would be removed and removes it only
when you confirm. Over MCP it is `artifact_cleanup_broken_references`, which plans unless called with
`dry_run=false`; over REST, `POST /api/connections/cleanup-broken-refs`, with the same answer; and the
same from the command line.

Until a rejected promotion is taken back, the cleanup leaves its reference and
the relations that name it in place, and lists the reference under `awaiting_take_back` with the
notice, whether the notice is still shown (`notice_shown`), and where the artifact is restored from
(`restore_from`).

The cleanup reads a reference as broken when the enterprise repository holds no entity, document or
diagram under the id it stands for, as the verifier reads it. It reads the enterprise checkout as it
stands, so a reference to something only the remote holds would read as broken. While the checkout is
behind its remote, as last fetched, the cleanup refuses and asks you to update the enterprise copy
first; its dry run refuses the same way. Over REST the refusal is a 409, over MCP a `conflict` error,
the GUI shows the reason, and the command line exits with status 1. An answer that is not refused says how many commits the checkout is behind
(`enterprise_behind`: 0, or null where the checkout tracks no remote).

A notice that names nothing but the promotions taken back is dismissed with the act, and the answer
says so (`notice_dismissed`). A notice that also names a rejected change, or a promotion that could
not be taken back, stays until it is dismissed or expires.

A reference written by an earlier release records no origin. For it the place and the relations
are read from the engagement's git history, from the commit the promotion was made on. Where the
history does not hold them either, the artifact returns to the path the enterprise repository gave
it.

Over REST this is `POST /api/change-notices/{notice_id}/take-back`, and over MCP
`artifact_take_back_promotions`. Both answer a dry run unless `dry_run` is `false`.

&nbsp;

## Where this does not apply

An **admin deployment** writes the enterprise repository directly, and editing promoted content
there changes it rather than recording anything. The change-proposal path is for a deployment that
holds no authority over enterprise content, which is the ordinary engagement.

Every operation is available on all three surfaces — the GUI, the REST API, and the MCP tools
(`artifact_list_changes`, `artifact_submit_changes`, `artifact_rebase_change`,
`artifact_discard_change`, `artifact_list_change_notices`, `artifact_clear_change_notice`,
`artifact_take_back_promotions`).

&nbsp;

*Next: [Reviewing proposed changes →](reviewing-changes.md)*
