"""Every response model permitted to carry fields this surface does not declare, named one by one.

A closed model is the default and the point: an open one publishes `additionalProperties: true`, which
documents "an object" and promises nothing — the state of 69 of 161 operations before 0.2.0.

**The roster names concrete models, not base classes.** Inheritance was the first design and it was too
weak: `AssuranceNodeRecord` and `AffectedEntity` were open by inheriting `_FeedShaped`, and neither is
an external-feed row — an assurance node is this system's own aggregate. Nothing counted, so a model
became open by attaching whichever base was nearest, and the reason recorded in that base's docstring
was simply wrong. A roster keyed by model makes each exception cost one visible line with a reason
beside it, and `tests/architecture/test_open_response_models.py` holds the two in exact correspondence.

Reasons are not interchangeable. Some are *decisions* — the schema belongs to someone else, and mirroring
it here would drop whatever they added since the last mirror. Two are *temporary*, tracked against the
work that will remove them, and a test fails when that work finishes and the entry is still here.

**There are two rosters, because there are two ways to publish an arbitrary object.** A model with
`extra="allow"` is the visible one. The other is a *field* typed `dict[str, Any]`: the model around it
forbids extras, its docstring says "closed", and the schema it publishes says `additionalProperties:
true` for that property. `WriteResultResponse.verification` was one, on every mutation the surface
serves, and the roster keyed by model could not see it — the check read `model_config["extra"]`, which
is silent about field types. `OPEN_RESPONSE_FIELDS` names those, keyed `Model.field`, and the check now
reads the *published schema* so neither form can hide.
"""

from __future__ import annotations

from typing import Literal

OpenReason = Literal[
    "module-owned",
    "feed-owned",
    "authored",
    "rule-owned",
    "foreign-vocabulary",
    "pending-decision",
    "awaiting-contract",
]

#: The schema belongs to a **diagram-type module**. Placement data for a bowtie is not shaped like a C4
#: container's, and enumerating both here would make the ontology's extensibility depend on this
#: package: adding a field to a module would mean editing a delivery DTO, and forgetting to would drop
#: the field in transit.
MODULE_OWNED: OpenReason = "module-owned"

#: The schema belongs to an **external security feed** — SBOM components, vulnerability findings, VEX
#: revisions. Findings are evidence, and dropping a field from evidence in transit is worse than
#: passing an undeclared one.
FEED_OWNED: OpenReason = "feed-owned"

#: The keys are the **artifact's own authored data** — its type's attribute schema decides them, or
#: nothing does and the repository round-trips unmodelled frontmatter verbatim. Declaring them here
#: would mean this package deciding what an entity may say about itself.
AUTHORED: OpenReason = "authored"

#: The keys are written by the **verification rule** that raised the finding, and rules live in the core
#: verifier and in diagram-type modules alike — the datatype module's unresolved-type-reference finding
#: carries `classifier`/`candidates`, the workspace-identity rule carries `committed_host`. Enumerating
#: them would make a module's findings depend on this package to reach a client.
RULE_OWNED: OpenReason = "rule-owned"

#: The value's vocabulary belongs to an **external specification** — a JSON Schema document, say. Its
#: keywords are that specification's, so mirroring them here would make this package a second, lagging
#: definition of something already defined.
FOREIGN_VOCABULARY: OpenReason = "foreign-vocabulary"

#: Awaiting a **maintainer decision** recorded beside the entry. Open until then rather than closed to a
#: shape nobody has agreed, because guessing the closed form would put an invented contract in the
#: published document. Nothing carries it: the vocabulary stays so the check that forbids a temporary
#: reason outliving its work has something to forbid, and so the next one is spelled the same way.
PENDING_DECISION: OpenReason = "pending-decision"

#: The **migration placeholder**: an operation whose response has not been derived from its producer
#: yet, tracked operation-by-operation in `route_policy._response_contracts`. That ledger is empty and
#: nothing carries this reason any more; it stays for the same purpose `pending-decision` does.
AWAITING_CONTRACT: OpenReason = "awaiting-contract"

