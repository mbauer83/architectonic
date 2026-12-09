# Running a stress analysis

A stress analysis refines a proposal by exposing it to what its environment may do. It has one
**naive architecture**, the proposal as it stands, held as a candidate; **stressors**; the **end
states** they lead to; **adaptations**, candidates stacked on the naive that answer end states; and
a **test set** of stressors kept apart, against which the naive and the adapted design are judged.

The analysis is a document of type `stress-analysis`. Its content is rows of five typed tables,
read with `artifact_query_document_tables(artifact_id=…)` and written with
`artifact_edit_document_table`. A row is added as `{"op": "add", "cells": {…}}`; a change or a
removal names the `row_id` and states the row as read in `based_on`.

| Table | Columns | A row is |
|---|---|---|
| `stressors` | `stressor`, `kind`, `origin`, `plausible`, `set`, `end_state`, `subject`, `consequence` | one stressor; `set` is `design` or `test`; `end_state` names a row of `end-states` |
| `end-states` | `end_state`, `required_behaviour`, `affects`, `no_change_reason` | one condition the design ends up in; `required_behaviour` is a requirement of the model, or `no_change_reason` says why none is needed |
| `incidence` | `stressor`, `component`, `note` | one element a stressor hits, with what happens to it |
| `adaptations` | `end_states`, `candidate_architecture`, `integration`, `reasoning` | one adaptation: the candidate and the end states it answers |
| `survival` | `stressor`, `architecture`, `verdict`, `usable`, `reasoning` | one verdict on a test stressor; `architecture` is `naive`, `integration` or a candidate's id; `verdict` is `survives`, `degrades` or `fails` |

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
   reorganisation. A stressor never names an element of the design. `analysis_perspectives` lists
   perspectives with a guiding question each (PESTLE, five forces, business model canvas,
   organisation and people, and any the repository adds); use them to widen the set, and give each
   stressor its `kind`. Implausible stressors are welcome: they find weaknesses that plausible
   ones share.
3. **Hold out the test set, before adapting.**
   `analysis_hold_out_test_set(artifact_id=…)` is a dry run that shows which third of the design
   stressors would move and the seed of the draw; with `dry_run=false` it moves them. A person may
   also write test stressors directly, as rows with `set` = `test`. From here on, do not read the
   test set while adapting: `analysis_incidence` and `analysis_progress` show the design set only.
4. **Mark incidence.** For each design stressor, the elements it hits, each with a note saying
   what happens. `analysis_incidence(artifact_id=…)` reads the result and how often pairs of
   elements are hit together; elements hit together by many stressors are where one change helps
   most.
5. **Group under end states.** Stressors that leave the design in the same condition share an end
   state. Each end state names the behaviour that would be required of the design, or says why no
   change is needed.
6. **Adapt.** An adaptation is a candidate stacked on the naive:
   `candidate_create(record={"name": "Queued checkout", "description": "…", "parent": "…"})`, its
   changes recorded with `candidate_record`, and a row of `adaptations` naming it and the end
   states it answers.
7. **Integrate.** `candidate_check` and `candidate_integrate` combine the adaptations worth
   keeping into one design, settling where they conflict.
8. **Judge.** For each test stressor, a verdict with its reasoning, first on the naive and then on
   the integration, and on any single candidate the person wants measured. A stressor that cannot
   be walked is marked `usable` = false and leaves the count for every architecture.
   `analysis_test_set(artifact_id=…)` reads the verdicts, each architecture's figure and the stage
   reached.

## Reading the result

For an architecture A over the n usable test stressors, R(A) = (Y − X) / n. X is the number the
naive survives and Y the number A survives; a `degrades` verdict counts one half. R runs from −1 to
1, and 0 means A survives no more than the naive did. The strict figure counts full survivals only;
a wide gap between the two means much of the gain is degraded service.

The figure exists once both A and the naive have a verdict on every usable test stressor; before
that, report how many are judged. `analysis_residuality(artifact_id=…)` takes a candidate's id and
answers its figure in every analysis that judged it.

Always report R with n and the verdict counts, for example "R = +0.33 over 6 test stressors:
survives 3, degrades 2, fails 1; the naive survives 2". A figure over a handful of stressors is an
indication, and saying so is part of the answer.

## What to propose afterwards

- The integrated design, applied to the model or kept as a target state.
- The behaviour each end state requires, as requirements, where the person wants them stated.
- A decision record for a chosen adaptation, citing those requirements and the result.
- Adaptations not taken, rejected and kept as considered alternatives.
- A test stressor the design fails with no adaptation, named as a risk in the decision's
  consequences, or in the assurance store where one is used.

## On REST and in the GUI

`POST /api/stress-analyses` starts an analysis; the tables are written with
`PATCH /api/documents/{id}/tables/{table}`; the reads are `GET /api/stress-analyses/{id}/progress`,
`/incidence` and `/test-set`. In the GUI an analysis is started from **Documents** with
**+ New stress analysis**, and its workspace has a tab for each move.
