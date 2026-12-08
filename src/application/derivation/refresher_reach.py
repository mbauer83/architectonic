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

from collections.abc import Collection, Iterable
from typing import Protocol

from src.application.derivation.refresh import DerivationDiff, SelectionDelta
from src.domain.ontology_representation.artifact_types import ConnectionRecord, EntityRecord
from src.domain.relationships.path_key import connections_named
from src.domain.viewpoints.view_derivations import selected_ids


class FindsModelElements(Protocol):
    def get_entity(self, artifact_id: str) -> EntityRecord | None: ...
    def get_connection(self, artifact_id: str) -> ConnectionRecord | None: ...


class ReachesBeyondTheRefresher(ValueError):
    """The derivation reaches content its refresher may not read."""


class NamesNothingTheWriterReads(ValueError):
    """A diff applied by hand adds to a selection what its writer does not find in the model."""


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


def refuse_what_the_writer_does_not_read(delta: SelectionDelta, *, seen: FindsModelElements) -> None:
    """Refused where *delta* adds to a selection an entity or connection that *seen*, the writer's reading,
    does not find: one hidden from them and one that is not stored are refused in the same words, so the
    refusal does not say which. A refreshed diff adds only what the model holds; this is the diff written
    or edited by hand."""
    entities = (*delta.add_included_entity_ids, *delta.add_excluded_entity_ids)
    connections = (*delta.add_included_connection_ids, *delta.add_excluded_connection_ids)
    unread = [one for one in entities if seen.get_entity(one) is None] + [
        one for one in connections if seen.get_connection(one) is None
    ]
    if unread:
        raise NamesNothingTheWriterReads(
            f"The diff adds {', '.join(unread)}, which is not in the model as you may read it. Apply the diff a "
            "refresh answered (mode refresh-derivation), trimmed if you wish."
        )


def refuse_a_derivation_naming_what_the_writer_does_not_read(
    view_derivations: Iterable[object] | None, *, seen: FindsModelElements, already: Collection[str] = (),
) -> None:
    """Refused where a whole `view_derivations` value, written by hand, selects or sets aside an entity or
    connection — a witness path's among them — that *seen*, the writer's reading, does not find, unless the
    diagram *already* recorded it: an id it holds stays writable after its element is gone. Hidden and not
    stored are refused in the same words, as a diff applied by hand is (`refuse_what_the_writer_does_not_read`).
    """
    named = selected_ids({"view_derivations": list(view_derivations or ())}) - frozenset(already)
    unread = sorted(one for one in named if seen.get_entity(one) is None and seen.get_connection(one) is None)
    if unread:
        raise NamesNothingTheWriterReads(
            f"The derivation names {', '.join(unread)}, which is not in the model as you may read it. Select "
            "what a refresh answers (mode refresh-derivation)."
        )
