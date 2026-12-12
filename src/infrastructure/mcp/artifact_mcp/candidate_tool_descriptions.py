"""What the candidate-architecture and stress-analysis tools say about themselves.

Kept beside the tools rather than in their docstrings because they carry what an agent needs to call a
tool correctly the first time — argument shapes, refusals, versions, dry runs — and that runs past one
line. Each REST route says the same in its own words; the operation is one.
"""

from src.application.change_sets.candidate_architecture import DESCRIPTION_LIMIT
from src.domain.paging import MAX_LIMIT
from src.infrastructure.mcp.read_tool_responses import (
    CANDIDATE_OPERATIONS_PAGE_SIZE,
    FIELDS_HINT,
    TEST_SET_PAGE_SIZE,
)

VERSIONED = (
    "`based_on` is the `version` the last read or write of the candidate answered; a candidate changed since "
    "is refused, and the refusal names the current version."
)

CANDIDATE_LIST = (
    "List candidate architectures: id, name, description (its core idea in a sentence or two), state, parent, "
    "scope, diagram, how many operations each records, and `outside_reach`: how many of its items you may not "
    "see, which are left out. " + FIELDS_HINT
)

CANDIDATE_READ = (
    "Read one candidate architecture: its `record` (the header: name, description, rationale and the rest), the "
    "operations it records as a page under `items`, in the order it records them, each with the base it was "
    "written against, and its `version`, which every edit of it states as `based_on`. What it names that "
    "you may not see is left out and counted in `outside_reach`; your edits keep it, and naming it is refused. "
    f"artifact_id takes either spelling of the id. limit per answer (default {CANDIDATE_OPERATIONS_PAGE_SIZE}, "
    f"at most {MAX_LIMIT}); total counts the operations, and next_cursor, when not null, is passed back as "
    "cursor for the next page. " + FIELDS_HINT
)

CANDIDATE_STANDING = (
    "How each of a candidate's own operations stands against the model as it is now: `applies`, "
    "`already-there` (skipped by an apply), `drifted` (what it replaces changed since it was written; "
    "candidate_rebase writes it again) or `conflicting` (nothing to apply to; the reason says what), each "
    "with a sentence saying what to do. A page of the operations in the order the candidate records them: "
    f"limit per answer (default {CANDIDATE_OPERATIONS_PAGE_SIZE}, at most {MAX_LIMIT}); total counts them, and "
    "next_cursor, when not null, is passed back as cursor for the next page. " + FIELDS_HINT
)

#: What a write of a candidate's record answers, said once for the tools that make one.
RECORD_RECEIPT = (
    " Answers what the call changed: `recorded` (the operations it added or changed), `removed` (how many it "
    "took away), `changed` (the header fields it changed), `counts` of the operations and scoped entities the "
    "candidate now holds, and its new `version`. detail='full' answers the whole record with every operation."
)

#: What an application of a candidate answers, said once for the tools that make one.
APPLICATION_RECEIPT = (
    " Answers `standing_counts` (how many operations stand where), under `standing` only the operations to act "
    "on (drifted or conflicting), and `operation_count` where it generates operations. detail='full' answers "
    "every operation's standing and every generated operation; candidate_standing pages the standings."
)

CANDIDATE_COMPARE = (
    "Compare a candidate, composed with every candidate it stacks on, against a base: the composed view of "
    "the scoped entities and connections, the differences field by field, and each operation's standing. "
    "base: `model` (the default), `naive` (with `naive` naming the analysis's naive candidate), or another "
    "candidate's id outside this one's descendants. `drawing` is the geometry the comparison is drawn on: "
    "the stored diagram named by diagram, else the one the candidate's stack is drawn on, else a view "
    "generated from the scoped entities and the relations among them; absent for a candidate with none."
)

ANALYSIS_RESIDUALITY = (
    "A candidate's residuality in every stress analysis that judged it or integrated it: per analysis, its "
    "verdict counts beside the naive's, and R = (Y − X) / n once both are judged on every usable test "
    "stressor. A candidate is integrated in the model or where the analysis's adaptations mark it "
    "`integrated`; one a stored integration holds names it (integrated_in), whose line is its figure."
)

CANDIDATE_CHECK = (
    "Check drafts or offered candidates for integration conflicts: every claim two of them (or the "
    "candidates they stack on) make on the same thing, with the operations of each party. Reads only."
)

