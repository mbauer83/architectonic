# Motivation coverage: what "covered" actually means

Most coverage questions get answered *existentially*: "does this goal have anything realizing
it?" That question is easy to satisfy and easy to mislead yourself with. A goal that fans out
into three outcomes, where only one of them has any requirements underneath, still answers
"yes — something realizes me". The report comes back green while a third of the intent has no
implementation at all.

The `motivation-coverage` viewpoint answers a stricter question: **is every modeled branch
complete?** A goal counts as covered only when *each* of its outcomes leads to requirements,
and *each* of those requirements is realized by something that is permitted to realize it.
One incomplete branch makes the whole row a gap, and the row tells you which branch.

This page explains the semantics. For the YAML shape see
[Viewpoints — schema reference](../reference/viewpoints-schema.md); for viewpoints generally
see [Viewpoints](viewpoints.md).

&nbsp;

## The false green this prevents

Take a goal with two outcomes:

```text
Goal: Enable fast feedback from implementation to architecture
├── Outcome: Changes validated against architecture before implementation
│     └── (no requirements)
└── Outcome: Implementation changes fed back, reviewed, promoted
      └── (no requirements)
```

An existential check reports this goal as **realized** — it has outcomes, and reachability
from the goal succeeds. Branch-complete evaluation reports it as a **gap** with
`incomplete_branch`, naming both outcomes and stating that the expected next node is a
`requirement`.

The distinction matters most on the *nearly* complete rows. A goal with 26 branch obligations
where 25 are satisfied is still a gap — and that one missing branch is exactly the thing a
green summary would have hidden.

&nbsp;

## Obligations, including ones for things that don't exist

Coverage is a ratio, and a ratio needs a denominator. The subtlety: **a denominator built only
from nodes that exist cannot measure a node that is missing.** If an outcome has no
requirements, there is no requirement row to mark uncovered — the branch simply vanishes from
the count, and the percentage looks better for it.

So evaluation enumerates *obligations*, some of which stand for absent nodes:

| Obligation | Means | Verdict |
| --- | --- | --- |
| `requirement` | a real requirement to be realized | covered or uncovered |
| `shortcut` | a requirement wired straight to the goal, skipping the outcome | always a gap, flagged |
| `missing-requirement` | an outcome exists, but nothing refines it into requirements | always a gap |
| `missing-outcome` | a goal with no outcomes, no shortcut, and no constituents | always a gap |

A requirement realizing two different outcomes produces **two** obligations, even though one
realizer satisfies both — because the two branches are separately meaningful. Duplicate paths
to the *same* obligation collapse; distinct obligations never do.

A row is a gap when any obligation is uncovered, or when any `missing-*` obligation exists.
Zero expected branches is a gap, never a vacuous pass.

&nbsp;

## An aggregate is a rollup, not a row with its own obligation

**An aggregate is not realized; its constituents are.** A goal that aggregates goals — an apex over
strategic sub-goals — has no incoming realization of its own, and enumerating branches from it
therefore found nothing at all. That was reported as `missing-outcome`, an always-a-gap obligation,
so the correct decomposition was penalised and the only way to keep the view green was a direct
realization edge onto the apex that the model did not otherwise want: a metric shaping the model
rather than measuring it.

**It holds at every level of the chain.** An aggregate *requirement* whose constituents are realized is
realized; reporting it as unrealized is the same defect one level down. ArchiMate's derivation rules
cannot supply this one — an aggregation and a realization that both point *at* the part compose along
no path — so the rollup is what carries it.

The `motivation-coverage` viewpoint declares the whole-part edge it composes over:

```yaml
rollup:
  kind: rollup-edge
  connection: archimate-aggregation
  direction: outgoing      # whole -> part, so constituents are the targets
```

There is no endpoint type: it is the row's own type, whatever the row is. That is what "peers" means,
and encoding it structurally removes both the repetition of declaring it per level and any way to
declare it wrongly.

What that changes, and nothing else:

- A row with constituents **drops the obligation that asks about itself** — the goal with no outcome of
  its own, the outcome with no requirement of its own, the requirement asking to be realized — and
  carries its constituents' obligations instead. Under the same universal quantification, the row then
  passes exactly when every constituent is covered: no new quantifier, and no second way to express one
  chain.
- **Union, not either/or.** A branch the aggregate *does* have is still its own to satisfy, so an
  apex that is also realized directly must have that outcome refined into requirements *and* every
  constituent covered. Keeping such an edge can no longer make a row greener — it can only add an
  obligation — which is what stops the metric shaping the model again.
- A propagated obligation **keeps the constituent it belongs to as its root**, so a gap report names
  where the gap actually is instead of blaming the apex for it.
- **An element that aggregates nothing is unchanged**: a goal with no outcome is still
  `missing-outcome`, a requirement is still its own obligation. This is why the rollup is not a branch
  — as a branch it would be universally quantified and make aggregation mandatory everywhere, failing
  every leaf.
- Nesting composes through every level; an aggregation cycle is reported as `cycle` rather than
  followed, and only active peers of the declared type are descended.

The rollup travels with `{ref: …}` branch expansion, so every pattern sharing the motivation branches
(including the authoritative `overall_realization` leaf) composes the same way. Without that, one view
would report a pass and a gap for the same row.

