# Running a stress analysis

A stress analysis refines a proposal by exposing it to what its environment may do. It has one
**naive architecture**, the proposal as it stands, held as a candidate; **stressors**; the **end
states** they lead to; **adaptations**, candidates stacked on the naive that answer end states; and
a **test set** of stressors kept apart, against which the naive and the adapted design are judged.

The analysis is a document of type `stress-analysis`. Its content is rows of five typed tables,
read with `artifact_query_document_tables(artifact_id=…)` and written with
`artifact_edit_document_table`. A row is added as `{"op": "add", "cells": {…}}`; a change or a
removal names the `row_id` and states the row as read in `based_on`. A write answers the warnings
it caused and those about the table it wrote, and counts the others as `other_warnings`;
`artifact_verify` on the document lists them.

| Table | Columns | A row is |
|---|---|---|
| `stressors` | `stressor`, `kind`, `origin`, `plausible`, `set`, `end_state`, `subject`, `consequence` | one stressor; `set` is `design` or `test`; `kind` is the `kind` of the perspective it was written from, as `analysis_perspectives` answers it, not the perspective's id; `origin` is how it was found: `drawn`, `elicited` or `model-prompted`; `end_state` names a row of `end-states`; `consequence` says what the stressor does to the design |
| `end-states` | `end_state`, `required_behaviour`, `affects`, `no_change_reason` | one condition the design ends up in; `required_behaviour` is a reference to a requirement of the model, by its id, or `no_change_reason` says why none is needed; `affects` references drivers, goals or stakeholders |
| `incidence` | `stressor`, `component`, `note` | one element a stressor hits, with what happens to it |
| `adaptations` | `end_states`, `candidate_architecture`, `integration`, `reasoning` | one adaptation: the candidate and the end states it answers; `integration` records what became of it: `candidate`, `integrated`, `decided-out` or `superseded`; a candidate marked `integrated` is read as integrated |
| `survival` | `stressor`, `architecture`, `verdict`, `usable`, `reasoning` | one verdict on a test stressor; `architecture` is `naive`, `integration` or a candidate's id; `verdict` is `survives`, `degrades` or `fails`; `usable` = false says the stressor cannot be judged, not how the architecture fares |

## The moves

They are listed in the order an analysis usually takes. A person may enter anywhere, go back, and
stop when the proposal has improved enough; `analysis_progress(artifact_id=…)` says what is
unfinished at any point.

1. **Start.** `analysis_start(title="…", naive={"name": "Checkout as it stands"}, context="…")`
   writes the document and the naive candidate together. `context` states the environment and the
   decision the analysis informs. The naive reads over the model elements in its `scope`
   (`candidate_edit` with `patch={"scope": […]}`); `diagram` or `parent` in `naive` seed it from a
   stored diagram or another candidate. Record operations in it only for parts of the proposal the
   model does not hold yet.