#: The complete roster. A served model with `extra="allow"` that is absent here is a contract nobody
#: agreed to; an entry here that nothing serves is a standing exception for something that no longer
#: exists, which is how the next one gets waved through.
OPEN_RESPONSE_MODELS: dict[str, OpenReason] = {
    # ── The diagram-type modules own these shapes ─────────────────────────────
    "DiagramTypeMemberItem": MODULE_OWNED,
    # A document schema is a repository-local JSON file served after normalization, so its top level
    # is the author's. Refusing a key this package does not know would 500 a read of a repository
    # whose schema file simply says more than the loader normalizes.
    "DocumentSchemaEntry": AUTHORED,
    # A value column of a document type's typed table is written as a property of an attribute schema
    # is: the keys beside the declared ones are JSON Schema's, and the column with its `type` is the
    # schema of one cell.
    "DocumentTableColumn": FOREIGN_VOCABULARY,

    # ── The security feeds own these ──────────────────────────────────────────
    "SecurityComponentRecord": FEED_OWNED,
    "SecurityFindingRecord": FEED_OWNED,
    "VexRevisionRecord": FEED_OWNED,
    # A snapshot is the feed's own ingest artifact: its fields are whatever the scanner recorded.
    "SnapshotRecord": FEED_OWNED,
}

