"""How a diagram file is written, and read back when a rewrite must not lose it.

Split from `artifact_write_formatting`, which had grown to hold four unrelated artifact formatters
under one name. The two halves here belong together: one writes a diagram's frontmatter, the other
reads it back so a caller changing one part hands the rest over untouched.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import TypedDict

import yaml  # type: ignore[import-untyped]

from src.application.modeling.diagram_identities import diagram_identities
from src.domain.diagrams.authored_groupings import NOT_YET_UPGRADED, stored_before_groupings_had_ids
from src.domain.diagrams.diagram_format_version import DIAGRAM_FORMAT_VERSION_KEY, stated_format_version
from src.domain.diagrams.diagram_type_field import DIAGRAM_TYPE_KEY
from src.domain.diagrams.layout.layout_block import LAYOUT_KEY, layout_as_written, read_layout
from src.domain.diagrams.layout.layout_checks import pruned_to
from src.domain.diagrams.rendering_options import RENDERING_OPTIONS_KEY, stated_options
from src.domain.purpose_lines import (
    CONCERNS_KEY,
    STAKEHOLDERS_KEY,
    PurposeLines,
    purpose_lines_as_written,
    read_purpose_lines,
)


def _dump_yaml_text(data: object) -> str:
    """Frontmatter YAML, dumped exactly as the other artifact formatters dump it.

    Serialisation is deliberately not centralised in this project — `yaml_documents` owns parsing and
    says so — and the options here are load-bearing: `sort_keys=False` keeps the declared key order a
    reader relies on, and the strip keeps the delimiter on its own line.
    """
    dumped = yaml.safe_dump(data, sort_keys=False)
    if not isinstance(dumped, str):
        raise TypeError("yaml.safe_dump returned non-string output")
    return dumped.strip()


class CarriedDiagramFields(TypedDict, total=False):
    """The `format_diagram_puml` arguments a rewrite must hand back unchanged."""

    keywords: list[str]
    diagram_format_version: int
    manual_layout: bool
    rendering_options: dict[str, str]
    tlp: str
    viewpoint: dict[str, object]
    purpose_lines: PurposeLines
    view_derivations: list[dict[str, object]]
    bindings: list[dict[str, object]]
    edge_labels: dict[str, str]
    authored_groupings: list[dict[str, object]]
    layout: dict[str, object]


def carried_diagram_fields(frontmatter: Mapping[str, object]) -> CarriedDiagramFields:
    """The fields a caller rewriting part of a diagram must pass back, read from its frontmatter.

    **`format_diagram_puml` writes only what it is given, so a field omitted is a field deleted.**
    Enumerating them at each call site is what went wrong: the project cascade delete passed eleven
    arguments and silently dropped nine, so deleting a model project stripped every foreign diagram's
    `keywords`, `authored-groupings`, `bindings`, `edge-labels`, `viewpoint`, `view_derivations`,
    `diagram-format-version`, `manual-layout` — which is what stops a hand-laid body being
    regenerated — and `tlp`, a confidentiality classification. Measured on a fixture repository:
    two keywords and one authored grouping present before the delete, both absent after, with the
    operation reporting `applied: true` and no warning.

    Named here because this module owns the mapping between a diagram's frontmatter keys and these
    arguments; a second reading of that mapping is how the nine went missing in the first place.
    """
    carried: CarriedDiagramFields = {}
    if isinstance(keywords := frontmatter.get("keywords"), list):
        carried["keywords"] = [str(k) for k in keywords]
    if DIAGRAM_FORMAT_VERSION_KEY in frontmatter:
        carried["diagram_format_version"] = stated_format_version(frontmatter)
    if frontmatter.get("manual-layout") is True:
        carried["manual_layout"] = True
    if chosen := stated_options(frontmatter):
        carried["rendering_options"] = chosen
    if isinstance(tlp := frontmatter.get("tlp"), str) and tlp:
        carried["tlp"] = tlp
    if isinstance(viewpoint := frontmatter.get("viewpoint"), dict):
        carried["viewpoint"] = dict(viewpoint)
    if not (purpose_lines := read_purpose_lines(frontmatter)).is_empty:
        carried["purpose_lines"] = purpose_lines
    if isinstance(derivations := frontmatter.get("view_derivations"), list):
        carried["view_derivations"] = [dict(d) for d in derivations if isinstance(d, dict)]
    if isinstance(bindings := frontmatter.get("bindings"), list):
        carried["bindings"] = [dict(b) for b in bindings if isinstance(b, dict)]
    if isinstance(labels := frontmatter.get("edge-labels"), dict):
        carried["edge_labels"] = {str(k): str(v) for k, v in labels.items()}
    if isinstance(groupings := frontmatter.get("authored-groupings"), list):
        carried["authored_groupings"] = [dict(g) for g in groupings if isinstance(g, dict)]
    if isinstance(layout := frontmatter.get(LAYOUT_KEY), dict):
        carried["layout"] = dict(layout)
    return carried


def format_diagram_puml(
    *,
    artifact_id: str,
    diagram_type: str,
    name: str,
    version: str,
    status: str,
    last_updated: str,
    keywords: list[str] | None = None,
    entity_ids_used: list[str] | None = None,
    connection_ids_used: list[str] | None = None,
    puml_body: str,
    diagram_entities: dict[str, object] | None = None,
    diagram_connections: list[dict[str, object]] | None = None,
    view_derivations: list[dict[str, object]] | None = None,
    bindings: list[dict[str, object]] | None = None,
    edge_labels: dict[str, str] | None = None,
    tlp: str | None = None,
    diagram_format_version: int | None = None,
    viewpoint: dict[str, object] | None = None,
    purpose_lines: PurposeLines | None = None,
    authored_groupings: list[dict[str, object]] | None = None,
    manual_layout: bool = False,
    layout: dict[str, object] | None = None,
    rendering_options: Mapping[str, str] | None = None,
) -> str:
    # A diagram name is a single-line label. Collapse control characters in the
    # (user-controlled) name so it cannot break out of the frontmatter `name:` value
    # or the `title` line into a standalone preprocessor directive that the renderer
    # would execute (e.g. "x\n!include /etc/passwd" reading a server file into the SVG).
    name = re.sub(r"[\r\n\t]+", " ", name).strip()
    frontmatter: dict[str, object] = {
        "artifact-id": artifact_id,
        "artifact-type": "diagram",
        "name": name,
        "version": version,
        "status": status,
    }
    if keywords:
        frontmatter["keywords"] = keywords
    frontmatter[DIAGRAM_TYPE_KEY] = diagram_type
    if diagram_format_version is not None:
        frontmatter[DIAGRAM_FORMAT_VERSION_KEY] = diagram_format_version
    if manual_layout:
        frontmatter["manual-layout"] = True  # hand-tuned body: sync reconciles bindings only
    if rendering_options:
        frontmatter[RENDERING_OPTIONS_KEY] = dict(rendering_options)
    if tlp:
        frontmatter["tlp"] = tlp
    if viewpoint is not None:
        frontmatter["viewpoint"] = viewpoint
    if purpose_lines is not None:
        frontmatter.update(purpose_lines_as_written(purpose_lines))
    if entity_ids_used:
        frontmatter["entity-ids-used"] = entity_ids_used
    if connection_ids_used:
        frontmatter["connection-ids-used"] = connection_ids_used
    if diagram_entities is not None:
        frontmatter["diagram-entities"] = diagram_entities
    if diagram_connections is not None:
        frontmatter["connections"] = diagram_connections
    if view_derivations:
        frontmatter["view_derivations"] = view_derivations
    if bindings:
        frontmatter["bindings"] = bindings
    if edge_labels:
        frontmatter["edge-labels"] = edge_labels
    if authored_groupings:
        # No writer stores a grouping without its id: one a caller states is given it before this
        # point, and one a file already held without it is the repository upgrade's to convert.
        if stored_before_groupings_had_ids(authored_groupings):
            raise ValueError(NOT_YET_UPGRADED)
        frontmatter["authored-groupings"] = authored_groupings
    if layout is not None:
        # Geometry is keyed by what the diagram holds, so what is written is cut down to that here,
        # at the one place a diagram file is composed: no writer can store a position for an
        # instance, grouping or relation the same file no longer states. A block that cannot be
        # read is refused rather than carried.
        kept, _dropped = pruned_to(
            read_layout(layout),
            diagram_identities(
                entity_ids_used=entity_ids_used, connection_ids_used=connection_ids_used,
                diagram_entities=diagram_entities, diagram_connections=diagram_connections,
                authored_groupings=authored_groupings, bindings=bindings,
            ),
        )
        if written := layout_as_written(kept):
            frontmatter[LAYOUT_KEY] = written
    frontmatter["last-updated"] = last_updated

    ordered_keys = [
        "artifact-id", "artifact-type", "name", "version", "status", "keywords",
        "diagram-type", "diagram-format-version", "manual-layout", RENDERING_OPTIONS_KEY, "tlp", "viewpoint",
        STAKEHOLDERS_KEY, CONCERNS_KEY,
        "entity-ids-used", "connection-ids-used", "diagram-entities", "connections",
        "view_derivations", "bindings", "edge-labels", "authored-groupings", LAYOUT_KEY,
        "last-updated",
    ]
    fm_out = {key: frontmatter[key] for key in ordered_keys if key in frontmatter}
    yaml_text = _dump_yaml_text(fm_out)

    body = _ensure_visible_title(puml_body, name)
    return f"---\n{yaml_text}\n---\n{body}"


def _ensure_visible_title(puml_body: str, title_text: str) -> str:
    lines = puml_body.strip("\n").splitlines()
    if not lines:
        return puml_body.strip("\n") + "\n"

    has_title = any(
        (not line.lstrip().startswith("'")) and re.match(r"^\s*title(\s|$)", line, flags=re.IGNORECASE)
        for line in lines
    )
    if has_title:
        return puml_body.strip("\n") + "\n"

    start_idx = next((i for i, line in enumerate(lines) if line.strip().startswith("@startuml")), 0)
    insert_idx = start_idx + 1
    for i in range(start_idx + 1, len(lines)):
        stripped = lines[i].strip()
        if not stripped or stripped.startswith("'"):
            continue
        if stripped.lower().startswith("!include"):
            insert_idx = i + 1
            continue
        break

    lines.insert(insert_idx, f"title {title_text}")
    return "\n".join(lines) + "\n"
