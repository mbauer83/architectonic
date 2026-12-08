# FMEA: how each component can fail

STPA asks how the system's control can produce a loss; FMEA asks how each part fails to do its job.
Neither covers the other's ground, so FMEA prioritises effort against the hazards an STPA already
found: it is not extra coverage. `assurance_guidance(topic="fmea-failure-modes")`, `"fmea-effects"`,
`"fmea-causes"`, `"fmea-controls"` and `"fmea-factors"` coach each step.

## The steps

**1. The analysis**, beside the STPA whose control structure names the elements:

```
assurance_create_analysis(name="Index failure modes", method="FMEA", architecture_anchor_id="APP@…")
```

**2. What is left to analyse.** The matrix crosses every element a control structure names with the
five failure guidewords: `no-function`, `partial-function`, `excessive-function`,
`intermittent-function`, `unintended-function`.

```
assurance_fmea_matrix(analysis_id=analysis_id, fields=["element_name", "answered_cells", "unanswered_cells", "worst_action_priority"])
assurance_fmea_matrix(analysis_id=analysis_id, element_id="APP@…", detail="full")
```

A cell is `recorded`, `not-credible` or `untouched`, and names the single next action that would
advance it.
`assurance_verify` reports an element with no failure mode at all, and nothing about one examined
against one guideword out of five: the matrix is how "which failure modes have we not looked at" is
answered.

**3. A failure mode** per credible cell: one component's failure, named as the failure, not its
consequence.

```
assurance_create_node(analysis_id=analysis_id, node_type="failure-mode", name="Index answers a stale page after a write", failure_type="partial-function", mode="hypothesized", concern_class="operational")
assurance_register_arch_ref(assurance_node_id=failure_id, arch_artifact_id="APP@…", ref_type="binds-to")
assurance_add_edge(source_id=failure_id, target_id=hazard_id, conn_type="leads-to")
```

A cell examined and judged not credible is recorded too, with who decided and why:
`attributes={"assessment_state": "not-credible", "dismissed_by": "…", "dismissal_rationale": "…"}`.
That is an answer and counts as coverage. A coordination flaw where nothing failed is an unsafe
control action (STPA), not a failure mode; a failure spanning several components is one failure
mode per component, linked to the same hazard.

**4. Effect, cause, controls.** The effect is the hazard the failure leads to; if none fits, the gap
is in the hazard analysis. A known mechanism is a loss scenario that `explains` it. A prevention
control is a constraint the failure mode `derives`; a detection control is a constraint that
`detects` it, with evidence.

**5. Factors.** Severity and detectability are derived from the model once the effect and the
controls are linked; occurrence is asked for only where it could change the priority band.

```
assurance_fmea_factors(node_id=failure_id)
assurance_set_fmea_factor(node_id=failure_id, factor="occurrence", value="unlikely", justification="One stale read in a year of operation.", cited_facts={})
```

Pass the `basis_digest` the factor report gives when asserting severity or detectability (to
correct a derivation, with the reason); pass `cited_facts` (the evidence rows' kinds and digests,
or `{}` for operating experience) for occurrence. A judgement stops applying by itself when the model
it rests on changes. There is no risk priority number: ordinals are not multiplied.

## Sources

IEC 60812:2018; AIAG-VDA FMEA Handbook (2019); SAE J1739.
