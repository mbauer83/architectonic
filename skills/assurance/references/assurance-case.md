# The assurance case in GSN

An assurance case is a structured argument, backed by evidence, that the system meets its safety or
security claims in its context of use. In Goal Structuring Notation: goals (claims), strategies (how
a goal is decomposed), solutions (evidence), context, assumptions and justifications, joined by
`supported-by` (decomposition) and `in-context-of` (scope). `assurance_guidance(topic="assurance-case-gsn")`
and `(topic="assurance-case-completeness")` coach it.

STPA supplies the material: losses become the top goal, hazards the sub-goals ("hazard H is
controlled"), constraint derivation the strategy, constraints the claims beneath, and their evidence
the solutions. Complete the STPA (and GRC, for a combined case) first.

## The steps

**1. Draft the argument from the store.**

```
assurance_draft_gsn(analysis_id=analysis_id)
```

The answer states `top_goal` and the `strategy_description` every strategy shares once; `items` is
one page of the sub-goals, strategies and solutions (`limit`, `cursor`); `gap_counts` counts the
gaps, which the completeness check lists. It covers only what you may see (`visibility_limited`).

**2. Close the gaps.** List them with the completeness check (step 4). A constraint without evidence
gets an evidence node and an `evidenced-by` edge, or an architecture artifact as evidence
(`ref_type="evidenced-by-artifact"`, see `grc.md`). A hazard without a constraint needs the STPA's
step 4 (`stpa.md`). A loss without a hazard needs its step 2.

**3. The picture.** A `gsn` diagram has two homes, by TLP:

| TLP | Where | How |
|---|---|---|
| WHITE, GREEN | the architecture repository, as a `gsn` diagram | published from the analysis: REST `POST /api/assurance/analyses/{analysis_id}/gsn/publications` or the GSN wizard in the GUI; the publication is audited in the store. Not over MCP |
| AMBER, RED | the assurance store only | the GSN wizard's preview; never written to the architecture repository |

Drawing one by hand with `artifact_create_diagram(diagram_type="gsn", name=…)` writes an
unaudited copy into a repository that is not confidential: only for content already at WHITE or
GREEN, and only when the person asks for a hand-drawn variant. A bow-tie (`bowtie`) is for
communicating one hazard to stakeholders; the GSN is the argument.

**4. Completeness.**

```
assurance_case_completeness(analysis_id=analysis_id)
```

Three checks: every assurance constraint has evidence; every hazard has a constraint through the
derivation chain; every loss has a hazard. `checks` gives each `passed` and `gap_count`; `items` is
one page of gaps, one row per check and node (`check`, `node_id`, `name`). The checks read the
argument's structure only; `assurance_verify` checks the hard rules. Open sub-goals block sign-off.

**5. The document.** An `assurance-case` document:
`artifact_create_document(doc_type="assurance-case", title="…", extra_frontmatter={"claim_type": "security"})`,
`claim_type` being safety, security or combined; the dry run without a body shows its required
sections. It is an architecture document: cite node ids, never copy content above its
readers' TLP. Its status is `complete` before sign-off.

## Sources

GSN Community Standard v3 (2021); OMG SACM 2.2; ISO 26262-2 §6.4.9; IEC 62443-4-1; EU AI Act
Annex IV.
