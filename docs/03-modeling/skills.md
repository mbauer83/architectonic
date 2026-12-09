# Agent skills

A skill is a folder of instructions an AI agent loads when a task matches the skill's description:
how to look something up in the model, how to carry a change from code back into it, how to run an
assurance method. The product's skills are in `skills/`, one folder each. A skill names the MCP
tools it uses, so it assumes the servers of [Interfaces & MCP](interfaces-and-mcp.md) are connected.
Only a skill's description is read when a session starts; the rest is read when a task calls for it.

&nbsp;

## Which skill for which work

The skills follow the flow of [how the product fits into a team's work](../media/how-it-fits.svg):
reading in the middle, planning on the left, building, running and assuring on the right.

**Asking and checking, in any role.** `architectonic-orient` is the entry. It answers questions from
the model in the asker's terms: what something is and why, what depends on it, whether requirements
are met, what changed, which engagement this is and what you may do. It needs only the read mount,
it explains how a change reaches the model and the enterprise when asked, and it names the skill
for any other work.

**Planning, modelling and deciding.** `architecture-modelling` authors entities, relations,
documents and diagrams in an engagement, from a sketch to verified content. `reverse-architecture`
brings infrastructure as code into the model and keeps it in line when the infrastructure changes.

**Building and running the system.** `architecture-for-implementers` is for coding agents. Before a
change it identifies the model elements the change touches, from the task's own references, the
files the model cites and what the code names, and says how sure it is. It collects what constrains
them, the decisions that apply and the guidelines and standards the model holds, and applies those
guidelines while writing the code. Afterwards it judges where the build departs from the model and
feeds that back by the route that fits.

**Assuring.** `assurance` reads and writes the confidential assurance store: hazard analysis (STPA),
incident investigation (CAST), failure modes (FMEA), risk and compliance, and the assurance case in
GSN, each method in a reference of its own. `security-signals` brings SBOMs and advisories in from
an agent or a build pipeline and answers which elements a vulnerability affects, and records that a
finding does not apply. Both need the assurance mounts and a clearance.

Every skill that makes or explains a change carries the same `references/change-routes.md`: saving
in an engagement, a change proposed to enterprise content, promotion and review, what "released" and
"archived" mean for each kind of artifact, and what someone without a write role does.

&nbsp;

## Installing them

**From the deployment, over MCP.** The read mounts serve the skills by the MCP skills extension
(`io.modelcontextprotocol/skills`, in Beta): `/mcp/read` serves the architecture skills and
`/mcp/assurance-read` the two that use the assurance tools. A client that supports the extension
lists them, shows each for approval and reads its files as resources (`skill://<skill>/<file>`), each
checked against the digest the listing states. The skills are the ones the deployment's version
ships, so they match its tools. Reading them takes the same access as the mount's tools.

**As files.** Claude Code reads skills from `.claude/skills/` in the project an agent works in, and
from `~/.claude/skills/` for every project. Copy the folders you want there from a checkout or a
release of the version your deployment runs:

```bash
mkdir -p .claude/skills
cp -r /path/to/architectonic/skills/architectonic-orient .claude/skills/
cp -r /path/to/architectonic/skills/architecture-for-implementers .claude/skills/
```

Each folder is complete on its own; `skills/_shared/` holds the source of the files several skills
carry and need not be copied. Other clients that read the same skill format take the same folders
in their own skills directory.

**For contributors.** The skills for work on this source tree, which scaffold a diagram type or an
ontology module and write or run a usability scenario, are in `skills-contrib/`. They name paths of a
source checkout, so they are not listed here and no deployment serves them.

&nbsp;

## The skills

The table states each skill's own name and description, which is what an agent's host reads to
decide whether to load it, and the mount that serves it. It is generated from the skills by
`uv run tools/docs/generate_mcp_docs.py`.

<!-- mcp-tools:begin skills -->
| Skill | Files | Served on | When an agent loads it |
|---|---|---|---|
| `architectonic-orient` | 4 | `/mcp/read` | Use first for any question answered from an Architectonic architecture model, before calling its read tools: what something is and why it exists, which decisions apply, what depends on what, which requirements are met, what to back up or deploy, what changed, where a newcomer starts, which diagram shows something, which engagement you are in and what you may do. Answers in the asker's terms. Reading only; not for general architecture advice or editing. |
| `architecture-decisions` | 3 | `/mcp/read` | Use when something about an architecture modelled in Architectonic is to be planned or decided before it is built: check and scope a backlog item or story, advise how much to model and document for it, work out and compare options or alternatives, weigh a trade-off, stress a proposal to make it more resilient (stress analysis, residuality), record, accept or supersede a decision (ADR), keep a target architecture beside today's and show the transition. Not for reading what was decided, authoring elements somebody already chose, or implementing. |
| `architecture-for-implementers` | 4 | `/mcp/read` | Use when implementing a story or changing code, an interface, data or a deployment in a system modelled in Architectonic, before coding and after: the model elements the change touches, what constrains them and why, what depends on them, the decisions that apply; then where the build departs from the model and who to tell, by which route ("I changed X, should I tell someone?"). Not for planning or choosing between designs, typos, formatting, renames or test-only edits. |
| `architecture-modelling` | 3 | `/mcp/read` | Use this skill whenever you are doing architectural planning, creating or updating architectural models, reverse architecture modelling, or verifying what was built against existing architectural plans. Covers ArchiMate, C4, assurance modelling, and SysML notation. Trigger on any request that involves modeling stakeholders, drivers, goals, outcomes, requirements, capabilities, courses of action, value streams, roles, processes, functions, services, application components, data objects, technology nodes, artifacts, C4 systems/containers/components, safety cases, STPA analyses, GRC frameworks, or system requirements against the architecture. Also trigger when the user asks to "add to the model", "connect X to Y", "what's in the model", "create an architecture element", "update the architecture", "check the architecture", "check the model", "create a C4 diagram", "model this component", "check the assurance case", "verify against the architecture", or anything that references the model or architecture repository. |
| `assurance` | 7 | `/mcp/assurance-read` | Read and write the confidential assurance store of an Architectonic deployment: hazards, unsafe control actions, constraints, risks, obligations, evidence, incidents and failure modes. Use for STPA or STPA-Sec, a CAST investigation of an outage or incident ("what went wrong last night"), FMEA, risk and compliance (ISO 27001, GDPR, EU AI Act, CRA), a GSN safety or security case, and for questions such as "show me the evidence for this control" or "which hazards touch this service". Not for SBOMs, CVEs or VEX, which security-signals covers. |
| `reverse-architecture` | 2 | `/mcp/read` | Turn infrastructure as code (Terraform, Pulumi, CloudFormation, Bicep) into technology-domain content of an Architectonic model, or bring the model back in line after the infrastructure changed. Use when given an infrastructure project and asked to model it, map it to the architecture, or check the model against it ("the terraform has changed, update the model"). Not for application code, which architecture-for-implementers covers. |
| `security-signals` | 2 | `/mcp/assurance-read` | Bring software inventory and vulnerability data into Architectonic and read what it means for the architecture: ingest an SBOM with its advisories from an agent or a build pipeline, see which elements a CVE affects, read an element's security posture, record that a finding does not apply (VEX), export or reconcile an AI-BOM. Use for SBOM, CVE, GHSA, vulnerability, VEX, supply-chain, dependency-risk or AI-inventory questions ("are we affected by CVE-…?"). |
<!-- mcp-tools:end skills -->
