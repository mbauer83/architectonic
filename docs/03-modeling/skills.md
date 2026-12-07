# Agent skills

A skill is a folder of instructions an AI agent loads when a task matches the skill's description:
how to look something up in the model, how to carry a change from code back into it, how to run an
assurance method. The repository ships its skills in `skills/`, one folder each. A skill names the
MCP tools it uses, so it assumes the servers of [Interfaces & MCP](interfaces-and-mcp.md) are
connected.

&nbsp;

## Installing them

Claude Code reads skills from `.claude/skills/` in the project an agent works in, and from
`~/.claude/skills/` for every project. Copy or link the folders you want there:

```bash
mkdir -p .claude/skills
cp -r /path/to/architectonic/skills/architectonic-orient .claude/skills/
cp -r /path/to/architectonic/skills/architecture-for-implementers .claude/skills/
```

Other clients that read the same skill format take the same folders in their own skills directory.
Only the description of each installed skill is read at the start of a session; the rest is read
when a task calls for it.

&nbsp;

## Which skill for which work

**Looking things up, in any role.** `architectonic-orient` is the entry. It answers questions from
the model in the asker's terms: what something is and why, what depends on it, whether requirements
are met, what changed. It needs only the read mount, and it routes other work to the skills below.

**Building and running the system.** `architecture-for-implementers` is for coding agents. Before a
change it identifies the model elements the change touches, from the task's own references, the
files the model cites and what the code names, and says how sure it is. It collects what constrains
them, the decisions that apply and the guidelines and standards the model holds, and applies those
guidelines while writing the code. Afterwards it judges where the build departs from the model and feeds that
back: an engagement save, a recorded change to enterprise content, a candidate architecture for the
architect, or a written finding for the element's owner.

**Planning, modelling and deciding.** `architecture-modelling` authors entities, relations,
diagrams and documents in an engagement; `reverse-architecture` brings infrastructure as code into
the model.

**Assuring.** `stpa-analysis`, `cast-investigation`, `grc-management` and `assurance-case` carry the
assurance methods. They need the assurance mounts and a clearance.

**Working on this repository.** `diagram-type-scaffold`, `ontology-module-scaffold`,
`usability-scenario-authoring` and `usability-scenario-run` are for contributors: they name paths
of a source checkout.

&nbsp;

## The skills

The table states each skill's own name and description, which is what an agent's host reads to
decide whether to load it. It is generated from the skills by
`uv run tools/docs/generate_mcp_docs.py`.

