"""The boxes an author drew on a diagram, as a reconcile against the model reads them.

``authored-groupings`` is authoritative once present. A diagram that predates the field has its boxes read
out of its body once, here. What a reconcile then takes out of them — the members the model lost, the
boxes left empty — is the one owner's to say (`diagram_recorded_entities.without_the_drawings_of`).
"""

from collections.abc import Collection

from src.domain.artifact_id import stable_id
from src.domain.diagrams.recorded_references import grouping_member_ids


def authored_groupings_read(fm: dict, puml_body: str, entity_records: list) -> list[dict[str, object]]:
    """The diagram's authored groupings: as its frontmatter states them, else as its body draws them.

    A diagram that predates the field migrates its hand-authored grouping rectangles out of the body —
    labeled, alias-less rectangles whose label is NOT one the generator produces (element-type plurals,
    domain titles).
    """
    from src.application.puml_grouping_parsing import parse_labeled_groupings  # noqa: PLC0415

    raw = fm.get("authored-groupings")
    if isinstance(raw, list):
        return [dict(group) for group in raw if isinstance(group, dict)]
    return _captured_authored_groupings(puml_body, entity_records, parse_labeled_groupings)


def members_naming_nothing(
    groupings: list[dict[str, object]], entity_records: list, further_drawings: Collection[str],
) -> list[str]:
    """The members of *groupings* that are neither one of *entity_records* nor one of *further_drawings* —
    an occurrence the diagram states of an entity that survives. Read against the entities alone, a box of
    second drawings lost every member."""
    surviving = {stable_id(record.artifact_id) for record in entity_records}
    return [
        member for member in dict.fromkeys(grouping_member_ids(groupings))
        if stable_id(member) not in surviving and member not in further_drawings
    ]


def _captured_authored_groupings(puml_body: str, entity_records: list, parse) -> list[dict[str, object]]:
    """Migrate hand-authored grouping rectangles from a body into structured form."""
    from src.domain.diagrams.puml_alias import normalize_puml_alias  # noqa: PLC0415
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
