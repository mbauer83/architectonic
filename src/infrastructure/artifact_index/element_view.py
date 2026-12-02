"""The combined repository as a reader of the model reads it: a promoted element is one element, by its original id.

Promotion moves an element to the enterprise repository under its original id and leaves its engagement a
`global-artifact-reference` — a proxy with an id of its own — at which the engagement's own relations to the
element then start or end. The combined view (`CombinedArtifactView`) answers each store by the id it is asked,
so a read of the element by its original id, which every surface now hands out, missed every relation the
engagement holds at the proxy: its connections, its neighbours, and whatever is derived from them.

This view is where both stores meet for a *reader*. An element asked for by its original id — or by its
proxy's, which names the same element — is read with the relations held at each of its proxies, and every end
of what that answers that is a proxy is presented as the element it stands for. A read asked by an explicit set
of ids (a diagram's members, the graph's nodes) keeps the caller's spelling: a proxy the caller named is
answered as itself, so an engagement diagram that draws the proxy keeps its relations; an element the caller
named by its original id is answered with its proxies' relations, under that id.

Read-only, and only for readers. The write path, the verifier and the delete preflight read the combined view
itself (`ArtifactRegistry` over `combined_artifact_index`): they rewrite files by the ends a relation is stored
with — an owned connection's id is rebuilt from its ends — so they must see them as stored.

Which records are proxies, and for what, is read by its one owner, `modeling.enterprise_reference`, once per
query from one listing of the engagement's references — never by a lookup per id.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import replace
from typing import Literal

from src.application.artifacts.neighbour_walk import element_adjacency, neighbours_by_distance
from src.application.document_links import DocumentEntityReference
from src.application.modeling.enterprise_reference import proxied_targets, through_proxy
from src.application.ports import ReadableArtifactStore
from src.application.read_models import (
    EntityContextConnection,
    EntityContextConnections,
    EntityContextReadModel,
)
from src.domain.artifact_id import canonical_entity_key
from src.domain.ontology_representation.artifact_types import ConnectionRecord, EntityRecord

from .combined_index import CombinedArtifactView

_EntityIds = list[str] | set[str] | frozenset[str]


class ElementView(CombinedArtifactView):
    """`CombinedArtifactView`, reading a promoted element as one element (see the module docstring)."""

    # -- what stands for what ----------------------------------------------------------------------

    def _proxies(self) -> dict[str, str]:
        """Each proxy the engagement holds, by its id, to the element it stands for."""
        return proxied_targets(self._engagement)

    @staticmethod
    def _standing_for(element_id: str, proxies: Mapping[str, str]) -> list[str]:
        """The proxies standing for `element_id`, in either id form."""
        key = canonical_entity_key(element_id)
        return sorted(proxy for proxy, element in proxies.items() if canonical_entity_key(element) == key)

    @staticmethod
    def _widened(entity_ids: Iterable[str], proxies: Mapping[str, str]) -> tuple[list[str], dict[str, str]]:
        """An explicit set of ids with, for each element named by its original id, the proxies standing for it
        that the set does not name itself — and how the caller spelled the element each such proxy stands for."""
        asked = list(dict.fromkeys(entity_ids))
        named = set(asked)
        spelled: dict[str, str] = {}
        for entity_id in asked:
            for proxy in ElementView._standing_for(entity_id, proxies):
                if proxy not in named:
                    spelled.setdefault(proxy, entity_id)
        return [*asked, *spelled], spelled

    # -- one element -------------------------------------------------------------------------------

    def find_connections_for(
        self,
        entity_id: str,
        *,
        direction: Literal["any", "outbound", "inbound"] = "any",
        conn_type: str | None = None,
    ) -> list[ConnectionRecord]:
        proxies = self._proxies()
        if not proxies:
            return super().find_connections_for(entity_id, direction=direction, conn_type=conn_type)
        element = through_proxy(entity_id, self)[0]
        found = {
            record.artifact_id: record
            for record in super().find_connections_for(element, direction=direction, conn_type=conn_type)
        }
        for proxy in self._standing_for(element, proxies):
            for record in self._engagement.find_connections_for(proxy, direction=direction, conn_type=conn_type):
                found.setdefault(record.artifact_id, record)
        return [_ends_as(found[key], proxies) for key in sorted(found)]

    def find_neighbors(
        self,
        entity_id: str,
        *,
        max_hops: int = 1,
        conn_type: str | None = None,
    ) -> dict[str, set[str]]:
        """The element's neighbourhood across both tiers, walked over every relation with each proxy end named as
        the element it stands for: a step from an element reaches what is related to it in either tier, held at
        it or at a proxy, so a walk passes through an intermediate promoted element into the other tier and
        never names a proxy. One listing of the relations per walk, as `ScopedRelations` walks its own."""
        proxies = self._proxies()
        if not proxies:
            return super().find_neighbors(entity_id, max_hops=max_hops, conn_type=conn_type)
        edges = element_adjacency(self.list_connections(conn_type=conn_type), proxies, None)
        return neighbours_by_distance(through_proxy(entity_id, self)[0], max_hops, lambda at: edges.get(at, ()))

    def connection_counts_for(self, entity_id: str) -> tuple[int, int, int]:
        proxies = self._proxies()
        element = through_proxy(entity_id, self)[0] if proxies else entity_id
        counts = [super().connection_counts_for(element)]
        counts += [self._engagement.connection_counts_for(proxy) for proxy in self._standing_for(element, proxies)]
        return (sum(c[0] for c in counts), sum(c[1] for c in counts), sum(c[2] for c in counts))

    def read_entity_context(self, artifact_id: str) -> EntityContextReadModel | None:
        context = super().read_entity_context(artifact_id)
        proxies = self._proxies()
        if context is None or not proxies:
            return context
        element = str(context["entity"].get("artifact_id") or artifact_id)
        held = [
            found for proxy in self._standing_for(element, proxies)
            if (found := self._engagement.read_entity_context(proxy)) is not None
        ]
        every = (context, *held)
        merged: EntityContextConnections = {
            "outbound": _merged_rows([one["connections"]["outbound"] for one in every], proxies),
            "inbound": _merged_rows([one["connections"]["inbound"] for one in every], proxies),
            "symmetric": _merged_rows([one["connections"]["symmetric"] for one in every], proxies),
        }
        return {
            **context,
            "connections": merged,
            "counts": {
                "conn_in": len(merged["inbound"]), "conn_out": len(merged["outbound"]),
                "conn_sym": len(merged["symmetric"]),
            },
            "generation": sum(one["generation"] for one in every),
            "etag": ":".join(one["etag"] for one in every),
        }

    def document_links_to_entity(self, entity: EntityRecord) -> list[DocumentEntityReference]:
        """The links to the element `entity` is — itself or a proxy for it — and to each of its proxies: a link to a
        proxy's file is a link to the element, as a relation held at the proxy is the element's relation."""
        proxies = self._proxies()
        if not proxies:
            return super().document_links_to_entity(entity)
        element = through_proxy(entity.artifact_id, self)[0]
        identities = [element, *self._standing_for(element, proxies)]
        records = {entity.artifact_id: entity} | {
            found.artifact_id: found for identity in identities if (found := self.get_entity(identity)) is not None
        }
        held_at = super().document_links_to_entity
        rows = (row for record in records.values() for row in held_at(record))
        return sorted(dict.fromkeys(rows), key=lambda row: (row.document_id, row.start))

    # -- an explicit set of ids --------------------------------------------------------------------

    def candidate_connections_for_entities(self, entity_ids: list[str]) -> list[EntityContextConnection]:
        proxies = self._proxies()
        if not proxies:
            return super().candidate_connections_for_entities(entity_ids)
        widened, spelled = self._widened(entity_ids, proxies)
        rows = {row["artifact_id"]: row for row in super().candidate_connections_for_entities(widened)}
        return [_row_as(rows[key], spelled) for key in sorted(rows)]

    def list_connections_by_types_for_entities(
        self, types: frozenset[str], entity_ids: _EntityIds,
    ) -> list[ConnectionRecord]:
        proxies = self._proxies()
        if not proxies:
            return super().list_connections_by_types_for_entities(types, entity_ids)
        widened, spelled = self._widened(entity_ids, proxies)
        found = {
            record.artifact_id: record
            for record in super().list_connections_by_types_for_entities(types, widened)
        }
        return [_ends_as(found[key], spelled) for key in sorted(found)]

    def connection_counts_for_entities(self, entity_ids: _EntityIds) -> dict[str, tuple[int, int, int]]:
        proxies = self._proxies()
        if not proxies:
            return super().connection_counts_for_entities(entity_ids)
        widened, spelled = self._widened(entity_ids, proxies)
        found = super().connection_counts_for_entities(widened)
        counts = {entity_id: found[entity_id] for entity_id in entity_ids if entity_id in found}
        for proxy, element in spelled.items():
            if proxy in found:
                inc, sym, out = counts.get(element, (0, 0, 0))
                p_inc, p_sym, p_out = found[proxy]
                counts[element] = (inc + p_inc, sym + p_sym, out + p_out)
        return counts


def as_elements(store: ReadableArtifactStore) -> ReadableArtifactStore:
    """`store` as a reader of the model reads it: an `ElementView` over a combined view's two indexes, and a
    single repository as it is — with one tier there is no promoted element to read as one."""
    return ElementView(*store.halves) if isinstance(store, CombinedArtifactView) else store


def _ends_as(record: ConnectionRecord, names: Mapping[str, str]) -> ConnectionRecord:
    """`record` with each end that `names` renames renamed; the record itself where neither is."""
    source, target = names.get(record.source, record.source), names.get(record.target, record.target)
    if source == record.source and target == record.target:
        return record
    return replace(record, source=source, target=target)


def _merged_rows(
    groups: list[list[EntityContextConnection]], names: Mapping[str, str],
) -> list[EntityContextConnection]:
    """One direction's rows from the element's context and its proxies', once each, ends renamed by `names`."""
    rows: dict[str, EntityContextConnection] = {}
    for group in groups:
        for row in group:
            rows.setdefault(row["artifact_id"], _row_as(row, names))
    return [rows[key] for key in sorted(rows)]


def _row_as(row: EntityContextConnection, names: Mapping[str, str]) -> EntityContextConnection:
    """A context row with each end that `names` renames renamed, as `_ends_as` does for a record."""
    source, target = names.get(row["source"], row["source"]), names.get(row["target"], row["target"])
    other = names.get(row["other_entity_id"], row["other_entity_id"])
    if (source, target, other) == (row["source"], row["target"], row["other_entity_id"]):
        return row
    return {**row, "source": source, "target": target, "other_entity_id": other}


__all__ = ["ElementView", "as_elements"]
