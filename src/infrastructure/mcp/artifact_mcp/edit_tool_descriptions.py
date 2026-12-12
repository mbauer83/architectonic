"""MCP edit tool description text."""

from src.domain.diagrams.authored_groupings import GROUPING_ID_FORM

#: Said once for the two tools that take groupings, so create and edit cannot describe them apart.
GROUPING_RULES_AND_IDS = (
    "Instead of entity-ids a grouping may state rule: {domain: <name>} or rule: {type: <element type>} "
    "(within its parent) and then holds whatever of the diagram the rule admits; a listed grouping "
    "claims its members first, then the most specific rule. A ruled grouping stands in place of the "
    "computed box of its rule and switches no other computed box off: that is decided by "
    "rendering_options layer_boxes and type_boxes (automatic | own). While type_boxes is automatic a "
    "type box is still drawn round two or more elements of one type inside a ruled domain box, and "
    "while layer_boxes is automatic a layer no grouping rules still gets its box. Pass "
    "rendering_options={layer_boxes: 'own', type_boxes: 'own'} with the groupings for them to be the "
    "diagram's whole list of boxes; what no grouping holds then stands unboxed. Every grouping has a "
    "stable id ('g-…'): send back the id you read "
    "to keep a box's identity; one sent without an id is new and is given one. To choose one yourself, "
    + GROUPING_ID_FORM + "."
)

#: Said once for the two tools that take a whole layout block.
LAYOUT_ARGUMENT = (
    "layout: the diagram's whole layout block — geometry only, for a diagram drawn from the model: "
    "{grid, elements: {<instance id>: {x, y, w?, h?}}, boxes: {<grouping id> | 'rule:domain=<name>' | "
    "'rule:domain=<name>/type=<element type>': {x, y, w?, h?}}, relations: {<relation key, as for "
    "edge_labels>: {from: {side, at}, to: {side, at}, via: [[x, y], …], label: {at, dx, dy}}}, "
    "z: {<instance or box>: <int>}}. Positions and sizes are whole numbers, side is top|right|bottom|"
    "left, at is a fraction 0–1. Every key must name something the diagram holds. Pass {} to remove "
    "the layout and return the diagram to PlantUML's arrangement with nothing else changed; omit to "
    "keep it. A diagram is either manual-layout or laid out, never both. This stores and verifies a "
    "layout; the stored picture is still PlantUML's."
)

#: Said once for the two tools that take a diagram's purpose line, so create and edit cannot describe it apart.
PURPOSE_LINES_ARGUMENT = (
    "stakeholders / concerns: who the diagram is for and what it answers. Each is a list whose entries "
    "are prose ('Operations team') or a reference {ref: <artifact id>} — a stakeholder element for "
    "stakeholders, a motivation element (driver, goal, assessment, requirement, …) stating the concern "
    "for concerns. A reference to a missing element is refused (E186), to an unsuitable type too "
    "(E187). A diagram applying a viewpoint shows the viewpoint's lists wherever it states none of its "
    "own. On edit, omit a list to keep it and pass [] to clear it."
)

#: Said once for create and edit, so the two cannot describe the options apart.
RENDERING_OPTIONS_ARGUMENT = (
    "rendering_options: how the diagram is drawn, as {name: value} for options its type offers — ArchiMate "
    "views offer direction (top_to_bottom | left_to_right) and type_markers (icons | labels); C4 views "
    "direction (left_to_right | top_to_bottom) and node_descriptions (hidden | shown). Every type's options, "
    "values and defaults are served beside its structure (artifact_authoring_guidance diagram_type=…, "
    "structure.rendering_options). A name or value the type does not offer is refused. On edit, values are "
    "laid over the stored ones (omit to keep them) and the body is redrawn with them, except a body kept as "
    "written (manual-layout); a value equal to the default is not stored. An option whose two values are "
    "automatic | own is a box switch (ArchiMate: layer_boxes, type_boxes). `own` hands the boxes of that kind "
    "drawn now over to the diagram as its own groupings: none is removed and the picture does not change, and "
    "they can then be renamed, deleted and nested. `automatic` replaces those groupings with computed boxes, "
    "keeping every box an author drew. The answer names them "
    "(boxes_written_down, boxes_replaced); dry_run answers the same and writes nothing."
)

