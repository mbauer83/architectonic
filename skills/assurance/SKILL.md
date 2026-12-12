---
name: assurance
description: >
  Read and write the confidential assurance store of an Architectonic deployment: hazards, unsafe
  control actions, constraints, risks, obligations, evidence, incidents and failure modes. Use for
  STPA or STPA-Sec, a CAST investigation of an outage or incident ("what went wrong last night"),
  FMEA, risk and compliance (ISO 27001, GDPR, EU AI Act, CRA), a GSN safety or security case, and
  for questions such as "show me the evidence for this control" or "which hazards touch this
  service". Not for SBOMs, CVEs or VEX, which security-signals covers.
---

# Working with the assurance store

The assurance store is separate from the architecture model: it is confidential, it is read and
written through the `assurance_*` tools on the assurance mounts, and its nodes point at
architecture elements, never the other way round. Reading the architecture side follows
`architectonic-orient`.

**Which analysis.** Before starting one, say what the subject is and which analyses it needs; more
than one may apply.

- *The environment may change in ways nobody designed for* (load, law, suppliers, organisation): a
  stress analysis (in `architecture-decisions`).
- *The subject is a controller that acts on something outside itself under a timeout, retry,
  lease, lock or leader election, or where two executions may overlap*: a hazard analysis (STPA,
  `references/stpa.md`) as well. A stress analysis asks what the environment does to the design;
  it does not ask what a correct-looking control action does at the wrong time.
- *Something has already gone wrong*: an accident analysis (CAST, `references/cast.md`).

State the choice and the reason where the analysis is recorded: a stress analysis's `context`, or
the method's record document. An analysis considered and left out may be stated there too, with
the reason.

## Before anything: the store and your clearance

`assurance_store_status` says whether the store is configured and unlocked and whether you are
cleared to read it. Records above your clearance are answered as not existing; computed answers
(completeness, coverage, the draft argument) carry `visibility_limited` when they cover less than
you asked for. Say so whenever it is true, and never conclude that something does not exist.
Writing needs the `assurance-writer` role as well as a clearance. Someone without either cannot
record anything here: write the finding down for an assurance owner (what happened or what is
missing, the elements involved by name, when, why it matters) and hand it over.

## Reading: the usual questions

| The question | The reads |
|---|---|
| "Which analyses are there?" | `assurance_list_analyses(method="STPA")`; `assurance_stats(analysis_id=…)` |
| "What does the store say about this component?" | `assurance_list_nodes(arch_artifact_id="APP@…", fields=["node_id", "node_type", "name", "status"])`, then `assurance_read_node(node_id=…)` |
| "Show me the evidence for this control." | the constraint by `assurance_list_nodes(node_type="assurance-constraint")`; its evidence by `assurance_list_edges(source_id=…, conn_type="evidenced-by")`; each node by `assurance_read_node` |
| "Which hazards, risks, obligations?" | `assurance_list_nodes(node_type="hazard")` (or `risk`, `obligation`, `incident`, `failure-mode`); `assurance_risk_register(analysis_id=…)` |
| "What is still open?" | `assurance_coverage(analysis_id=…)`, the method's completeness check (below), `assurance_verify` |
| "What does this method step mean?" | `assurance_guidance(topic="stpa-ucas")`; an unknown topic answers the list of topics |

Lists are pages: `{items, next_cursor, total}`, with `limit`, `cursor` and `fields`. Finding a
node by its words is on REST only (`GET /api/assurance/search?q=…`): over MCP, list by type and
read the names.

## Writing: the rules every method shares

- **The analysis comes first.** Every node is created inside one analysis:
  `assurance_create_analysis(name="Sign-in hazard analysis", method="STPA")` (methods: STPA, CAST,
  GRC, FMEA), or an existing one from `assurance_list_analyses`. Pass its `analysis_id` to every
  `assurance_create_node(analysis_id=…, node_type=…, name=…)`.
- **Ask for the concern class** (safety, security, privacy, operational) and the TLP before
  creating; do not assume them. They decide which verifier rules apply and who may read the node.
- **Edges by the ontology.** `assurance_add_edge(source_id=…, target_id=…, conn_type="leads-to")`;
  a type the pair does not permit is refused. Run `assurance_verify` before each method's
  completeness check: hard errors (`E…`) and coverage gaps are separate answers.
- **Architecture references are one way.** A node points at an architecture element with
  `assurance_register_arch_ref(assurance_node_id=…, arch_artifact_id=…, ref_type="binds-to")`
  (`refines-requirement` from a constraint to the requirement it refines; `evidenced-by-artifact`
  where an architecture artifact is the evidence). When the element does not exist yet,
  `assurance_model_this(assurance_node_id=…, suggested_arch_type=…, suggested_name=…)` answers
  three steps to carry out: create the element (with `architecture-modelling`), register the
  reference, then set `binding_status="bound"` with `assurance_edit_node`.
- **Documents.** A risk assessment, a treatment plan, a compliance statement, an STPA or CAST
  record and an assurance case are architecture documents (`artifact_create_document` with
  `doc_type="risk-assessment"`, … ; without a `body` the dry run shows the type's sections). They
  live in the architecture repository, which is git and not confidential: never copy confidential
  findings into them; cite node ids and summarise at the level the reader may see.

## The methods

Read the reference for the method before the first write of it.

| The work | Method | Reference | Complete when |
|---|---|---|---|
| What could go wrong with this system; hazards, unsafe control actions, constraints | STPA, STPA-Sec | `references/stpa.md` | `assurance_stpa_complete(analysis_id=…)` |
| Something went wrong: an outage, an incident, a near miss, a breach | CAST | `references/cast.md` | `assurance_cast_complete(analysis_id=…)` |
| How each component can fail, and which to harden first | FMEA | `references/fmea.md` | the matrix has no untouched cell |
| Risks, treatments, obligations from a standard or regulation, evidence | GRC | `references/grc.md` | `assurance_grc_complete(analysis_id=…)` |
| The argument that the system is acceptably safe or secure, in GSN | assurance case | `references/assurance-case.md` | `assurance_case_completeness(analysis_id=…)` |

The order when several are in play: STPA (or CAST) first, since FMEA, GRC and the case build on
its hazards and constraints; then FMEA against the same control structure; then GRC; the case
last. A constraint is valid without a risk: a risk prioritises treatment and never closes a safety
or security constraint.

## Over REST and in the GUI

Every read and write above is on REST under `/api/assurance/` and in the GUI under **Assurance**
(analyses, nodes, the graph, the method wizards, the FMEA matrix). Not over MCP: finding a node by
text (REST), and publishing a GSN argument into the architecture repository (REST and GUI). Saving the
architecture side of the work, and how a change reaches the enterprise, is in
`references/change-routes.md`.
