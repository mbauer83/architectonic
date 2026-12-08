---
name: security-signals
description: >
  Bring software inventory and vulnerability data into Architectonic and read what it means for
  the architecture: ingest an SBOM with its advisories from an agent or a build pipeline, see
  which elements a CVE affects, read an element's security posture, record that a finding does
  not apply (VEX), export or reconcile an AI-BOM. Use for SBOM, CVE, GHSA, vulnerability, VEX,
  supply-chain, dependency-risk or AI-inventory questions ("are we affected by CVE-…?").
---

# Security signals: SBOMs, vulnerabilities, VEX and AI-BOMs

A signal snapshot is one ingested bill of materials for one architecture element, the **assessed
entity**: a shipped component, a node or system software. Each element has one active snapshot;
every read answers from it. Findings, metrics and VEX assessments are held in the assurance store,
so each read needs the store unlocked and a clearance, and answers only what you may see
(`visibility_limited`). `assurance_store_status` says where you stand. Reading the architecture side
follows `architectonic-orient`.

## Are we affected?

| The question | The reads |
|---|---|
| "Are we affected by CVE-2026-1234?" | `assurance_vulnerability_impact(identifier="CVE-2026-1234")`: every affected element, through which components, with severity, directness and any VEX status. Any alias (GHSA, PYSEC) gives the same answer. "Not found" means the store has never seen it, which differs from "affects nothing" |
| "What is in this element, and how exposed is it?" | `assurance_list_bom_components(anchor_entity_id="APP@…")`; `assurance_security_metrics(anchor_entity_id="APP@…")` |
| "Which findings are open?" | `assurance_list_vulnerabilities(assessed_entity_id="APP@…", fields=["component_name", "severity_band", "canonical_vulnerability_id", "vex_assessment"])`; omit the element for every assessed entity |
| "Across the deployment?" | `assurance_security_stats` |

Answer by element name with the engagement each belongs to, and say which findings are suppressed
by a VEX assessment rather than leaving them out.

## Recording that a finding does not apply (VEX)

Name the finding as the listing gives it. Show the person the call with the status and the
justification you will record, and record it when they agree:

```
assurance_record_vex_assessment(anchor_entity_id="APP@…", canonical_component_id="…", canonical_vulnerability_id="…", vex_status="not_affected", justification="The vulnerable function is never called: we use only the parser.")
```

`vex_status` is one of affected, fixed, not_affected, under_investigation; fixed and not_affected
suppress the finding and need a justification. Each judgement is a new revision, recorded with its
author. REST: `POST /api/assurance/arch-artifacts/{id}/vex-assessments`; GUI: the element's security
findings page.

## Ingesting

From an agent holding the BOM:

```
assurance_ingest_security_signals(anchor_entity_id="APP@…", bom={…}, vulnerabilities=[…], request_id="build-4711")
```

`bom` is a parsed CycloneDX 1.x document; `vulnerabilities` are OSV records (each with `id` and
`affected`), optional. Advisories that do not apply to the component's version are excluded and
counted. A `request_id` makes a retry harmless. The anchor must be an element an SBOM can describe:
an unspecialised or service component, a node, or system software, never a module or an interface.
A snapshot ingested against the wrong element is removed with
`assurance_delete_security_snapshot(anchor_entity_id="APP@…")` (irreversible; VEX assessments
survive it).

From a build pipeline: `references/ci-ingest.md`, a REST call with a token and the engagement's
address.

## Findings that matter to a hazard

A high or critical finding on a component that a control-structure node binds, or that a security
hazard concerns, belongs in the security analysis: a loss scenario that explains the hazard, a risk
treated by a constraint, evidence. Load `assurance` for that.

## AI inventory

`artifact_aibom_export` derives a CycloneDX ML-BOM from the model's AI elements, and
`artifact_aibom_coverage` lists what is missing from them (both on the architecture read mount).
`assurance_aibom_export(ai_components=[…])` and `assurance_reconcile_aibom(modeled_components=[…], discovered_components=[…])`
compare the modelled AI inventory with what runtime discovery found; what runs and is not modelled is
work for `architecture-modelling`.
