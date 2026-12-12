from typing import Literal

from mcp.server.mcpserver import MCPServer  # type: ignore[import-not-found]

from src.application.modeling.enterprise_reference import through_proxy
from src.application.modeling.stored_relationship_standing import RELATIONSHIP_STANDING, stored_standing
from src.application.response_shaping import hoisted_page_body
from src.domain.ontology_representation.artifact_types import ConnectionRecord
from src.domain.paging import DEFAULT_LIMIT, MAX_LIMIT, SortKey, page_after
from src.infrastructure.app_bootstrap import process_runtime_catalogs
from src.infrastructure.derived_neighbors import DerivationLimitError, derive_neighbors, direct_neighbors
from src.infrastructure.mcp import execution_failure as failures
from src.infrastructure.mcp.artifact_mcp.context import (
    RepoScope,
    expand_artifact_id,
    repo_cached,
    resolve_repo_roots,
    roots_key,
)
from src.infrastructure.mcp.artifact_mcp.record_projection import project_artifact_record
from src.infrastructure.mcp.read_tool_responses import page_size
from src.infrastructure.mcp.tool_annotations import READ_ONLY

#: What a row is looked up by: never hoisted into `every_row`.
_IDENTITY = frozenset({"artifact_id"})


def _by_id(connection: ConnectionRecord) -> SortKey:
    return (connection.artifact_id,)


def _allowed_bindings_for(diagram_type: str | None):  # type: ignore[return]
    """Return AllowedBindingsSpec for diagram_type, or None if not found / empty."""
    if not diagram_type:
        return None
    mod = process_runtime_catalogs().diagram_types.find_diagram_type(diagram_type)
    if mod is None:
        return None
    guidance = mod.write_guidance()
    ab = guidance.allowed_bindings
    return ab if (ab is not None and not ab.is_empty()) else None


