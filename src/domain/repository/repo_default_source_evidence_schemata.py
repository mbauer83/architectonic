"""The shared attribute fragment for source evidence, and the element kinds it is declared on.

One fragment, merged into the base attribute schema (`attributes.<kind>.schema.json`) of every kind
that corresponds to source: the active structure and behaviour kinds of every layer and of the common
domain, and the two passive kinds that are files or contracts, `data-object` and `artifact`. Not the
motivation or strategy kinds: a requirement or a goal has no source file, and the tests that verify a
requirement already reach it through requirement markers. The same fragment is merged into the
metadata schema (`connection-metadata.<type>.schema.json`) of every ArchiMate relationship, because a
relation can be implemented somewhere as an element can.

The same kinds carry `Lifecycle State`: where the thing an element describes is in its life, distinct
from the record's own `status`. The vocabulary is the one the `service`, `module` and `endpoint`
profiles have shipped since they were written; those profiles keep their own declaration of it.

The kinds are listed rather than computed from the ontology's element classes, because the shipped
schemata are data a repository receives as files; `tests/domain/test_source_evidence_schemata.py`
holds the list equal to what the classes say.
"""

from __future__ import annotations

from collections.abc import Mapping
from copy import deepcopy

from src.domain.ontology_representation.format_rules import accepted_forms_phrase
from src.domain.source_evidence.block import (
    FULL_COMMIT_HASH_PATTERN,
    SOURCE_PATHS,
    SOURCE_PATHS_TYPE,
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

#: The connection types whose metadata block carries the same three keys: every ArchiMate relationship.
SOURCE_EVIDENCE_CONNECTION_TYPES: tuple[str, ...] = (
    "archimate-composition", "archimate-aggregation", "archimate-assignment", "archimate-realization",
    "archimate-serving", "archimate-access", "archimate-influence", "archimate-association",
    "archimate-specialization", "archimate-flow", "archimate-triggering",
)

#: Where the described thing is in its life — distinct from a business object instance's own
#: "Lifecycle States" list, which tracks an information item's states.
LIFECYCLE_STATE_ENUM = ["Planned", "In Development", "Active", "Deprecated", "Retired"]
LIFECYCLE_STATE = "Lifecycle State"
_LIFECYCLE_STATE_DESCRIPTION = (
    "Where the thing this element describes is in its life: Planned, In Development, Active, Deprecated "
    "or Retired. Distinct from the record's status, which says whether its description is settled."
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
        SOURCE_PATHS: {**deepcopy(SOURCE_PATHS_TYPE), "description": _SOURCE_PATHS_DESCRIPTION},
    }


def lifecycle_state_property() -> dict:
    """The `Lifecycle State` declaration the element kinds of the fragment carry."""
    return {"type": "string", "enum": LIFECYCLE_STATE_ENUM, "description": _LIFECYCLE_STATE_DESCRIPTION}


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


def _connection_fragment_only_schema(connection_type: str) -> dict:
    title = _title_of(connection_type.removeprefix("archimate-"))
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": f"connection-metadata.{connection_type}.schema.json",
        "title": f"{title} Relationship Properties",
        "description": f"Properties of an ArchiMate {title.lower()} relationship, stated in its metadata block.",
        "type": "object",
        "required": [],
        "properties": {},
        "additionalProperties": True,
    }


def _merged(
    schemata: Mapping[str, dict], keyed: Mapping[str, dict], fragment: Mapping[str, dict],
) -> dict[str, dict]:
    """*schemata* with *fragment* merged into each schema of *keyed*: the one *schemata* holds under that
    key, which keeps what it declares, or else the fragment-only schema *keyed* gives."""
    merged = dict(schemata)
    for key, fragment_only in keyed.items():
        base = merged.get(key) or fragment_only
        merged[key] = {**base, "properties": {**base["properties"], **fragment}}
    return merged


def with_source_evidence(schemata: Mapping[str, dict]) -> dict[str, dict]:
    """*schemata* with the fragment, and `Lifecycle State`, merged into the base schema of every kind
    that carries them.

    A kind whose base schema is in *schemata* keeps what it declares, and the fragment follows it; a
    kind without one is given a base schema holding the fragment alone.
    """
    return _merged(schemata, {
        f"attributes.{type_slug}.schema.json": _fragment_only_schema(type_slug)
        for type_slug in SOURCE_EVIDENCE_ENTITY_TYPES
    }, {**source_evidence_properties(), LIFECYCLE_STATE: lifecycle_state_property()})


def with_connection_source_evidence(schemata: Mapping[str, dict]) -> dict[str, dict]:
    """*schemata* with the fragment merged into the metadata schema of every connection type that carries
    it, as `with_source_evidence` does for element kinds."""
    return _merged(schemata, {
        f"connection-metadata.{connection_type}.schema.json": _connection_fragment_only_schema(connection_type)
        for connection_type in SOURCE_EVIDENCE_CONNECTION_TYPES
    }, source_evidence_properties())


#: Every attribute the fragment merge declares, on an element kind or a relationship: what a format step
#: adds to a repository's copy of a schema that predates it.
FRAGMENT_ATTRIBUTES: frozenset[str] = frozenset({*source_evidence_properties(), LIFECYCLE_STATE})


def fragment_schema_files() -> frozenset[str]:
    """The schema file names the fragment merge writes into: each kind's base schema and each
    relationship's metadata schema."""
    return frozenset({
        *(f"attributes.{type_slug}.schema.json" for type_slug in SOURCE_EVIDENCE_ENTITY_TYPES),
        *(f"connection-metadata.{connection_type}.schema.json" for connection_type in SOURCE_EVIDENCE_CONNECTION_TYPES),
    })
