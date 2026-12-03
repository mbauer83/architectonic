"""The boxes an author drew on a diagram, as a reconcile against the model leaves them.

A reconcile drops the entities the model no longer has, so every box that named one has to be read
again against what survives: a member that left is dropped with a warning, a box that lost every
member is removed with a warning, and neither happens silently. A diagram that predates the
``authored-groupings`` field has its boxes read out of its body once, here.
"""

from src.domain.artifact_id import stable_id


def reconciled_authored_groupings(
    fm: dict,
    puml_body: str,
    entity_records: list,
    further_drawings: frozenset[str],
) -> tuple[list[dict[str, object]], list[str]]:
    """The diagram's authored groupings, reconciled against the surviving entities.

    A member is an entity or one of its *further_drawings* — an occurrence the diagram states of an
    entity that survives. Read against the entities alone, a box of second drawings lost every
    member and was removed, with a warning that they had left a diagram still stating them.

    Frontmatter ``authored-groupings`` is authoritative once present. A diagram that
    predates the field migrates its hand-authored grouping rectangles out of the
    body — labeled, alias-less rectangles whose label is NOT one the generator
    produces (element-type plurals, domain titles). Members that left the diagram
    are dropped WITH a warning; an emptied grouping is removed with a warning,
    never silently.
    """
    from src.application.puml_grouping_parsing import parse_labeled_groupings  # noqa: PLC0415
    from src.domain.diagrams.recorded_references import pruned_groupings  # noqa: PLC0415

    raw = fm.get("authored-groupings")
    if isinstance(raw, list):
        source: list[dict[str, object]] = [dict(group) for group in raw if isinstance(group, dict)]
    else:
        source = _captured_authored_groupings(puml_body, entity_records, parse_labeled_groupings)

    surviving_short = {stable_id(record.artifact_id) for record in entity_records}
    pruned = pruned_groupings(
        source, lambda member: stable_id(member) in surviving_short or member in further_drawings,
    )
    warnings = [
        f"authored grouping '{label}': member {member} left the diagram and was dropped"
        for label, member in pruned.dropped_members
    ] + [
        f"authored grouping '{label}' removed — all its members left the diagram"
        for label in pruned.emptied_labels
    ]
    return pruned.groupings, warnings


def _captured_authored_groupings(puml_body: str, entity_records: list, parse) -> list[dict[str, object]]:
    """Migrate hand-authored grouping rectangles from a body into structured form."""
    from src.application.artifacts.parsing import normalize_puml_alias  # noqa: PLC0415
    from src.domain.diagrams.recorded_references import GROUPING_MEMBERS_KEY  # noqa: PLC0415
    from src.infrastructure.app_bootstrap import get_module_registry  # noqa: PLC0415
    from src.infrastructure.rendering.archimate_entity_declarations import (  # noqa: PLC0415
        ordered_entity_type_groups,
    )

    generated_labels = {label for label, _ in ordered_entity_type_groups(list(entity_records), get_module_registry())}
    generated_labels |= {str(getattr(record, "domain", "") or "").title() for record in entity_records}
    id_by_alias = {
        normalize_puml_alias(record.display_alias): record.artifact_id
        for record in entity_records
        if record.display_alias
    }
    captured: list[dict[str, object]] = []
    for grouping in parse(puml_body):
        if grouping.label in generated_labels:
            continue
        member_ids = [id_by_alias[alias] for alias in grouping.member_aliases if alias in id_by_alias]
        if member_ids:
            captured.append(
                {"label": grouping.label, "stereotype": grouping.stereotype,
                 GROUPING_MEMBERS_KEY: member_ids}
            )
    return captured