EDIT_ENTITY_DESCRIPTION = (
    "Edit an existing entity. Pass only fields to change; omitted fields are preserved. "
    "Supports name, summary, properties, notes, keywords, version, status, "
    "group (str|None — re-home to a different model-project slug). "
    "properties and attribute_types are PATCHED key by key: send only the attributes you are "
    "changing and the rest are kept. Map a key to null to remove that attribute. "
    "accepted_advice acknowledges advice findings (artifact_verify's 'advice'), as [{code, reason}] "
    "with a short reason; it replaces the stored set and [] clears it. An acknowledged advice is quiet "
    "at every status. Only advice codes (A…) are accepted — a warning or error code is refused. "
    "Bumps last-updated automatically. Regenerates macros if name changes. "
    "artifact_id: full (PREFIX@epoch.random.slug) or short (PREFIX@epoch.random) form."
)

EDIT_CONNECTION_DESCRIPTION = (
    "Edit or remove a connection in an .outgoing.md file. "
    "Identify by source_entity + target_entity + connection_type. "
    "operation='update' (default) changes description, src_multiplicity, tgt_multiplicity, "
    "specialization(s), and/or metadata; pass '' to remove an existing multiplicity or "
    "specialization, omit (null) to preserve. metadata is PATCHED key by key like entity "
    "properties: send only the keys you change; map a key to null to remove it. "
    "operation='remove' deletes the connection from the model and, in the same write, from every diagram "
    "that draws it; the answer's redrawn_diagrams names them, and a dry run names them without writing. The "
    "elements stay drawn. A diagram laid out by hand keeps drawing it and refuses the deletion, named. "
    "source_entity/target_entity: full (PREFIX@epoch.random.slug) or short (PREFIX@epoch.random) form."
)

EDIT_CONNECTION_ASSOCIATIONS_DESCRIPTION = (
    "Add or remove second-order association entity IDs from a connection. "
    "Associations link a connection to additional entities beyond source and target "
    "(stored as <!-- §assoc ENTITY_ID --> annotations). "
    "add_entities and remove_entities may both be provided in one call. "
    "source_entity/target_entity: full (PREFIX@epoch.random.slug) or short (PREFIX@epoch.random) form."
)

#: Said in one place: what each argument of the edit does to what is stored.
EDIT_DIAGRAM_ARGUMENT_RULES = (
    "What each argument does to what the diagram stores — REPLACES the whole set: diagram_entities, "
    "diagram_connections, view_derivations, authored_groupings, keywords, stakeholders, concerns, viewpoint, "
    "layout, and entity_ids / connection_ids as set out below. LAID OVER the stored ones by key: bindings (a "
    "binding whose id is stored replaces that binding, any other is added; shorthand on an element is "
    "normalized into one), edge_labels (null removes a key) and rendering_options. Every other field is set "
    "when given and kept when omitted. To change one element, connection, member or binding and keep the "
    "rest, call artifact_patch_diagram instead: its arguments are deltas, so a dry run of it shows nothing "
    "else leaving. "
)

