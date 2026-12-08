"""Pure helpers for :func:`entity_edit.edit_entity`.

Holds the partial-update sentinel, the merged-field value object, and the
rename-impact counter — all free of write side effects so they stay easy to test
and reason about.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from src.application.repo_path_helpers import all_model_roots
from src.domain.modules.module_types import EntityTypeName
from src.domain.ontology_representation.display_block import relabelled_display_block
from src.domain.ontology_representation.specialization_values import (
    applied_specialization_slugs,
)
from src.domain.verification_advice import (
    ACCEPTED_ADVICE_KEY,
    AcceptedAdvice,
    accepted_advice_from_frontmatter,
    checked_acknowledgements,
)

from .boundary import normalize_specializations
from .coerce import as_optional_str, as_optional_str_dict, as_optional_str_list, as_optional_typed_dict
from .parse_existing import ParsedEntity

# Sentinel to distinguish "not provided" from explicit None. Re-exported by
# entity_edit so existing callers keep importing it from there.
_UNSET = object()


def _fm_specializations(value: object) -> tuple[str, ...]:
    """The current applied set from a frontmatter ``specialization`` value — the read mirror of
    what the writer serialises, and the same reader every other consumer uses."""
    return applied_specialization_slugs(value)


def _merge_specializations(current: object, specializations: object) -> tuple[str, ...]:
    """The post-edit applied set. An explicit ``specializations`` REPLACES the current set;
    ``_UNSET`` keeps it, and ``[]`` clears it."""
    if specializations is not _UNSET:
        # Any sequence, not just `list`. This read `isinstance(specializations, list) else []`, so a
        # *tuple* — an ordinary way to pass an ordered set, and what every caller in the tests uses —
        # silently cleared the specializations instead of setting them. The identical bug sat in
        # `connection_edit._as_list`; both now use the one reader that knows the value's shapes.
        return normalize_specializations(applied_specialization_slugs(specializations))
    return _fm_specializations(current)


def merge_accepted_advice(current: object, accepted_advice: object) -> tuple[AcceptedAdvice, ...]:
    """The post-edit acknowledgements. Given, they REPLACE the stored set — checked, so a warning or
    an error code is refused rather than kept; ``_UNSET`` keeps what is stored, and ``[]`` clears it."""
    if accepted_advice is _UNSET or accepted_advice is None:
        return accepted_advice_from_frontmatter(current)
    return checked_acknowledgements(accepted_advice)


@dataclass(frozen=True)
class MergedFields:
    """An entity's editable fields after merging partial updates with current values."""

    name: str
    version: str
    status: str
    keywords: list[str] | None
    specializations: tuple[str, ...]
    summary: str | None
    properties: dict[str, Any] | None
    attribute_types: dict[str, str] | None
    notes: str | None
    accepted_advice: tuple[AcceptedAdvice, ...] = ()


def patch_map(
    existing: Mapping[str, object] | None,
    incoming: object,
) -> dict[str, object] | None:
    """Apply an incoming attribute map over what the entity already declares.

    A patch, not a replacement. The tool contract is "pass only what changes", and honouring that at
    the top level while replacing wholesale one level down is the trap it reads as being protected
    from: setting one attribute silently dropped every other, and a caller had to read the entity
    first and resend values it had no intention of touching.

    A key mapped to `None` removes that attribute, which is the only way a patch can express deletion
    — and is why removal has to be asked for explicitly rather than implied by absence.
    """
    if incoming is None or not isinstance(incoming, dict):
        return dict(existing) if existing else None
    merged = {str(key): value for key, value in (existing or {}).items()}
    for key, value in incoming.items():
        if value is None:
            merged.pop(str(key), None)
        else:
            merged[str(key)] = value
    return merged or None