2. **Write stressors.** One line each about the environment: load, law, a supplier, an outage, a
   reorganisation. A stressor never names the element that would have to change; a part's
   environment includes the other parts. `analysis_perspectives` lists perspectives with a guiding
   question each (PESTLE, five forces, business model canvas, organisation and people, inward, and
   any the repository adds); use them to widen the set, and give each stressor its `kind`. One
   perspective looks inward: **the parts as each other's environment.** For every two parts that
   share a row, a lock, a key, a queue or a limit, ask what one may do that the other was not
   designed for: act late, act twice, act on what it knew a moment ago, stop without saying so.
   Write the stressor about the shared thing and the behaviour ("a holder of the lease keeps working
   after the lease was given to another"), still without naming the element that would have to
   change — the incidence table is where elements are named. Implausible stressors are welcome: they
   find weaknesses that plausible ones share.
3. **Check the coordination.** Where the design coordinates (a timeout, lease, lock or leader; a
   retry or dedupe key; a pause or cancel; a notification or event; anything read before acting),
   read the set once against these prompts and add what is missing. The check comes after the
   free writing, so it does not steer it, and before the hold-out, so the stressors it adds are
   split like the others.

   | Mechanism | Ask |
   |---|---|
   | timeout, lease, lock, leader | declared dead and still alive; two hold it at once; the clocks of the parties differ |
   | retry, dedupe key | done twice; done out of order; the first attempt completes after the second |
   | pause, cancel | the signal is lost; it arrives after the work it should stop |
   | notification, event | lost; delivered twice; delivered late; forged or from an old state |
   | cache, replica, anything read before acting | the knowledge was true a moment ago and is not now |
4. **Hold out the test set, before adapting.**
   `analysis_hold_out_test_set(artifact_id=…)` is a dry run that shows which third of the design
   stressors would move and the seed of the draw; with `dry_run=false` it moves them. A person may
   also write test stressors directly, as rows with `set` = `test`. From here on, do not read the
   test set while adapting: `analysis_incidence` and `analysis_progress` show the design set only.
5. **Mark incidence.** For each design stressor, the elements it hits, each with a note saying
   what happens, and in its `consequence` what it does to the design as a whole:
   `analysis_progress` counts a stressor as walked by that cell, not by its incidence notes.
   `analysis_incidence(artifact_id=…)` reads the result and how often pairs of elements are hit
   together; elements hit together by many stressors are where one change helps most.
6. **Group under end states.** Stressors that leave the design in the same condition share an end
   state. Each end state names the behaviour that would be required of the design, or says why no
   change is needed.
7. **Adapt.** An adaptation is a candidate stacked on the naive:
   `candidate_create(record={"name": "Queued checkout", "description": "…", "parent": "…"})`, its
   changes recorded with `candidate_record`, and a row of `adaptations` naming it and the end
   states it answers.
8. **Integrate.** `candidate_check` and `candidate_integrate` combine the adaptations worth
   keeping into one design, settling where they conflict.
9. **Judge.** For each test stressor, a verdict with its reasoning, first on the naive and then on
   the integration, and on any single candidate the person wants measured. A stressor that cannot
   be walked is marked `usable` = false and leaves the count for every architecture. A verdict on
   a stored integration may name it by its id, so the verdicts stay with that integration and a
   later one is judged apart. The word `integration` names the analysis's stored integration where
   there is one, else the integrated candidate that holds the others; only where candidates were
   integrated into the model apart does it stand for an architecture of its own.
   `analysis_test_set(artifact_id=…)` reads the test set a page of stressors at a time
   (`limit`, and `cursor` from `next_cursor` until it is null), each stressor with its verdicts;
   every page states each architecture's figure over the whole test set and the stage reached.

## Reading the result

For an architecture A over the n usable test stressors, R(A) = (Y − X) / n. X is the number the
naive survives and Y the number A survives; a `degrades` verdict counts one half. R runs from −1 to
1, and 0 means A survives no more than the naive did. The strict figure counts full survivals only;
a wide gap between the two means much of the gain is degraded service.

The figure exists once both A and the naive have a verdict on every usable test stressor; before
that, report how many are judged. `analysis_residuality(artifact_id=…)` takes a candidate's id and
answers its figure in every analysis that judged it, under its id or under the word `integration`
where it is the integration, or that integrated it: in the model, or marked `integrated` in the
`adaptations` table. A candidate a stored integration holds names it (`integrated_in`), and the
integration's line is the figure for it.

Always report R with n and the verdict counts, for example "R = +0.33 over 6 test stressors:
survives 3, degrades 2, fails 1; the naive survives 2". A figure over a handful of stressors is an
indication, and saying so is part of the answer.

## What to propose afterwards

- The integrated design, applied to the model or kept as a target state.
- The behaviour each end state requires, as requirements, where the person wants them stated.
- A decision record for a chosen adaptation, citing those requirements and the result.
- Adaptations not taken, rejected and kept as considered alternatives. When an alternative is
  withdrawn or replaced, record which property it provided and what provides that property now. An
  alternative removed without that sentence can take a guarantee with it unnoticed.
- A test stressor the design fails with no adaptation, named as a risk in the decision's
  consequences, or in the assurance store where one is used.

## On REST and in the GUI

`POST /api/stress-analyses` starts an analysis; the tables are written with
`PATCH /api/documents/{id}/tables/{table}`; the reads are `GET /api/stress-analyses/{id}/progress`,
`/incidence` and `/test-set` (paged as on MCP), with `GET /api/stress-perspectives` and
`GET /api/candidates/{id}/residuality`; `POST /api/stress-analyses/{id}/test-set/hold-out` holds out
the test set. In the GUI an analysis is started from **Documents** with **+ New stress analysis**,
and its workspace has tabs for the naive architecture, the stressors, the end states, the
adaptations and the integration.