EDIT_DIAGRAM_DESCRIPTION = (
    "Edit an existing diagram. " + EDIT_DIAGRAM_ARGUMENT_RULES +
    "Binding modes (pass mode=): 'refresh-derivation'"
    " (requires derivation_id — runs strategy, returns diff + base_revision, no write); "
    "'apply-diff' (requires diff + base_revision — applies diff with stale-write check); "
    "'propose-bindings' (requires entity_ids/connection_ids — returns proposals, no write); "
    "'detach-binding' (requires binding_id — removes binding). "
    "Default (no mode): puml='auto-sync' is projection-aware — scope-bound diagrams "
    "re-run their projector (never deleted on empty result); ArchiMate diagrams reconcile "
    "refs; standalone diagrams re-render. Explicit puml replaces the body and may be compact — "
    "the standard header (skinparams, Rel_ defines, stereotype sprites) is auto-injected. "
    "entity_ids/connection_ids without puml SET what the diagram draws: exactly those entities, "
    "with the body regenerated to match — so dropping an id removes that element, and any "
    "connection that loses an endpoint. Omit connection_ids beside entity_ids to draw whatever the "
    "model connects the members with; an edit that names neither keeps both lists as stored. "
    "To supply the body yourself instead, pass puml together with entity_ids: "
    "your body is kept and the recorded refs are reconciled against it. "
    "WITH puml, entity_ids and connection_ids each REPLACE the recorded list — passing them is "
    "stating the set, so this is how you correct a diagram whose refs are wrong (e.g. a view re-cut "
    "to a narrower scope). Omit them and the refs are inferred from the body instead, which is "
    "deliberately conservative: a stored ref is dropped only where the body positively contradicts "
    "it, and a hand-laid ArchiMate body draws plain arrows that cannot be attributed, so nothing is "
    "contradicted and nothing is dropped. `artifact_verify` names each wrong entry (W307). "
    "A recorded entity the new body neither declares nor binds a part to is taken off entity-ids-used, "
    "with the box members and connection refs only it kept, and the answer names them "
    "(removed_entity_ids, removed_connection_ids); a stated entity_ids is kept as stated. A "
    "puml='auto-sync' that draws the body again from the diagram's own elements does the same, so an "
    "entity no lane, step or lifeline is bound to leaves the record. "
    "entity_ids/connection_ids are ALSO honoured beside puml='auto-sync', and only there do they "
    "leave the body untouched — which is how a hand-drawn diagram's lists are corrected without "
    "resending its layout, whether or not manual_layout is set. A sync that would regenerate the body "
    "refuses them, because that body "
    "decides its own references. Three kinds of diagram "
    "own their picture another way and refuse entity_ids, naming what to use: model-backed "
    "(change its scoped-by binding, then puml='auto-sync'), standalone (pass diagram_entities), "
    "manual-layout (pass puml in the same call, or manual_layout=false). "
    "authored_groupings regenerates the body the same way and replaces the diagram's boxes "
    "wholesale; alone, it keeps the members and the relations the diagram already draws: "
    "[{label, entity-ids: [...], groups: [ ...nested... ]}]. A member may name an entity id or an "
    "occurrence id, so an entity drawn twice can sit in a different box each time; each drawing "
    "belongs to one box, first declaration winning. The look is DERIVED — members all in one domain "
    "give that domain's look, members from several give the dashed ArchiMate grouping look — so omit "
    "stereotype unless you mean to override it. " + GROUPING_RULES_AND_IDS + " " + LAYOUT_ARGUMENT + " "
    "Frontmatter fields updated if provided. "
    "ArchiMate occurrence edits may pass diagram_entities={'occurrence': "
    "[{'id': '<occurrence-id>', 'backing_entity_id': '<model-entity-id>'}]}; "
    "the occurrence id distinguishes the diagram element and visual_role is optional metadata. "
    "edge_labels: per-diagram edge-label overrides, merged into the stored ones — each keyed by the "
    "relation it labels: the connection's artifact_id, or '<connection id>@<source instance>><target "
    "instance>' where an end is a further occurrence (an instance is an entity id or an occurrence "
    "id); a connection the diagram holds itself is keyed by its id within the diagram. A null value "
    "removes that key; omit to keep the stored overrides. "
    "viewpoint: replace the diagram's ViewpointApplication frontmatter — "
    "{slug, version, enforcement_override?, derivation_params?}; omit to keep the existing "
    "application (if any) unchanged. Call artifact_query_viewpoint(action='list') to discover "
    "slugs/versions; a viewpoint applied to a diagram type it does not list in representation_types "
    "is allowed and reported as W183. " + PURPOSE_LINES_ARGUMENT + " " + RENDERING_OPTIONS_ARGUMENT + " "
    "group (str|None — re-home to a different diagram-collection slug; moves the source "
    "file and its rendered PNG/SVG; only applies to the default write path, not mode= "
    "dispatch or puml='auto-sync'). "
    "Re-verifies and re-renders PNG on every write. "
    "Matrix diagrams (diagram-type: matrix) are markdown tables, not PUML: only "
    "name/keywords/version/status/tlp/group are supported here (metadata + group move, "
    "table content preserved); puml/diagram_entities/diagram_connections/bindings/viewpoint/"
    "stakeholders/concerns/etc. "
    "are rejected — call artifact_create_matrix with artifact_id set to change table content. "
    "artifact_id: full (PREFIX@epoch.random.slug) or short (PREFIX@epoch.random) form."
)

DELETE_ENTITY_DESCRIPTION = (
    "Delete a single entity (and its own .outgoing.md file, if any). Blocks with a dependency "
    "list if the entity has incoming connections, is referenced by any diagram, or has a global "
    "entity reference — delete or update those first. For a batch, or when dependents should be "
    "deleted/reconciled together in one transaction, use artifact_bulk_delete instead; this tool "
    "is the lighter-weight single-item path (no full-repo staging copy). "
    "warnings name what the deletion leaves behind without refusing it: documents that still link the "
    "entity, and assurance references to it on nodes you may see, which then dangle; re-target those "
    "with assurance_retarget_arch_refs or remove them with assurance_remove_arch_ref. "
    "artifact_id: full (PREFIX@epoch.random.slug) or short (PREFIX@epoch.random) form."
)

DELETE_DIAGRAM_DESCRIPTION = (
    "Delete a single diagram, including its rendered PNG/SVG output. Blocks if any classifier the "
    "diagram hosts is still referenced by another diagram. For a batch, or a cascade spanning "
    "connections/entities/diagrams together, use artifact_bulk_delete instead; this tool is the "
    "lighter-weight single-item path (no full-repo staging copy). "
    "artifact_id: full (PREFIX@epoch.random.slug) or short (PREFIX@epoch.random) form."
)