&nbsp;

## A container's realization reaches its members, potentially

A **grouping** that realizes a requirement is saying its members do the realizing — the grouping itself
realizes nothing, which is why the eligible-realizer set excludes it (along with junctions) as a
structural helper. Before, that combination was self-defeating: the row found one realizer, the grouping,
found it ineligible, and reported a correct model unrealized.

The members are now substituted for the container, and the row records how it passed:

| Evidence | Verdict | `diagnostic_code` |
| --- | --- | --- |
| something eligible realizes the requirement directly, or through a certain derived chain | pass | — |
| only a grouping realizes it, and the grouping has eligible members | pass | `potential_realization` |
| only a grouping realizes it, and it has no members | gap | — |

`potential_realization` is not a problem — it is a statement about *evidence*, so a cycle or an ambiguous
link outranks it. The distinction is the ontology's: a relationship of a whole only **potentially** holds
of each part (`PDR12`), whereas an **AND/OR junction** *is* the relationship, split or joined, and passes
it through **certainly** — so a requirement realized through a junction passes with no marker at all.

Which container this applies to is read from the composition rules, not written into the traversal: the
rule that declares "an aggregation from a grouping pushes a realization down to the member" is the same
one the derivation engine uses. An ontology declaring a different container gets the same behaviour with
no code change.

&nbsp;

## Shortcuts and ambiguous links

A requirement connected *directly* to a goal with an influence relationship is a **shortcut**:
real modeling intent, but it skips the outcome layer, so the chain cannot be checked the way a
full branch can. It is reported with status `shortcut` and counts as a gap — visible, not
silently accepted.

A plain association between a requirement and a goal is treated differently again. Association
carries no realization semantics, so reading it as coverage would be inventing intent the model
never expressed. It is reported as `ambiguous_link` — surfaced so you can model it properly,
without the view asserting anything on your behalf.

&nbsp;

## Authoritative verdicts vs. diagnostic observations

The table has two kinds of column, and conflating them is the most common way a coverage report
becomes wrong.

**Authoritative** columns decide the row verdict:

- `motivation` — are the branches complete?
- `overall_realization` — does each terminal requirement have a realizer that the ontology
  actually permits to realize a requirement? The eligible set is derived from the ontology's
  own relationship rules, spanning every family (application, business, technology, physical,
  strategy, implementation), minus motivation-internal refinements and structural helpers like
  junctions and groupings.

**Diagnostic** columns observe, and never judge:

- `behavior_coverage`, `business_coverage`, `application_coverage`

A diagnostic column reads `observed` or `none_observed`. **`none_observed` is not a gap.** There
is no rule that every requirement must be realized in every layer — an application-only
requirement is perfectly well modeled, and flagging it as a business-layer failure would produce
systematic false gaps. So the diagnostics tell you *where* realization was found, while the
verdict rests solely on the authoritative columns.

This is why the table shows text, not just color: `none_observed` and `gap` mean entirely
different things and must never be distinguishable only by a shade.

&nbsp;

## Direct edges for branches, derived chains for leaves

Two different traversals, deliberately:

- **Branch enumeration walks direct, stored connections only.** Derived relationships compose
  and collapse paths — exactly the wrong behavior when the question is "is *this modeled
  branch* complete?" A derived edge could bypass the very outcome whose absence you are trying
  to detect.
- **Leaf coverage is existential over direct *and* derived realization chains**, up to a bounded
  number of hops. Here composition is what you want: a requirement realized by a component that
  is part of a larger system is genuinely realized.

If the bounded search is cut short by its budget, the view says so — coverage is then a lower
bound, not a final verdict.

&nbsp;

## Scope, groups, and status

- **Rows** are goals, outcomes, and requirements — selectable with the `scope` parameter.
- **`gaps_only`** filters to failing rows, applied *after* evaluation, so a gap beyond the page
  limit still counts in the totals.
- **`group`** restricts rows to particular model groups. Omit it and every group is reported;
  naming a group that doesn't exist yields an empty result rather than an error, so a saved
  filter survives the model changing underneath it.
- **Deprecated and retired entities are excluded** as rows *and* as branches. An obligation
  whose only realizer is retired is therefore a gap — which is the honest answer.
- Rows carry their tier, so engagement and enterprise content stay distinguishable.

&nbsp;

## Relationship to requirements coverage

[`requirements-without-realization`](viewpoints.md#questions-and-diagram-scopes) answers the
narrower, per-requirement question: *does any element realize this requirement directly?* Its
result is the list of requirements that no element does, and it remains the right tool for a
quick sweep over requirements alone.

`motivation-coverage` answers the chain question across goals, outcomes, and requirements, and
distinguishes *incomplete* from *unrealized*. A requirement realized only through a longer chain
is a gap for `requirements-without-realization` and may be covered here; only the coverage view
can tell you a branch is missing entirely.

&nbsp;

## Reading a result

Each row states its worst status, and the failing obligations are listed (capped, with an
overflow count) so the output stays readable on a large model. Rows are ordered worst-verdict
first, so the top of the table is a work list rather than an alphabetical index.

Exports carry the same information: one column group per pattern, with the authoritative and
diagnostic roles kept in separate column shapes, plus a `param:` column per bound parameter so
an exported file records exactly the execution a shared URL would reproduce.