CANDIDATE_CREATE = (
    "Create a candidate architecture. record: its header — name (required), id (minted if omitted), "
    f"description (its core idea in a sentence or two, at most {DESCRIPTION_LIMIT} characters), rationale (the "
    "longer argument for it), state (draft or candidate), parent (a candidate to stack on), scope (entity ids "
    "it is read over), diagram (the stored diagram it is drawn on; with no scope, its entities become the scope), "
    "answers, satisfies. operations: edits recorded in it in the same write, as candidate_record takes "
    "them." + RECORD_RECEIPT
)

CANDIDATE_RECORD = (
    "Record edits among a draft candidate's operations, in order, as one write; the server reads each edit's "
    "base from what the candidate stacks on, so no base is stated. An edit: create_entity (fields with "
    "artifact_type, name, group; artifact_id minted when omitted), edit_entity (artifact_id, field, value, "
    "key for a keyed field), remove_entity, add_connection / edit_connection / remove_connection "
    "(source_entity, connection_type, target_entity), and drop (takes back what the candidate records about "
    "an entity or a connection, or one field of it). An edit of a field replaces an earlier one; an edit "
    "back to the value beneath drops it. Ids in either spelling. Refused, with every refused edit named, where "
    "the write would refuse it: a relation the ontology does not permit between its ends' types (an end the "
    "candidate creates is judged as the type it is created as), or a property value its element type's "
    "attribute schema cannot read. " + VERSIONED + RECORD_RECEIPT
)

CANDIDATE_EDIT = (
    "Change header fields of a candidate: name, description, rationale, parent, scope, answers, satisfies, and state — "
    "draft <-> candidate, either -> rejected or superseded; integrated only by candidate_apply; terminal "
    "states never change. `changes` restores an operation list as a read answered it (an undo): the read's "
    "`record.changes` with `operations` set to its `items`, every page of them; to "
    "change operations, use candidate_record. " + VERSIONED + RECORD_RECEIPT
)

CANDIDATE_REBASE = (
    "Write a draft candidate's drifted operations again against the model as it is now, keeping the value "
    "each asks for: applying it then overwrites deliberately what the model came to say. Nothing drifted, "
    "nothing changes. A conflicting operation is left for its author to drop. " + VERSIONED + RECORD_RECEIPT
)

CANDIDATE_APPLY = (
    "Write a draft or offered candidate's operations onto the model in one transaction, all or none, and "
    "mark it integrated. Refused while an operation conflicts or has drifted, or a candidate it stacks on is "
    "not integrated (where that one stands as a target state, the refusal names the two ways on: "
    "candidate_apply_as_target_state for this one, or candidate_move_into_baseline for that one); operations "
    "already in the model are skipped. dry_run (default true) answers what would "
    "be written and the refusal, if any, instead of raising it. It runs the checks the write runs, so it is "
    "refused for what the apply would be refused for: every reason, one to a line, each led by the operation "
    "it refuses. operation_id is for artifact_get_operation." + APPLICATION_RECEIPT
)

CANDIDATE_APPLY_AS_TARGET_STATE = (
    "Write a draft or offered candidate into the model as a target state beside the baseline, in one "
    "transaction: each element it adds as a draft, each element it changes as a \"‹name› (target)\" copy of the "
    "same type with the candidate's values, its relations and an association tracing it to the original, and a "
    "Baseline and a Target plateau aggregating originals and replacements with a «gap» assessment associated "
    "with both. The originals are not changed; the candidate keeps its operations and is offered (state "
    "candidate) with its target_state recorded. Refused as candidate_apply is, except that a candidate it stacks "
    "on may itself stand as a target state: this one is then written beside it, its copy of an element the "
    "lower one changed tracing to the lower copy, and the two are moved into the baseline lower first. "
    "dry_run (default true) answers "
    "what would be generated, the target_state ids and the refusal, if any: every reason the write would be "
    "refused for, as candidate_apply's dry run states them. Move it into the baseline with "
    "candidate_move_into_baseline." + APPLICATION_RECEIPT
)

CANDIDATE_MOVE_INTO_BASELINE = (
    "Move a candidate's target state into the baseline as one generated operation list: its own operations "
    "applied to the originals, relations drawn to a copy moved to its original, the copies, plateaus and gap "
    "removed with their relations, and the added elements set active. Refused while an operation conflicts or "
    "has drifted (re-base with candidate_rebase). On success the candidate is integrated. dry_run (default "
    "true) answers what would be generated and where the operations stand." + APPLICATION_RECEIPT
)

CANDIDATE_WITHDRAW_TARGET_STATE = (
    "Withdraw a candidate's target state instead of moving it into the baseline: the \"(target)\" copies with "
    "their relations and traces, the elements it added, the plateaus and the gap are removed as one generated "
    "operation list, and the candidate is a draft again (apply it, re-apply it as a target state, reject or "
    "delete it). Refused while something written since refers to one of those elements: a relation the target "
    "state did not write, or a diagram drawing one; the refusal names each. dry_run (default true) answers the "
    "removals and the refusal." + APPLICATION_RECEIPT
)

