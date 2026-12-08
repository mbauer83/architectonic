"""Whom a refreshed derivation is answered to.

A view derivation's selection is stored in its diagram and read by everyone who reads the diagram, so it is
not one reader's view of the model: it is evaluated over the whole repository, whoever asks for the refresh.
Were it evaluated in the refresher's scope, a refresher who could not see part of the model would store less
than one who could, and the next refresh would offer the rest as new.

The refresh is still answered to one principal. Where they read everything it reaches, it is answered whole;
otherwise it is refused, and not narrowed: a narrowed diff, applied, would store the refresher's view as the
diagram's. The refusal names nothing it reaches and counts none of it. The stored set itself is read
through the diagram, which a reader who cannot see all it records does not see (`scoped_store`).
"""

from __future__ import annotations

from typing import Protocol

from src.application.derivation.refresh import DerivationDiff
from src.domain.ontology_representation.artifact_types import ConnectionRecord, EntityRecord
from src.domain.relationships.path_key import connections_named


class FindsModelElements(Protocol):
    def get_entity(self, artifact_id: str) -> EntityRecord | None: ...
    def get_connection(self, artifact_id: str) -> ConnectionRecord | None: ...


class ReachesBeyondTheRefresher(ValueError):
    """The derivation reaches content its refresher may not read."""


_REFUSAL = (
    "This derivation reaches content outside what you may read. What it selects is stored in the diagram "
    "for every reader, so it is refreshed by someone who may read all of it."
)


def answered_to(diff: DerivationDiff, *, whole: FindsModelElements, seen: FindsModelElements) -> DerivationDiff:
    """*diff*, computed over *whole*, where every element it names is one *seen* finds; refused otherwise.

    An element *whole* does not find either is gone from the model, which hides nothing.
    """
    paths = (*diff.new_paths, *diff.gone_paths, *diff.drifted_paths, *diff.broken_paths,
             *diff.no_longer_derives_paths)
    entities = (*diff.new_entity_ids, *diff.gone_entity_ids)
    connections = (
        *diff.new_connection_ids, *diff.gone_connection_ids,
        *(one for path in paths for one in connections_named(path)),
    )
    hidden = any(whole.get_entity(one) is not None and seen.get_entity(one) is None for one in entities) or any(
        whole.get_connection(one) is not None and seen.get_connection(one) is None for one in connections
    )
    if hidden:
        raise ReachesBeyondTheRefresher(_REFUSAL)
    return diff
