---
name: architecture-decisions
description: >
  Use when something about an architecture modelled in Architectonic is to be planned or decided
  before it is built: check and scope a backlog item or story, advise how much to model and
  document for it, work out and compare options or alternatives, weigh a trade-off, stress a
  proposal to make it more resilient (stress analysis, residuality), record, accept or supersede a
  decision (ADR), keep a target architecture beside today's and show the transition. Not for
  reading what was decided, authoring elements somebody already chose, or implementing.
---

# Planning and deciding with an Architectonic model

A question is open: what to build, which way to build it, whether a proposal is good enough. This
skill helps a person close it and leave the result where others find it. The person decides. You
prepare the ground, say what you recommend, and record the outcome.

Other skills own the neighbouring work, and each is loaded only at the step that needs it:

- `architectonic-orient` for finding and reading what the model holds;
- `architecture-modelling` for choosing types and names and writing elements, relations, documents,
  diagrams and scratchpads;
- `references/change-routes.md` for how a change is saved, proposed to the enterprise or promoted,
  and what the status words mean;
- `assurance` for hazards and risks kept in the assurance store;
- `architecture-for-implementers` once code is to change. This skill never implements or builds.

People work differently. Some decide in a conversation and want one record afterwards; some want
every option drawn. What follows is a set of moves to offer, in whatever order the work takes. Ask
which the person wants when it is not plain, and do not walk them through steps they did not ask
for.

## Check the premise and scope the item

A backlog item, a story or a request to plan rests on statements about the system: that a component
exists, that it works a certain way, that a decision allows the change. Before planning on them:

- Read what the item names in the model, and in the code where you have it. Say which statements
  hold, which do not, and which you could not check.
- When a statement the plan depends on is false, say so first and ask how to go on. Do not scope
  around it.
- State the scope in the model's terms: the elements the item touches by name, the requirements it
  serves, the decisions that bind it, what is left out and why, and the questions still open.
- Find earlier decisions and rejected alternatives on the same question, so a settled matter is
  not reopened by accident.

The result is a short statement the person can correct. `architecture-for-implementers` sends an
implementer here when a story's premise fails or its scope is unclear.

## Recommend how much to model and document

Advise on the size and kind of the modelling and documentation the item deserves, and let the
person decide. Things that weigh on the advice, among others:

- how large and how complex the change is, and how many elements and teams it touches;
- how critical the affected parts are, and whether a mistake is cheap to undo;
- what kind of question it is: a choice between known options, an unclear problem, a transition
  over time, a risk to reduce;
- the grain at which the question sits, from a principle down to one interface;
- how the connected repositories already model such things: which element types, diagram types
  and document types they use, how they name and group them. Read a comparable area before
  proposing a form of your own.

Say what you recommend and why, with a lighter and a heavier alternative, for example: "One
decision record that cites the two requirements, and an edit to the existing container diagram. A
candidate per option would be heavier and is worth it only if the options need to be compared
element by element."

Ask where the result belongs before writing anything: which group (the folder a reader would look
in) and, where there are several, which repository. `artifact_query_stats` lists the groups in use;
propose the one that holds the neighbouring content, and never open a new group for one element.

## Where deliberation can live

All of these are legitimate, alone or combined. Choose by the recommendation above.

| Form | Suits | How |
|---|---|---|
| A conversation, then a decision record | a choice whose options are understood | the ADR below |
| Requirements | what must hold whatever the design is | written with `architecture-modelling` |
| A scratchpad | refining an idea step by step, iterating with others, before types are known; notes that prove themselves are lifted into the model | `scratchpad_create`; `architecture-modelling` for the rest |
| A diagram or a draft part of the model | a proposal best judged as a picture | `architecture-modelling` |
| A candidate architecture | options that change existing elements and should be compared, combined or applied as a unit, without touching the baseline | below |
| A target state | a decided direction kept beside today's model until it is built | below |

A candidate is one option, never a requirement of the method. Do not create candidates for a choice
the person wants to talk through.

## Candidates: options held beside the model

A candidate records operations (create, edit, remove, connect) over the live model. Nothing reaches
the model until it is applied. Creating and changing candidates needs a writer role on the whole
engagement.

- **Create** one candidate per option over the same scope, so that they compare:
  `candidate_create(record={"name": "Queued promotion", "description": "…", "rationale": "…", "scope": ["…"]})`.
  `description` is the core idea in a sentence or two (at most 300 characters); the argument goes
  in `rationale`; `answers` names the question and `satisfies` the requirements; `diagram` names a
  stored diagram to draw it on. Record edits with `candidate_record`, which takes the `version` of
  the last read or write as `based_on` and answers what the call changed, with the new `version`
  (`detail="full"` for the whole record). `candidate_read` pages the operations under `items`.
  `parent` stacks one candidate on another.
- **Compare** with `candidate_compare(artifact_id=…)` against the model, and with `base` set to
  another candidate's id against that one. Report differences by element name.
- **Show.** The picture of a candidate is drawn in the GUI (**Plan › Candidate architectures**) and
  served on REST (`GET /api/candidates/{id}/picture`). MCP has no read of it: give the person the
  GUI address. `candidate_save_diagram` stores the generated view as a diagram when one is wanted.
- **Combine.** `candidate_check(candidates=[…])` lists where candidates claim the same thing;
  `candidate_integrate` makes a new draft from several, each conflict settled by `take`, `drop` or
  `merge`. The chosen candidates stay as they are.
