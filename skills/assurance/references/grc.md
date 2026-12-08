# GRC: risks, treatments, obligations and evidence

GRC manages the lifecycle of the constraints STPA and CAST derive: who is accountable, how a risk is
evaluated and treated, which obligations a constraint satisfies, and what evidences it. The
primitive is the constraint, not the risk: a safety or security constraint holds whether or not a
risk evaluates it, and a risk never closes one. `assurance_guidance(topic="grc-risk")` and
`(topic="grc-obligations")` coach the steps.

```
hazard / loss scenario → risk (evaluate) → treated-by → constraint → complies-with → obligation
                                                           └─ evidenced-by → evidence
```

## The steps

`assurance_create_analysis(name="Payments risk and compliance", method="GRC")`; a GRC analysis
usually has no single architecture anchor.

**1. Risk** (optional; it prioritises). `likelihood` is one of rare, unlikely, possible, likely,
almost-certain; `impact` one of negligible, minor, moderate, major, catastrophic. They are kept side
by side and never multiplied. `treatment` is mitigate, transfer, avoid or accept.

```
assurance_create_node(analysis_id=analysis_id, node_type="risk", name="RSK-1: authorisation bypass", attributes={"likelihood": "possible", "impact": "major", "treatment": "mitigate", "review_date": "2027-03-01"})
assurance_add_edge(source_id=risk_id, target_id=hazard_id, conn_type="assesses")
assurance_add_edge(source_id=risk_id, target_id=constraint_id, conn_type="treated-by")
assurance_add_edge(source_id=owner_id, target_id=risk_id, conn_type="accountable-for")
```

The owner is an organisational control-structure node. A risk accepted over a safety or security
hazard must still be treated by at least one constraint (E506); a risk without `treatment` is
reported (W505). `residual_likelihood` and `residual_impact` state what remains after treatment.

**2. Obligation**: does the system meet this provision of that standard, regulation or contract?

```
assurance_create_node(analysis_id=analysis_id, node_type="obligation", name="OBL-1: GDPR Art. 32 security of processing", attributes={"source": "GDPR", "provision": "Art. 32", "status": "in-progress"})
assurance_add_edge(source_id=constraint_id, target_id=obligation_id, conn_type="complies-with")
```

`source` and `provision` name the rule (W516 when either is missing; W517 when the citation is
still in the retired `scheme`, `code` or `cites`); a provision is checked where the source has a
reference vocabulary (W518) and reported as unchecked otherwise (W519). An obligation no constraint
complies with is reported (W504).

**3. Evidence.**

```
assurance_create_node(analysis_id=analysis_id, node_type="evidence", name="EVD-1: penetration test, November")
assurance_add_edge(source_id=constraint_id, target_id=evidence_id, conn_type="evidenced-by")
```

Where an architecture artifact is the evidence (a test suite, a deployment record), no evidence node
is needed: `assurance_register_arch_ref(assurance_node_id=constraint_id, arch_artifact_id="ART@…", ref_type="evidenced-by-artifact")`.

**4. Coverage and gaps.** `assurance_grc_complete(analysis_id=…)` (obligations covered, risks
treated), `assurance_coverage(analysis_id=…)` (the gap dashboard), `assurance_risk_register(analysis_id=…)`,
`assurance_verify`. Each is a page; report `visibility_limited`.

**5. Before a wider audience.** `assurance_promotion_preflight(node_ids=[…])` answers `promote_safe`
and the blocking issues: a safety or security constraint without a responsible controller or
without evidence. Nothing promotes assurance content into the architecture repository: sharing a
finding more widely means lowering its TLP after this check, with the person's agreement.

## The three documents

`risk-assessment`, `risk-treatment-plan` and `compliance-statement` are architecture documents
(`artifact_create_document(doc_type="risk-assessment", title="…")`; the dry run without a body shows
the sections). They are not confidential: cite node ids and state findings only at the TLP the
document's readers may see.

## Not in the architecture model

Obligations, risks, evidence and their status stay in the assurance store. Never model a compliance
obligation as an ArchiMate requirement. The link to the architecture is the constraint's
`refines-requirement` reference to the requirement it refines; that requirement's realisations
then trace the implementation.

## Sources

ISO 31000:2018; ISO/IEC 27001:2022 Annex A (its Statement of Applicability is a compliance
statement); EU AI Act (Regulation 2024/1689) Art. 9, 12, 18; EU Cyber Resilience Act Art. 13–14;
ISO/SAE 21434 clause 9.