def merge_fields(
    parsed: ParsedEntity,
    *,
    name: str | None,
    version: str | None,
    status: str | None,
    keywords: object,
    specializations: object = _UNSET,
    summary: object,
    properties: object,
    attribute_types: object,
    notes: object,
    accepted_advice: object = _UNSET,
) -> MergedFields:
    """Merge provided fields over the parsed entity; ``_UNSET``/``None`` keep current values.

    `properties` and `attribute_types` are patched key by key rather than replaced, so a caller
    setting one attribute does not have to resend the others to keep them. Mapping a key to
    `None` removes it.
    """
    fm = parsed.frontmatter
    return MergedFields(
        name=name if name is not None else str(fm.get("name", "")),
        version=version if version is not None else str(fm.get("version", "0.1.0")),
        status=status if status is not None else str(fm.get("status", "draft")),
        keywords=as_optional_str_list(keywords if keywords is not _UNSET else fm.get("keywords")),
        specializations=_merge_specializations(fm.get("specialization"), specializations),
        summary=as_optional_str(summary) if summary is not _UNSET else parsed.summary,
        properties=(
            patch_map(parsed.properties, as_optional_typed_dict(properties))
            if properties is not _UNSET
            else (parsed.properties or None)
        ),
        attribute_types=(
            as_optional_str_dict(patch_map(
                as_optional_str_dict(fm.get("attribute-types")), attribute_types,
            ))
            if attribute_types is not _UNSET
            else as_optional_str_dict(fm.get("attribute-types"))
        ),
        notes=as_optional_str(notes) if notes is not _UNSET else parsed.notes,
        accepted_advice=merge_accepted_advice(fm.get(ACCEPTED_ADVICE_KEY), accepted_advice),
    )


def count_rename_referrers(repo_root: Path, artifact_id: str, own_outgoing: Path) -> int:
    """Count outgoing files a rename would rewrite: the entity's own file plus any referrers."""
    impacted = 1 if own_outgoing.exists() else 0
    for model_root in all_model_roots(repo_root):
        for outgoing_path in model_root.rglob("*.outgoing.md"):
            if outgoing_path == own_outgoing:
                continue
            try:
                if artifact_id in outgoing_path.read_text(encoding="utf-8"):
                    impacted += 1
            except OSError:
                continue
    return impacted


@dataclass(frozen=True, slots=True)
class EditSubject:
    """What an edit is about: the entity's own id and type, read from the file rather than the call.

    The address a caller reached the file by is not the file's identity. `find_file_by_id` accepts the
    short form (`PREFIX@epoch.random`) as well as the full one, and writing the short form back
    produced an `artifact-id` with no slug — which fails its own id pattern, so an edit verified false
    and refused for an entity that was fine. The frontmatter is the authority for its own id.
    """

    artifact_id: str
    artifact_type: str


def subject_of(parsed: ParsedEntity, *, addressed_as: str) -> EditSubject:
    """Canonicalise the edit's subject and refuse a type the ontology does not declare.

    Shared by both authorities. An entity's identity and type do not depend on which repository it
    lives in, and while this was written twice the enterprise copy silently drifted: it could not
    change `attribute_types` or `specializations` because its own copy of the merge call had them
    wired to "keep whatever is there", which reads as a refusal and was never decided as one.
    """
    from src.infrastructure.app_bootstrap import get_module_registry  # noqa: PLC0415

    frontmatter = parsed.frontmatter
    artifact_type = str(frontmatter.get("artifact-type", ""))
    get_module_registry().get_entity_type(EntityTypeName(artifact_type))
    return EditSubject(
        artifact_id=str(frontmatter.get("artifact-id", "")) or addressed_as,
        artifact_type=artifact_type,
    )


def render_entity(
    *,
    parsed: ParsedEntity,
    merged: MergedFields,
    artifact_type: str,
    effective_artifact_id: str,
    name_changed: bool,
    repo_root: Path,
) -> str:
    """Format the entity markdown, relabelling the display block when the name changed.

    `effective_artifact_id` is a parameter rather than a flag about relocation: an engagement edit may
    rename or move the entity and passes the id that implies, and an admin edit passes the one it
    already has. Neither authority needs to know what the other does.
    """
    from src.application.modeling.artifact_write import format_entity_markdown  # noqa: PLC0415

    from .boundary import modification_stamp  # noqa: PLC0415

    display_content = parsed.display_content
    if name_changed and display_content:
        display_content = relabelled_display_block(display_content, merged.name)
    return format_entity_markdown(
        artifact_id=effective_artifact_id,
        artifact_type=artifact_type,
        name=merged.name,
        version=merged.version,
        status=merged.status,
        last_updated=modification_stamp(),
        keywords=merged.keywords,
        specializations=merged.specializations,
        summary=merged.summary,
        properties=merged.properties,
        attribute_types=merged.attribute_types,
        accepted_advice=merged.accepted_advice,
        notes=merged.notes,
        display_section_id=parsed.display_section_id,
        display_content=display_content,
    )