<!-- mcp-tools:begin skills -->
| Skill | Files | When an agent loads it |
|---|---|---|
| `architectonic-orient` | 3 | Use first for any question answered from an Architectonic architecture model, before calling its read tools: what something is and why it exists, which decisions apply, what depends on what, which requirements are met, what to back up or deploy, what changed, where a newcomer starts, which diagram shows something, which engagement you are in and what you may do. Answers in the asker's terms. Reading only; not for general architecture advice or editing. |
| `architecture-for-implementers` | 3 | Use when implementing a story or changing code, an interface, data or a deployment in a system modelled in Architectonic, before coding and after: the model elements the change touches, what constrains them and why, what depends on them, the decisions that apply; then where the build departs from the model and who to tell, by which route ("I changed X, should I tell someone?"). Not for planning or choosing between designs, typos, formatting, renames or test-only edits. |
| `architecture-modelling` | 3 | Use this skill whenever you are doing architectural planning, creating or updating architectural models, reverse architecture modelling, or verifying what was built against existing architectural plans. Covers ArchiMate, C4, assurance modelling, and SysML notation. Trigger on any request that involves modeling stakeholders, drivers, goals, outcomes, requirements, capabilities, courses of action, value streams, roles, processes, functions, services, application components, data objects, technology nodes, artifacts, C4 systems/containers/components, safety cases, STPA analyses, GRC frameworks, or system requirements against the architecture. Also trigger when the user asks to "add to the model", "connect X to Y", "what's in the model", "create an architecture element", "update the architecture", "check the architecture", "check the model", "create a C4 diagram", "model this component", "check the assurance case", "verify against the architecture", or anything that references the model or architecture repository. |
| `assurance-case` | 5 | Use this skill whenever the user is building or reviewing an assurance case, working with GSN (Goal Structuring Notation), creating a safety case or security case, checking argument completeness, or using any of these terms: "assurance case", "GSN", "safety case", "security case", "argument completeness", "assurance_draft_gsn", "assurance_case_completeness", "goal structuring notation", "top goal", "sub-goal", "solution node", "bowtie diagram", "claim evidence argument", "open sub-goal", "evidence gap". Also trigger when the user asks to create an assurance-case document, a gsn diagram, or a bowtie diagram. |
| `cast-investigation` | 3 | Use this skill whenever the user is conducting a CAST (Causal Analysis using System Theory) investigation of an actual incident or accident. Trigger on: "investigate incident", "CAST analysis", "accident investigation", "what caused the incident", "causal analysis", "incident post-mortem", "learn from accident", "corrective actions", "observed control flaws", "seal baseline", "analysis baseline", "cast-complete check", "create incident entity", "CAST investigation document". Also trigger when the user asks to trace observed UCAs to an incident or to derive corrective constraints from an investigation. |
| `diagram-type-scaffold` | 1 | Scaffold a new diagram type module under src/diagram_types/<name>/ and wire it into the registry. Use this when the user wants to add a new diagram type to the system. Trigger on phrases like "new diagram type", "add a diagram type", "scaffold diagram", or "create a <X> diagram type". |
| `grc-management` | 5 | Use this skill whenever the user is performing governance, risk, or compliance (GRC) work. Trigger on: "risk register", "risk assessment", "risk treatment", "compliance statement", "compliance obligation", "control coverage", "risk entity", "obligation entity", "ISO 31000", "ISO 27001", "GDPR compliance", "EU AI Act compliance", "CRA compliance", "grc-complete check", "coverage dashboard", "risk owner", "evidence links", "treat a risk", "accept a risk", "mitigate a risk", "obligation coverage", "create risk entity", "create obligation", "compliance gap", "risk heatmap", "risk register view", "control library". Also trigger when the user asks about assurance coverage, promotion safety checks, or compliance evidence traceability. |
| `ontology-module-scaffold` | 1 | Scaffold a new ontology module under src/ontologies/<name>/ and wire it into the module registry. Use this when the user wants to add a new base ontology (e.g. a new ArchiMate snapshot or a domain-specific element vocabulary). Trigger on phrases like "new ontology module", "scaffold ontology", "add an ontology", or "create a <X> ontology". |
| `reverse-architecture` | 1 | Use this skill whenever the user wants to reverse-engineer infrastructure-as-code (Terraform, Pulumi, CloudFormation, Bicep, etc.) into ArchiMate 4.0 model entities, connections, and diagrams. Trigger on phrases like "map terraform to the model", "reverse architect this infrastructure", "analyse the terraform and update the architecture", "what ArchiMate entities should I create for this terraform", "sync the architecture with the infra code", "create technology domain entities from the terraform", "model this cloud infrastructure", or any request that combines reading IaC code with creating or updating architectural model content. Also trigger when the user gives a path to a terraform project and asks what to do with it architecturally, or when they say "the terraform has changed, update the model". |
| `stpa-analysis` | 3 | Use this skill whenever the user is performing safety or security analysis using STPA or STAMP, or any request involving: "identify losses", "model control structure", "add UCA", "run STPA", "conduct STPA analysis", "unsafe control actions", "derive safety constraints", "derive security constraints", "STPA-Sec", "STAMP analysis", "control action", "loss scenario", "system hazard", "assurance constraint", "safety constraint", "model this controller", "bind a CSN node", "stpa complete check", "CAST investigation", "incident analysis". Also trigger when the user asks to create or view a control-structure diagram, a UCA matrix, or when they use the assurance MCP tools (assurance_create_node, assurance_add_edge, assurance_stpa_complete, assurance_model_this). |
| `usability-scenario-authoring` | 1 | Author or revise a persona/scenario usability specification under tools/usability_test/ — a new scenario, a new persona, or a change to the shared vocabularies. Use this when the user wants to extend usability-test coverage to a work type or a channel that is not covered yet. Trigger on phrases like "write a usability scenario", "add a persona", "new usability scenario", "cover modelling in the usability tests", "add an assurance scenario", "extend the persona catalog", "usability coverage for the MCP channel", or any request to describe a target user or a situation for usability evaluation. |
| `usability-scenario-run` | 3 | Execute and evaluate a persona/scenario usability run against the platform, or resume and report on one already in progress. Use this when the user wants to test the product with personas, run a usability evaluation of the GUI or the MCP surface, score how well a surface answers a target user's question, or produce a findings report with FMEA ratings. Trigger on phrases like "run the usability test", "run a usability scenario", "test this with personas", "usability evaluation", "persona stress test", "score the scenario", "usability findings report", "resume the usability run", or a request naming a scenario id from tools/usability_test/scenarios/. |
<!-- mcp-tools:end skills -->
