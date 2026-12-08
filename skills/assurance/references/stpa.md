# STPA and STPA-Sec

STAMP treats losses as control problems, not failure chains: a loss happens when control actions
violate the constraints a system needs. STPA asks what could go wrong before it does. STPA-Sec is
the same method with `concern_class="security"`; the guidewords do not change.
`assurance_guidance(topic="stpa-losses")` through `"stpa-constraints"` coaches each step.

## The four steps

Create the analysis first and pass its id to every node:
`assurance_create_analysis(name="Sign-in hazard analysis", method="STPA", architecture_anchor_id="APP@…")`.

**1. Losses**: outcomes stakeholders must not suffer (harm, a breach, a mission failure, a breach
of law). Every hazard and constraint traces back to one.

```
assurance_create_node(analysis_id=analysis_id, node_type="loss", name="Loss of customer funds", concern_class="security")
```

**2. Hazards**: a system state that, with a worst-case environment, leads to a loss.

```
assurance_create_node(analysis_id=analysis_id, node_type="hazard", name="Payments accepted without authorisation", concern_class="security")
assurance_add_edge(source_id=hazard_id, target_id=loss_id, conn_type="leads-to")
```

**3. The control structure**: controllers and controlled processes joined by control actions and
feedback.

```
assurance_create_node(analysis_id=analysis_id, node_type="control-structure-node", name="Payment Gateway", node_role="controller", binding_status="unbound-pending")
assurance_create_node(analysis_id=analysis_id, node_type="control-action", name="Authorise payment")
assurance_add_edge(source_id=controller_id, target_id=action_id, conn_type="issues")
assurance_add_edge(source_id=action_id, target_id=process_id, conn_type="acts-on")
assurance_add_edge(source_id=process_id, target_id=controller_id, conn_type="feedback")
```

Bind each control-structure node to the architecture element it is, with
`assurance_register_arch_ref(assurance_node_id=…, arch_artifact_id=…, ref_type="binds-to")`, or
through `assurance_model_this` where the element does not exist yet (SKILL.md). Reuse the nodes of
an existing control structure; do not draw it twice.

**4. Unsafe control actions, loss scenarios, constraints.** For each control action, take the
five guidewords: `not-provided`, `provided-in-unsafe-context`, `provided-incorrectly`,
`wrong-timing`, `wrong-duration` (only for an action held over time).
`assurance_guidance(topic="stpa-ucas")` states the question each asks.

```
assurance_create_node(analysis_id=analysis_id, node_type="unsafe-control-action", name="UCA-1: authorisation not given when the card is valid", uca_type="not-provided", concern_class="security")
assurance_add_edge(source_id=uca_id, target_id=action_id, conn_type="concerns")
assurance_add_edge(source_id=uca_id, target_id=hazard_id, conn_type="leads-to")
assurance_create_node(analysis_id=analysis_id, node_type="loss-scenario", name="LS-1: the gateway reads a stale revocation list")
assurance_add_edge(source_id=scenario_id, target_id=uca_id, conn_type="explains")
assurance_create_node(analysis_id=analysis_id, node_type="assurance-constraint", name="ACN-1: the revocation list is never older than five minutes", concern_class="security", disposition="controlled-with-evidence")
assurance_add_edge(source_id=uca_id, target_id=constraint_id, conn_type="derives")
assurance_add_edge(source_id=scenario_id, target_id=constraint_id, conn_type="derives")
```

A constraint that refines an architecture requirement says so with
`assurance_register_arch_ref(assurance_node_id=constraint_id, arch_artifact_id="REQ@…", ref_type="refines-requirement")`.

## Complete

`assurance_verify` first (hard errors), then `assurance_stpa_complete(analysis_id=…)`. Its checks:
every hazard leads to a loss; every unsafe control action concerns a control action and leads to a
hazard; every loss scenario explains an unsafe control action or a hazard; every unsafe control
action and loss scenario derives a constraint. Each check carries `passed` and `gap_count`; the
gaps are the page's `items`, one row per check and node. Report `visibility_limited` when set.

## What the verifier refuses

- An unsafe control action concerns exactly one control action (E501).
- A safety or security constraint needs a responsible controller: a `responsible-for` edge from a
  control-structure node (E502).
- A safety or security constraint cannot be dispositioned `accepted` (E503). Use `eliminated`,
  `prevented-by-design`, `controlled-with-evidence` or `alarp-justified`.
- A hazard with no `leads-to` loss is reported (W503).

## Sources

Leveson and Thomas, *STPA Handbook* (2018). ISO/SAE 21434 clause 9 (TARA) is the automotive
security parallel.