def register_query_graph_tools(mcp: MCPServer) -> None:
    @mcp.tool(
        name="artifact_query_find_connections_for",
        title="Artifact Query: Find Connections",
        description=(
            "Find connection records that touch a given entity_id, one page at a time, by artifact_id. "
            "direction: any|outbound|inbound; optionally filter by conn_type. "
            "Results include source_name and target_name alongside source/target artifact_ids. "
            f"limit per answer (default {DEFAULT_LIMIT}, at most {MAX_LIMIT}); total counts every "
            "connection, and next_cursor, when not null, is passed back as cursor for the next page. "
            "A field every row on the page has alike (the source of an outbound list, say) is stated "
            "once in every_row instead of on each row. "
            "relationship_standing says whether the ontology holds the relationship directly ('direct') or "
            "derives it from a chain of direct ones ('derived'); a relation it classifies as neither has none. "
            "fields: optional list of keys to project — e.g. "
            "['source','target','source_name','target_name','conn_type'] for fast dedup checks."
            "\n\nAccepts both full (PREFIX@epoch.random.slug) and short (PREFIX@epoch.random) form."
            "\n\nRepo selection: repo_scope defaults to both (engagement + enterprise)."
        ),
        annotations=READ_ONLY,
        structured_output=True,
    )
    def artifact_query_find_connections_for(
        entity_id: str,
        *,
        direction: Literal["any", "outbound", "inbound"] = "any",
        conn_type: str | None = None,
        fields: list[str] | None = None,
        repo_root: str | None = None,
        repo_scope: RepoScope = "both",
        limit: int | None = None,
        cursor: str | None = None,
    ) -> dict[str, object]:
        roots = resolve_repo_roots(
            repo_scope=repo_scope,
            repo_root=repo_root,
            repo_preset=None,
            enterprise_root=None,
        )
        key = roots_key(roots)
        repo = repo_cached(key)
        entity_id = expand_artifact_id(repo, entity_id)

        conns = repo.find_connections_for(
            entity_id,
            direction=direction,
            conn_type=conn_type,
        )
        page = page_after(
            sorted(conns, key=_by_id), key=_by_id,
            limit=page_size("artifact_query_find_connections_for", limit), cursor=cursor,
        )

        standing_of = process_runtime_catalogs().connections.relationship_standing
        out: list[dict[str, object]] = []
        for c in page.items:
            d = repo.read_artifact(c.artifact_id, mode="summary")
            if d is not None:
                # A row names the connection; the machine-local file is the detail read's to state.
                d.pop("path", None)
                # Both ends as REST shows them: an end at a promoted element's proxy is the enterprise
                # element it stands for, so no caller is handed the proxy's id.
                source, _ = through_proxy(c.source, repo)
                target, _ = through_proxy(c.target, repo)
                d["source"], d["target"] = source, target
                src_summary = repo.summarize_artifact(source)
                tgt_summary = repo.summarize_artifact(target)
                if src_summary is not None:
                    d["source_name"] = src_summary.name
                if tgt_summary is not None:
                    d["target_name"] = tgt_summary.name
                if (standing := stored_standing(standing_of, repo, c.source, c.target, c.conn_type)) is not None:
                    d[RELATIONSHIP_STANDING] = standing
                out.append(project_artifact_record(d, fields))
        # A field the caller named stays on the row: it asked for it there.
        return hoisted_page_body(page, out, keep=_IDENTITY | frozenset(fields or ()))

    @mcp.tool(
        name="artifact_query_find_neighbors",
        title="Artifact Query: Find Neighbors",
        description=(
            "Graph traversal: return direct or derived neighbors within max_hops. "
            "Optionally restrict by conn_type. "
            "Pass diagram_type to receive binding_guidance for each neighbor — lists admissible "
            "diagram entity types, default and admissible correspondence kinds — so results can be "
            "used directly as binding proposals without a separate propose-bindings call."
            "\n\nAccepts both full (PREFIX@epoch.random.slug) and short (PREFIX@epoch.random) form."
            "\n\nRepo selection: repo_scope defaults to both (engagement + enterprise)."
        ),
        annotations=READ_ONLY,
        structured_output=True,
    )
    def artifact_query_find_neighbors(
        entity_id: str,
        *,
        max_hops: int = 1,
        conn_type: str | None = None,
        traversal: Literal["direct", "derived"] = "direct",
        include_potential: bool = False,
        diagram_type: str | None = None,
        repo_root: str | None = None,
        repo_scope: RepoScope = "both",
    ) -> dict[str, object]:
        from src.application.derivation.binding_proposals import entity_binding_guidance  # noqa: PLC0415

        roots = resolve_repo_roots(
            repo_scope=repo_scope,
            repo_root=repo_root,
            repo_preset=None,
            enterprise_root=None,
        )
        key = roots_key(roots)
        repo = repo_cached(key)
        entity_id = expand_artifact_id(repo, entity_id)

        if traversal == "direct":
            normalized: dict[str, object] = dict(
                direct_neighbors(entity_id, max_hops=max_hops, conn_type=conn_type, graph=repo))
        else:
            try:
                derived = derive_neighbors(
                    entity_id,
                    max_hops=max_hops,
                    include_potential=include_potential,
                    read_access=repo,
                    registries=process_runtime_catalogs().module_catalog,
                )
            except DerivationLimitError as exc:
                return failures.traversal_budget_exceeded(str(exc), path="max_hops")
            normalized = {"derived": derived}

        ab = _allowed_bindings_for(diagram_type)
        result: dict[str, object] = {
            "repo_scope": repo_scope,
            # Named as its neighbours are: a traversal started at a proxy is the promoted element's.
            "entity_id": through_proxy(entity_id, repo)[0],
            "max_hops": max_hops,
            "traversal": traversal,
            "neighbors": normalized,
        }
        if ab is not None:
            result["diagram_type"] = diagram_type
            guidance: dict[str, list[dict[str, object]]] = {}
            for hop_eids in normalized.values():
                for item in hop_eids if isinstance(hop_eids, list) else []:
                    eid = item["entity_id"] if isinstance(item, dict) else item
                    if not isinstance(eid, str):
                        continue
                    if eid in guidance:
                        continue
                    summary = repo.summarize_artifact(eid)
                    etype = summary.artifact_type if summary is not None else ""
                    candidates = entity_binding_guidance(etype, ab)
                    if candidates:
                        guidance[eid] = candidates
            result["binding_guidance"] = guidance
        return result