CANDIDATE_INTEGRATE = (
    "Integrate two or more drafts or offered candidates that stack on the same one into a new draft holding "
    "every operation of each, converging ones once. Each conflict between them (as candidate_check reports "
    "it: kind and subject) is settled by a resolution, applied in order: {kind, subject, action, party?, "
    "value?} with action `take` (keep party's operation, drop the others'), `drop` (drop party's) or `merge` "
    "(write value in place of the parties' values, where each sets the same field). dry_run (default true) "
    "answers the conflicts still standing, each with the actions it permits, and how many operations the "
    "integration would hold; integrating while a conflict stands is refused. The chosen candidates are not "
    "changed, and nothing is written to the model. The integration records them under `integrates`. An "
    "earlier integration whose candidates are all among those chosen is superseded by the new one and named "
    "under `supersedes` (on a dry run: would be); one in the model as a target state refuses the new "
    "integration instead."
)

CANDIDATE_SAVE_DIAGRAM = (
    "Save as diagram: for a candidate drawn on no stored diagram (its stack names none, so it is drawn as a "
    "view generated from its scope), write that view as a new diagram — the model's entities in the scope "
    "and the relations among them, through the diagram create — and draw the candidate on it. Nothing the "
    "candidate changes is written; a scope holding nothing of the model is refused. name defaults to the "
    "candidate's; group files it (uncategorized when omitted). Refused where the candidate is drawn on a "
    "stored diagram already or is final. dry_run (default true) answers what would be written. " + VERSIONED
)

CANDIDATE_DELETE = (
    "Delete a candidate nothing refers to. Refused while a candidate stacks on it, an analysis starts from "
    "it, an analysis's verdicts or adaptations name it, or it is integrated (kept as the record of what was "
    "written). dry_run (default true) answers the plan; based_on, when given, refuses a candidate changed "
    "since it was read."
)

ANALYSIS_START = (
    "Start a stress analysis: its naive candidate and the stress-analysis document naming it, both or "
    "neither. naive: the naive's header as candidate_create takes it — a name alone starts it empty, to be "
    "defined by recording its operations and the model elements it reads over (scope); a diagram or a parent "
    "seeds it. context: optional free text, the environment and the decision the evaluation informs. "
    "Stressors, end states, incidence, adaptations and verdicts are then rows of the document's tables, "
    "written with artifact_edit_document_table."
)

ANALYSIS_PROGRESS = (
    "What is unfinished in a stress analysis (stressors not walked, without end state, end states without "
    "required behaviour or adaptation, hits without a note) and coverage hints: design stressors by kind, "
    "the perspectives (analysis_perspectives) none is written from, and scoped elements no stressor hits. "
    "A stressor is walked once its `consequence` cell, what it does to the design as a whole, is written; "
    "its incidence notes do not count."
)

ANALYSIS_INCIDENCE = (
    "A stress analysis's design stressors with the elements each hits (and those it names that the naive "
    "does not hold), its end states, adaptations, incidence rows, and how often each pair of elements is hit "
    "together."
)

ANALYSIS_TEST_SET = (
    "A stress analysis's test set, a page of stressors at a time: each row is a test stressor with the "
    "verdicts on it. Every page states each judged or integrated architecture's residuality (Y − X) / n beside "
    "the naive, over the whole test set, and the procedure's stage. A verdict under the word `integration` "
    "is read as the analysis's stored integration where there is one; candidates integrated apart are "
    "judged together as the architecture `integration`. "
    f"limit counts stressors (default {TEST_SET_PAGE_SIZE}, at most {MAX_LIMIT}); total counts the test set's "
    "stressors, and next_cursor, when not null, is passed back as cursor for the next page. "
    + FIELDS_HINT
)

ANALYSIS_PERSPECTIVES = (
    "The perspectives offered for writing stressors (PESTLE, five forces, business model canvas, "
    "organisation, inward — the parts as each other's environment — and any the repository adds in "
    ".arch-repo/stress-perspectives.json), each with an id, "
    "its kind and a guiding question."
)

ANALYSIS_HOLD_OUT = (
    "Move a third of a stress analysis's design stressors into its test set, drawn at random from seed. "
    "Without a seed the draw is the analysis's own, so a dry run (the default) previews exactly what the "
    "write then moves; the seed is answered either way. Asked again once the test set holds that draw, it "
    "answers it as done and moves nothing; a different draw over a held test set is refused. Fewer than "
    "three design stressors is refused."
)
