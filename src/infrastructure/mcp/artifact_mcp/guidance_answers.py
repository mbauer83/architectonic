"""Authoring guidance as an agent is answered it: a pair in a few lines, and a schema stated once.

The guidance for a pair of types carried, under every connection type the pair permits and every
specialization of one, the metadata schema it authors against — the same block each time, since most
relationship types share one — and each type's creation guidance beside. Three to six thousand tokens,
of which the answer to "what may run between these two" is three lines; fifteen pairs were not
affordable to check, so they went unchecked.

* `stated_once` moves each distinct `metadata_schema` block into one table, `metadata_schemata`, and
  leaves `metadata_schema_key` where the block stood.
* `pair_alone` is the pair answered at `detail='summary'`: `pair_guidance` with its derivation, each
  derived relationship without its routes — `check` answers those — and no per-type guidance.

REST answers the guidance whole and typed: an editor reads each type's schema where it stands.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

_SCHEMA = "metadata_schema"
_TABLE = "metadata_schemata"


class CheckedRelationship(BaseModel):
    """One relationship to check, by its types."""

    model_config = ConfigDict(extra="forbid")

    source_type: str = Field(min_length=1, description="The entity type it runs from.")
    connection_type: str = Field(min_length=1, description="The connection type, e.g. archimate-serving.")
    target_type: str = Field(min_length=1, description="The entity type it runs to.")


def pair_alone(guidance: Mapping[str, Any]) -> dict[str, Any]:
    """The pair of *guidance* by itself; an answer that is no pair's (a refused question) as it is."""
    pair = guidance.get("pair_guidance")
    if not isinstance(pair, Mapping) or "error" in pair:
        return dict(guidance)
    derivation = pair.get("derivation")
    if not isinstance(derivation, Mapping):
        return {"pair_guidance": dict(pair)}
    derived = [
        {key: value for key, value in one.items() if key != "routes"} for one in derivation.get("derived", ())
    ]
    return {"pair_guidance": {**pair, "derivation": {**derivation, "derived": derived}}}


def stated_once(guidance: Mapping[str, Any]) -> dict[str, Any]:
    """*guidance* with each distinct metadata schema of its connection types in one table, named by key."""
    entries = guidance.get("connection_types")
    if not isinstance(entries, list):
        return dict(guidance)
    keys: dict[str, str] = {}
    table: dict[str, Any] = {}

    def keyed(entry: Mapping[str, Any]) -> dict[str, Any]:
        if _SCHEMA not in entry:
            return dict(entry)
        said = json.dumps(entry[_SCHEMA], sort_keys=True, default=str)
        key = keys.setdefault(said, f"S{len(keys) + 1}")
        table[key] = entry[_SCHEMA]
        return {**{name: value for name, value in entry.items() if name != _SCHEMA}, f"{_SCHEMA}_key": key}

    slimmed = [
        {**keyed(entry), "specializations": [keyed(one) for one in entry.get("specializations", ())]}
        for entry in entries
    ]
    return {**guidance, "connection_types": slimmed, **({_TABLE: table} if table else {})}
