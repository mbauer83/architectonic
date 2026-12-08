# CAST: investigating what went wrong

CAST is STPA after the fact, on the same control-structure model: what did go wrong, and why the
controls in place did not prevent it. It reconstructs the control structure as it stood at the
incident, names the control flaws observed, and derives corrective constraints that then follow
the same lifecycle as any other constraint. `assurance_guidance(topic="cast-investigation")`
coaches it.

People say "outage", "post-incident review", "what failed last night", "near miss", "breach". An
accident involves a loss; an incident reveals a hazardous condition. Both are `incident` nodes.

## The steps

Ask for the date, what was affected, and the concern class before creating anything.

**1. The analysis and the incident.**

```
assurance_create_analysis(name="Promotion half-published, 2026-12-07", method="CAST", architecture_anchor_id="APP@…")
assurance_create_node(analysis_id=analysis_id, node_type="incident", name="INC-1: a promotion published half its batch", concern_class="operational")
```

**2. Seal a baseline, before any observed finding.** The baseline pins the model as it stood, so the
investigation can be reproduced and defended. The completeness check fails without it.

```
assurance_seal_baseline(notes="Baseline for INC-1, 2026-12-07", analysis_id=analysis_id)
```

**3. The control structure as it existed.** Reuse the control-structure nodes an STPA already holds;
connect the incident to what it touched.

```
assurance_add_edge(source_id=incident_id, target_id=controller_id, conn_type="investigates")
assurance_add_edge(source_id=incident_id, target_id=hazard_id, conn_type="investigates")
assurance_create_node(analysis_id=analysis_id, node_type="unsafe-control-action", name="UCA-OBS-1: publish not stopped after the first failure", uca_type="wrong-duration", concern_class="operational", mode="observed")
assurance_add_edge(source_id=uca_id, target_id=action_id, conn_type="concerns")
assurance_add_edge(source_id=uca_id, target_id=hazard_id, conn_type="leads-to")
```

**4. Causal scenarios and corrective actions.**

```
assurance_create_node(analysis_id=analysis_id, node_type="loss-scenario", name="LS-OBS-1: the batch had no transaction boundary", mode="observed")
assurance_add_edge(source_id=scenario_id, target_id=uca_id, conn_type="explains")
assurance_create_node(analysis_id=analysis_id, node_type="corrective-action", name="CRA-1: publish a batch all or none")
```

**5. Corrective constraints.**

```
assurance_create_node(analysis_id=analysis_id, node_type="assurance-constraint", name="ACN-CRA-1: a promotion batch is published all or none", concern_class="operational", disposition="controlled-with-evidence")
assurance_add_edge(source_id=incident_id, target_id=constraint_id, conn_type="derives")
assurance_add_edge(source_id=corrective_id, target_id=constraint_id, conn_type="derives")
assurance_add_edge(source_id=scenario_id, target_id=constraint_id, conn_type="derives")
```

The architecture side of a corrective action (a changed component, a new relation, a decision) is
modelled with `architecture-modelling` and travels by `references/change-routes.md`.

## Complete

`assurance_verify`, then `assurance_cast_complete(analysis_id=…)`: a sealed baseline exists; every
incident investigates something; every corrective action derives a constraint. An incident with no
`investigates` edge is an error (E505).

## STPA and CAST side by side

| | STPA | CAST |
|---|---|---|
| When | before | after |
| Unsafe control actions and scenarios | `mode="hypothesized"` | `mode="observed"` |
| Anchor | the system's purpose | the incident |
| Baseline | not needed | sealed before the first observed finding |

## Who records it

Recording needs a clearance and `assurance-writer`. A person without them (often the one who saw the
outage) writes down what happened, when, and what was affected, and hands it to an assurance owner;
that account is the incident's first source.

## Sources

Leveson, *CAST Handbook* (2019). NIST SP 800-61 for security incident handling; ISO/SAE 21434
clause 11 for automotive cybersecurity incidents.