#: Every *field* of a closed model whose type publishes `additionalProperties: true` — the other way an
#: arbitrary object reaches a client, and the way that stayed invisible until `verification` was found on
#: every mutation response. Keyed `Model.field`, exactly as
#: `tests/architecture/test_open_response_models.py` reports it from the published schema.
#:
#: An `awaiting-contract` entry here is a field whose closed shape is already legible from its producer,
#: named beside the entry, and left for the slice that owns that surface. They cannot be forgotten: the
#: same test that retires the model-level drain requires this roster to hold nothing temporary once the
#: operation ledger empties, so "every operation typed" cannot be reached while an operation's response
#: still contains an object nobody described.
OPEN_RESPONSE_FIELDS: dict[str, OpenReason] = {
    # ── The artifact's own data ───────────────────────────────────────────────
    # `attributes`/`properties` keys come from the entity type's attribute schema and their value types
    # from each attribute's declared type; `extra` and `metadata` are frontmatter this system does not
    # model and returns as written.
    "EntityDetailResponse.attributes": AUTHORED,
    "EntityDetailResponse.properties": AUTHORED,
    "EntityDetailResponse.extra": AUTHORED,
    "DocumentDetailResponse.extra": AUTHORED,
    "DiagramDetailResponse.extra": AUTHORED,
    # A candidate's picture starts from a stored diagram, whose read it repeats.
    "PictureStartResponse.extra": AUTHORED,
    "ConnectionSummary.metadata": AUTHORED,
    "DiagramContextConnection.metadata": AUTHORED,
    # The two versions' frontmatter, side by side for a field-level diff. Whatever the author wrote is
    # what the resolution UI has to show, so declaring a shape here would hide the fields it cannot
    # name — in the one place a person is deciding which version to keep.
    "PromotionEntityConflict.engagement_fields": AUTHORED,
    "PromotionEntityConflict.enterprise_fields": AUTHORED,
    # Keys are the definition's authored column sources; values are whatever those attribute paths
    # resolve to on the entity — its Properties table, its frontmatter, or a derived attribute. The
    # column source decides the type, so declaring one here would be this package deciding what an
    # attribute may hold.
    "EntityItemSummaryResponse.column_values": AUTHORED,
    "ProjectedOccurrenceResponse.column_values": AUTHORED,
    # A scratchpad and its notes carry custom structured attributes through the same JSON-schema'd
    # mechanism an entity's do, so the keys are the author's and the value types come from whichever
    # schema the attribute was declared under. Declaring a shape here would be this package deciding
    # what a half-formed thought may say about itself — in the one surface built for the thought that
    # has not been decided yet.
    "ScratchpadResponse.attributes": AUTHORED,
    "NoteWire.attributes": AUTHORED,

    # ── A diagram-type module owns the shape ──────────────────────────────────
    # `EntityDetailResponse.display_blocks` was here. The module owns the *keys* — which display
    # languages an entity carries a block for — but not the value type: a block is rendering text,
    # and `EntityRecord.display_blocks` is a `Mapping[str, str]`. It is `dict[str, str]` now, so the
    # keys stay the module's and the values are declared.
    # Placement data keyed by entity id, and the diagram kind decides what is in it: a datatype
    # classifier's attributes are not shaped like a C4 container's boundary.
    "DiagramDetailResponse.diagram_entities": MODULE_OWNED,
    "PictureStartResponse.diagram_entities": MODULE_OWNED,
    "DiagramPartsPreviewResponse.diagram_entities": MODULE_OWNED,
    # The diagram type's own `project_store_graph` decides these. A bowtie's placement data is not
    # shaped like a control structure's, and enumerating both would make the ontology's extensibility
    # depend on this package.
    "AssuranceRenderedDiagramResponse.nodes": MODULE_OWNED,
    "AssuranceRenderedDiagramResponse.edges": MODULE_OWNED,
    # The properties a diagram kind declares on its *own* entity types, each a JSON Schema fragment
    # with `required` beside it. A sequence lifeline's properties are not a swimlane's.
    "OwnEntityTypeGuidance.domain_properties": MODULE_OWNED,
    # What `read_diagram_extras` and `build_context_extras` return. The hooks exist so a diagram kind
    # can say something this package has never heard of; these two fields are where that arrives, and
    # they are the only level of either read that is open.
    "DiagramDetailResponse.type_extras": MODULE_OWNED,
    "DiagramContextResponse.type_extras": MODULE_OWNED,
    "CandidatePictureContext.type_extras": MODULE_OWNED,

    # A documentation block about the viewpoint query language, keyed by topic and heterogeneous by
    # nature — a schema version, a comparator glossary, reserved paths, a worked example. A field per
    # topic would make this DTO the place every change to the language has to be mirrored.
    "WriteHelpResponse.viewpoints": MODULE_OWNED,

    # ── The rule that raised the finding owns the shape ───────────────────────
    "VerificationIssueResponse.details": RULE_OWNED,
    "VerificationIssueResponse.actions": RULE_OWNED,

    # ── Someone else's vocabulary ─────────────────────────────────────────────
    # A JSON Schema document, served so an authoring form validates against exactly what the verifier
    # validates against. Mirroring the meta-schema here would be this package's second-hand copy of it.
    "EntitySchemaResponse.schema": FOREIGN_VOCABULARY,
    # The parameters of the MCP tool the step names — three different tools across the three steps.
    # Their signatures are theirs, and restating them would make this the place every change to any of
    # them has to be echoed.
    "ModelThisTaskStep.params": FOREIGN_VOCABULARY,
    # A JSON Schema fragment, for the same reason as the entity schema route's.
    "DiagramOwnPropertySpecResponse.schema": FOREIGN_VOCABULARY,
    # A CycloneDX 1.6 ML-BOM. That specification versions itself, and mirroring its component,
    # dependency and model-card vocabulary here would make this package a second, lagging definition
    # of it — and drop whatever CycloneDX added since the last mirror, in transit, from a document
    # whose whole purpose is to be exchanged with other tools.
    "AiBomExportResponse.bom": FOREIGN_VOCABULARY,
    # Three more JSON Schema documents, for the same reason as the entity schema route's: the merged
    # metadata schema a connection pair authors against, the schema for a diagram kind's
    # `diagram-entities` block, and a document type's frontmatter schema.
    "MetadataSchemaBlock.schema": FOREIGN_VOCABULARY,
    "DiagramTypeGuidance.diagram_entities_schema": FOREIGN_VOCABULARY,
    "DocumentSchemaEntry.frontmatter_schema": FOREIGN_VOCABULARY,

}