- **Keep current.** `candidate_standing` says how each operation stands against the model now:
  `applies`, `already-there`, `drifted` or `conflicting`. `candidate_rebase` rewrites drifted ones.
- **Earlier thinking.** `candidate_list` includes rejected candidates; they are the alternatives
  that were considered.

## Which analysis

Before starting one, say what the subject is and which analyses it needs; more than one may apply.

- *The environment may change in ways nobody designed for* (load, law, suppliers, organisation): a
  stress analysis.
- *The subject is a controller that acts on something outside itself under a timeout, retry,
  lease, lock or leader election, or where two executions may overlap*: a hazard analysis (STPA,
  in `assurance`) as well. A stress analysis asks what the environment does to the design; it does
  not ask what a correct-looking control action does at the wrong time.
- *Something has already gone wrong*: an accident analysis (CAST, in `assurance`).

State the choice and the reason where the analysis is recorded: a stress analysis's `context`, or
the method's record document. An analysis considered and left out may be stated there too, with
the reason.

## Stress a proposal to make it more resilient

A stress analysis takes a proposal as it stands, the first or naive design or the current
architecture, and exposes it to things its environment may do that it was not designed for. The
purpose is to refine the proposal: each weakness found becomes an adaptation, and the adapted
design is then measured against stressors nobody designed for. Offer it when the question is "how
resilient is this, and how do we make it more so". A stress analysis is optional. Where a piece of
work wants one, it comes before the target architecture is decided: its result is the adapted
design, so an analysis run after the target is fixed can only confirm it or reopen it. When a
person asks for a target architecture and for a stress analysis, do the analysis on the first
design and take the target from its integration. It takes several sittings; say so before
starting. It is not a hazard analysis (STPA is in `assurance`), and comparing several finished
proposals with it is not supported as such: each would be judged as its own architecture in one
analysis.

`references/stress-analysis.md` has the tables, the calls, the test set and how to read the
residuality figure. Read it when an analysis is started or continued. Three rules matter even in a
short conversation about one:

- a stressor describes the environment and never names the element that would have to change;
  a part's environment includes the other parts;
- the test set is held out before any adaptation is written, and is not read while adapting;
- a residuality figure is never reported without the number of test stressors and the verdict
  counts behind it.

What comes out of an analysis is the person's to use: an adapted design to apply or keep as a
target, behaviour worth stating as requirements, a decision worth recording, a weakness accepted
and written down as a risk. Propose these; none follows automatically.

## Record the decision

- **The record.** A decision is an ADR document. `artifact_create_document(doc_type="adr", title="…")`
  as a dry run, without a body, shows the sections the repository's ADR type asks for; write to
  those. The context cites the drivers and requirements, the decision names the elements it binds,
  the consequences state outcomes and risks, and the alternatives considered are named with the
  reason each lost. When an alternative is withdrawn or replaced, record which property it provided
  and what provides that property now. An alternative removed without that sentence can take a
  guarantee with it unnoticed. A decision does not replace the requirement it serves: cite the
  requirement, and write it first where it is missing. Load `architecture-modelling` for the
  document mechanics.
- **Status.** `draft` until the people who decide agree, then `accepted`. Set it with
  `artifact_edit_document(artifact_id=…, status="accepted")` when the person says it is agreed.
- **Superseding.** A new record cites the old one; the old one is set to `superseded`. Re-read the
  elements the old decision bound and say what changes for them.
- **Closing the other options.** A candidate that lost is rejected,
  `candidate_edit(artifact_id=…, based_on=…, patch={"state": "rejected"})`, and kept as the record
  of what was considered. Delete one only when nothing refers to it and nobody wants the record.

## Apply it, or keep it as a target

Where a stress analysis is wanted, it comes before the target is decided ("Stress a proposal to
make it more resilient").

- **Into the model.** `candidate_apply(artifact_id=…)` is a dry run by default: show what would be
  written, and write (`dry_run=false`) when the person agrees. It writes all operations or none,
  and is refused while one conflicts or has drifted.
- **Beside the model.** `candidate_apply_as_target_state(artifact_id=…)` writes the option next to
  the baseline: added elements as drafts, changed ones as "(target)" copies, a Baseline and a
  Target plateau and a gap between them. It is a dry run by default too: show what it would write
  and ask, even when the request was plain. Later `candidate_move_into_baseline` makes it today's model, or
  `candidate_withdraw_target_state` takes it out again.
- **The transition.** The plateaus and the gap are ordinary model content: read them with
  `architectonic-orient`, and add work packages or further plateaus with `architecture-modelling`
  where a roadmap needs them.
- A decision reached without candidates is applied by writing the model with
  `architecture-modelling`.

## Handing over

Report by name, with GUI addresses, what was decided, what was written and what is still open.
Nothing is saved, submitted or promoted unless the person asks; `references/change-routes.md` says
how. For implementation, name the elements, constraints and decisions the implementer will need;
`architecture-for-implementers` builds its context from them.

## What is not on every surface

- The picture of a candidate: GUI and REST, not MCP.
- The document types a repository offers and their sections: REST (`GET /api/document-types`) and
  the GUI's new-document dialog. Over MCP, the dry run of `artifact_create_document` shows one
  type's sections.
- Everything else here is on MCP, on REST (`/api/candidates…`, `/api/stress-analyses…`,
  `/api/scratchpads…`, `/api/documents…`) and in the GUI under **Plan** and **Documents**.
