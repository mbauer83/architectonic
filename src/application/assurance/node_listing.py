"""The assurance store's nodes and edges as a reader may see them, one page at a time.

Both transports list the same collections, and each used to assemble its own: REST filtered by
binding status and analysis and hid edges to withheld nodes, MCP did neither, and neither paged. One
use case now answers both, so a filter, an exposure rule or a cursor means the same on each.

**Filter, then expose, then page.** The cursor walks the population the reader may see; a page cut
before the exposure filter would come back short, and a total counted before it would publish how
many records are withheld.

**The order is total.** Nodes run by the requested column and then by node id, in the requested
direction; edges by edge id. A cursor over an order with ties skips the tied rows
(`src.domain.paging`).
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from src.application.assurance.element_identity import AS_GIVEN, ElementIdentity, nodes_referencing
from src.application.assurance.engagement_assignment import records_no_engagement
from src.application.assurance.exposure import AssuranceExposurePolicy, Visible
from src.application.assurance.node_sorting import SortOrder, resolve_node_sort
from src.application.assurance.ports import ConfidentialAssuranceStore
from src.domain.paging import Direction, Page, PageRequest, SortKey, page_after

Record = dict[str, object]

_DIRECTIONS: dict[SortOrder, Direction] = {"asc": "ascending", "desc": "descending"}


@dataclass(frozen=True)
class NodeFilter:
    """Which nodes a listing is about. Every field narrows; none set is the whole visible store."""

    node_type: str | None = None
    status: str | None = None
    concern_class: str | None = None
    tlp: str | None = None
    binding_status: str | None = None
    analysis_id: str | None = None
    #: Only nodes that record no engagement: made before items recorded one, and given to an
    #: engagement by a system administrator (`assign_unassigned`).
    unassigned: bool = False
    #: Only nodes that hold a reference to this architecture artifact (`nodes_referencing`): what the
    #: store says about one element, wherever it was analysed.
    arch_artifact_id: str | None = None


@dataclass(frozen=True)
class EdgeFilter:
    """Which edges a listing is about."""

    source_id: str | None = None
    target_id: str | None = None
    conn_type: str | None = None
    #: Only edges with both ends in this set of nodes: what a picture of those nodes draws. An edge
    #: between two of them is incident to neither of the nodes a caller happened to ask about, so no
    #: per-node question ever names it. Ids the store does not hold match nothing.
    among: frozenset[str] | None = None


@dataclass(frozen=True)
class NodeListing:
    page: Page[Record]


@dataclass(frozen=True)
class EdgeListing:
    page: Page[Record]
    #: The visible nodes by id, so a transport can name an edge's endpoints without a second read.
    visible_nodes: dict[str, Record]


def _node_key(column: str) -> Callable[[Record], SortKey]:
    def key(node: Record) -> SortKey:
        return (str(node.get(column) or ""), str(node.get("node_id", "")))

    return key


def list_visible_nodes(
    store: ConfidentialAssuranceStore,
    policy: AssuranceExposurePolicy,
    narrowed_by: NodeFilter,
    *,
    sort: str | None,
    order: str | None,
    page: PageRequest,
    read_identity: Callable[[], ElementIdentity] = lambda: AS_GIVEN,
) -> NodeListing:
    """One page of the nodes `narrowed_by` selects that the reader may see, in the requested order.

    `read_identity` says which element an architecture id names. It is read only for a listing about
    one artifact, because it is a pass over the model that no other listing needs.
    """
    column, sort_order = resolve_node_sort(sort, order)
    referencing = None if narrowed_by.arch_artifact_id is None else nodes_referencing(
        narrowed_by.arch_artifact_id, store.list_arch_refs(), read_identity(),
    )
    matched = [
        node for node in store.list_nodes(
            node_type=narrowed_by.node_type, status=narrowed_by.status,
            concern_class=narrowed_by.concern_class, tlp=narrowed_by.tlp,
            analysis_id=narrowed_by.analysis_id,
        )
        if narrowed_by.binding_status is None or str(node.get("binding_status") or "") == narrowed_by.binding_status
        if not narrowed_by.unassigned or records_no_engagement(node)
        if referencing is None or str(node.get("node_id", "")) in referencing
    ]
    visible, _held_back = policy.filter_nodes(matched)
    key = _node_key(column)
    ordered = sorted(visible, key=key, reverse=sort_order == "desc")
    return NodeListing(
        page=page_after(ordered, key=key, limit=page.limit, cursor=page.cursor, direction=_DIRECTIONS[sort_order]),
    )


def _edge_key(edge: Record) -> SortKey:
    return (str(edge.get("edge_id", "")),)


def list_visible_edges(
    store: ConfidentialAssuranceStore,
    policy: AssuranceExposurePolicy,
    narrowed_by: EdgeFilter,
    *,
    page: PageRequest,
) -> EdgeListing:
    """One page of the edges `narrowed_by` selects whose both ends the reader may see, by edge id.

    An edge to a withheld node would disclose that node through the shape of the graph, so it is
    not in the collection at all — not in the page, and not in the total.
    """
    visible_nodes, _ = policy.filter_nodes(store.list_nodes())
    by_id = {str(node["node_id"]): node for node in visible_nodes}
    edges = policy.filter_edges(
        store.list_edges(
            source_id=narrowed_by.source_id, target_id=narrowed_by.target_id, conn_type=narrowed_by.conn_type,
        ),
        frozenset(by_id),
    )
    if narrowed_by.among is not None:
        within = narrowed_by.among
        edges = [edge for edge in edges if str(edge["source_id"]) in within and str(edge["target_id"]) in within]
    return EdgeListing(
        page=page_after(sorted(edges, key=_edge_key), key=_edge_key, limit=page.limit, cursor=page.cursor),
        visible_nodes=by_id,
    )


#: What a node row of a listing names: identity, kind, standing and the discriminators a list is
#: compared on. Its content and attributes are what `assurance_read_node` describes; a listing that
#: carried them was a whole store's text in one answer.
NODE_ROW_FIELDS = (
    "node_id", "node_type", "name", "status", "tlp", "analysis_id", "binding_status",
    "concern_class", "disposition", "uca_type", "failure_type", "mode", "node_role", "updated_at",
)
#: What an edge row names. Its attributes are stated only where it has some.
EDGE_ROW_FIELDS = ("edge_id", "source_id", "target_id", "conn_type")


def node_row(node: Record) -> Record:
    """A node as a listing row names it."""
    return {field: node[field] for field in NODE_ROW_FIELDS if field in node}


def edge_row(edge: Record) -> Record:
    """An edge as a listing row names it: its attributes only where it has any."""
    row = {field: edge[field] for field in EDGE_ROW_FIELDS if field in edge}
    attributes = str(edge.get("attributes_json") or "{}")
    return row if attributes.strip() in ("", "{}") else {**row, "attributes_json": attributes}


#: How many records one batched read names at most. A wizard needing more reads in batches of this:
#: the answer is an `item` — what was asked for — and a bound on the ids is what keeps it one.
RECORDS_PER_READ = 50


@dataclass(frozen=True)
class NodeRecords:
    """The whole records of the nodes asked for that the reader may see, in the order asked."""

    records: list[Record]
    #: Asked for and not answered: absent and above the ceiling alike, as a direct read says 404 to both.
    not_found: list[str]


def visible_records(
    store: ConfidentialAssuranceStore, policy: AssuranceExposurePolicy, node_ids: list[str],
) -> NodeRecords:
    """Each named node's whole record — its attributes and text as well as what a row names.

    A listing row names a node; a reader that needs what describes several nodes at once (the GRC
    wizard reads each risk's treatment out of its attributes) asks for them here by id, in one
    request, rather than reading each node or widening every row of the listing.
    """
    records: list[Record] = []
    not_found: list[str] = []
    for node_id in dict.fromkeys(node_ids):
        outcome = policy.apply_node(store.get_node(node_id))
        match outcome:
            case Visible(value=record):
                records.append(record)
            case _:
                not_found.append(node_id)
    return NodeRecords(records, not_found)
