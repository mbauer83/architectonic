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

**Working on this repository.** The skills for contributors, which scaffold a diagram type or an
ontology module and author or run a usability scenario, live in `skills-contrib/`. They name paths
of a source checkout, so they are not listed here and no deployment serves them.

&nbsp;

## The skills

The table states each skill's own name and description, which is what an agent's host reads to
decide whether to load it. It is generated from the skills by
`uv run tools/docs/generate_mcp_docs.py`.

<!-- mcp-tools:begin skills -->
| Skill | Files | Served on | When an agent loads it |
|---|---|---|---|
| `architectonic-orient` | 4 | `/mcp/read` | Use first for any question answered from an Architectonic architecture model, before calling its read tools: what something is and why it exists, which decisions apply, what depends on what, which requirements are met, what to back up or deploy, what changed, where a newcomer starts, which diagram shows something, which engagement you are in and what you may do. Answers in the asker's terms. Reading only; not for general architecture advice or editing. |
| `architecture-for-implementers` | 4 | `/mcp/read` | Use when implementing a story or changing code, an interface, data or a deployment in a system modelled in Architectonic, before coding and after: the model elements the change touches, what constrains them and why, what depends on them, the decisions that apply; then where the build departs from the model and who to tell, by which route ("I changed X, should I tell someone?"). Not for planning or choosing between designs, typos, formatting, renames or test-only edits. |
| `architecture-modelling` | 3 | `/mcp/read` | Use this skill whenever you are doing architectural planning, creating or updating architectural models, reverse architecture modelling, or verifying what was built against existing architectural plans. Covers ArchiMate, C4, assurance modelling, and SysML notation. Trigger on any request that involves modeling stakeholders, drivers, goals, outcomes, requirements, capabilities, courses of action, value streams, roles, processes, functions, services, application components, data objects, technology nodes, artifacts, C4 systems/containers/components, safety cases, STPA analyses, GRC frameworks, or system requirements against the architecture. Also trigger when the user asks to "add to the model", "connect X to Y", "what's in the model", "create an architecture element", "update the architecture", "check the architecture", "check the model", "create a C4 diagram", "model this component", "check the assurance case", "verify against the architecture", or anything that references the model or architecture repository. |
| `assurance` | 7 | `/mcp/assurance-read` | Read and write the confidential assurance store of an Architectonic deployment: hazards, unsafe control actions, constraints, risks, obligations, evidence, incidents and failure modes. Use for STPA or STPA-Sec, a CAST investigation of an outage or incident ("what went wrong last night"), FMEA, risk and compliance (ISO 27001, GDPR, EU AI Act, CRA), a GSN safety or security case, and for questions such as "show me the evidence for this control" or "which hazards touch this service". Not for SBOMs, CVEs or VEX, which security-signals covers. |
| `reverse-architecture` | 2 | `/mcp/read` | Turn infrastructure as code (Terraform, Pulumi, CloudFormation, Bicep) into technology-domain content of an Architectonic model, or bring the model back in line after the infrastructure changed. Use when given an infrastructure project and asked to model it, map it to the architecture, or check the model against it ("the terraform has changed, update the model"). Not for application code, which architecture-for-implementers covers. |
| `security-signals` | 2 | `/mcp/assurance-read` | Bring software inventory and vulnerability data into Architectonic and read what it means for the architecture: ingest an SBOM with its advisories from an agent or a build pipeline, see which elements a CVE affects, read an element's security posture, record that a finding does not apply (VEX), export or reconcile an AI-BOM. Use for SBOM, CVE, GHSA, vulnerability, VEX, supply-chain, dependency-risk or AI-inventory questions ("are we affected by CVE-…?"). |
<!-- mcp-tools:end skills -->
