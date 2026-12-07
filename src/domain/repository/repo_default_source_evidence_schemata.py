"""The shared attribute fragment for source evidence, and the element kinds it is declared on.

One fragment, merged into the base attribute schema (`attributes.<kind>.schema.json`) of every kind
that corresponds to source: the active structure and behaviour kinds of every layer and of the common
domain, and the two passive kinds that are files or contracts, `data-object` and `artifact`. Not the
motivation or strategy kinds: a requirement or a goal has no source file, and the tests that verify a
requirement already reach it through requirement markers.

The kinds are listed rather than computed from the ontology's element classes, because the shipped
schemata are data a repository receives as files; `tests/domain/test_source_evidence_schemata.py`
holds the list equal to what the classes say.
"""

from __future__ import annotations

from collections.abc import Mapping

from src.domain.ontology_representation.format_rules import accepted_forms_phrase
from src.domain.source_evidence.block import (
    FULL_COMMIT_HASH_PATTERN,
    SOURCE_PATHS,
    SOURCE_REPOSITORY,
    SOURCE_REVISION,
)

#: The ArchiMate kinds that carry the block: every active structure and behaviour kind outside the
#: strategy and motivation domains, then `data-object` and `artifact`.
SOURCE_EVIDENCE_ENTITY_TYPES: tuple[str, ...] = (
    # common domain
    "role", "collaboration", "path", "service", "process", "function", "event",
    # business
    "business-actor", "business-interface",
    # application
    "application-component", "application-interface", "data-object",
    # technology
    "technology-node", "device", "system-software", "technology-interface", "communication-network",
    "equipment", "facility", "distribution-network", "artifact",
    # implementation and migration
    "work-package",
)

#: Derived from the `uri` rule itself, not written out beside it, so this cannot come to disagree
#: with what the checker admits — which is exactly what it did.
SOURCE_REPOSITORY_DESCRIPTION = (
    f"Where the code lives. Enforced as a uri: the value must be {accepted_forms_phrase('uri')}."
)
_SOURCE_REVISION_DESCRIPTION = (
    "The commit the source paths were read at, as its full 40-character hash. A tag or a branch moves, "
    "so neither pins anything. Needs Source Repository."
)
_SOURCE_PATHS_DESCRIPTION = (
    "Paths relative to the repository root: a file, a directory ending in '/', or a file with a line "
    "range (path#L10-L42), which needs Source Revision. No globs: a directory covers everything under "
    "it. Needs Source Repository."
)


def source_repository_property() -> dict:
    """The `Source Repository` declaration, which the `service` specialization also states."""
    return {"type": "string", "format": "uri", "description": SOURCE_REPOSITORY_DESCRIPTION}


def source_evidence_properties() -> dict[str, dict]:
    """The block's three declarations, in the order an author reads them."""
    return {
        SOURCE_REPOSITORY: source_repository_property(),
        SOURCE_REVISION: {
            "type": "string", "pattern": FULL_COMMIT_HASH_PATTERN, "description": _SOURCE_REVISION_DESCRIPTION,
        },
        SOURCE_PATHS: {"type": "array", "items": {"type": "string"}, "description": _SOURCE_PATHS_DESCRIPTION},
    }


def _title_of(type_slug: str) -> str:
    return " ".join(word.capitalize() for word in type_slug.split("-"))


def _fragment_only_schema(type_slug: str) -> dict:
    title = _title_of(type_slug)
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": f"attributes.{type_slug}.schema.json",
        "title": f"{title} Attribute Schema",
        "description": f"Attribute schema for Properties table in {title} entities.",
        "type": "object",
        "required": [],
        "properties": {},
        "additionalProperties": True,
    }


def with_source_evidence(schemata: Mapping[str, dict]) -> dict[str, dict]:
    """*schemata* with the fragment merged into the base schema of every kind that carries it.

    A kind whose base schema is in *schemata* keeps what it declares, and the fragment follows it; a
    kind without one is given a base schema holding the fragment alone.
    """
    merged = dict(schemata)
    for type_slug in SOURCE_EVIDENCE_ENTITY_TYPES:
        key = f"attributes.{type_slug}.schema.json"
        base = merged.get(key) or _fragment_only_schema(type_slug)
        merged[key] = {**base, "properties": {**base["properties"], **source_evidence_properties()}}
    return merged
