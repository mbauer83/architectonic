import sys
import textwrap
from pathlib import Path
from typing import Any

from src.application.artifacts.query import ArtifactRepository
from src.application.artifacts.visibility import UNRESTRICTED
from src.application.modeling.proposal_standing import (
    StandingBearer,
    standing_reader,
    standing_subject,
)
from src.config.workspace_paths import resolve_workspace_repo_roots
from src.domain.baseline_standing import EnterpriseBaseline
from src.domain.ontology_representation.artifact_types import ConnectionRecord, DiagramRecord, EntityRecord
from src.infrastructure.app_bootstrap import process_runtime_catalogs
from src.infrastructure.artifact_index import as_elements, shared_artifact_index
from src.infrastructure.derived_neighbors import direct_neighbors
from src.infrastructure.search.provider import semantic_provider_for

USAGE = """\
Usage: python -m src.infrastructure.cli.artifact_query_cli <subcommand> [options]

Subcommands:
  stats     [--repo PATH]
      Print counts by domain and connection type.

  entities  [--repo PATH] [--domain DOMAIN] [--type TYPE] [--status STATUS]
      List entities matching the given filters.

  connections [--repo PATH] [--type TYPE] [--source ID] [--target ID]
      List connections matching the given filters.

  diagrams  [--repo PATH] [--type TYPE] [--status STATUS]
      List diagrams matching the given filters.

  get       [--repo PATH] ID
      Print full details for an entity, connection, or diagram.

  graph     [--repo PATH] [--hops N] [--type TYPE] ID
      Show connections and N-hop neighbors for an entity.

  search    [--repo PATH] [--limit N] [--domain DOMAIN] [--entities-only]
            [--connections] [--diagrams] QUERY...
      Keyword-score all records against QUERY.

Defaults:
  --repo    engagement repo from workspace config
  --limit   10
  --hops    1
"""


def repo_from_args(args: list[str]) -> tuple[Path, list[str]]:
    if "--repo" in args:
        idx = args.index("--repo")
        repo = Path(args[idx + 1])
        args = args[:idx] + args[idx + 2 :]
    else:
        roots = resolve_workspace_repo_roots(Path.cwd())
        if roots is None:
            raise SystemExit(
                "ERROR: --repo not provided and no workspace configuration found. "
                "Run arch-init or provide arch-workspace.yaml."
            )
        repo = roots[0]
    return repo, args


def flag(args: list[str], arg_name: str) -> tuple[str | None, list[str]]:
    if arg_name in args:
        idx = args.index(arg_name)
        value = args[idx + 1] if idx + 1 < len(args) else None
        return value, args[:idx] + args[idx + 2 :]
    return None, args


def bool_flag(args: list[str], arg_name: str) -> tuple[bool, list[str]]:
    if arg_name in args:
        return True, [arg for arg in args if arg != arg_name]
    return False, args


def _standing_line(registry: Any, record: StandingBearer) -> str | None:
    """How this artifact stands, as a line to print — or None when it is the plain baseline.

    **The CLI is a text render, not a typed payload**, so this is where it says so. The record's own
    `__str__` cannot: a record is parsed from one file, and whether a change is proposed against the
    enterprise artifact it references is a fact about the whole repository. Putting a repo-wide
    answer on a per-file record would make every record either carry a value nobody set or lie about
    one, so the standing is resolved where the repository is in scope and rendered here.

    Silent for an unproposed artifact, which is nearly all of them. A line saying "enterprise
    baseline" under every entity is noise that trains a reader to skip the place the real answer
    appears.
    """
    standing = standing_reader(registry)(standing_subject(record))
    return None if isinstance(standing, EnterpriseBaseline) else f"    {standing}"


def fmt_entity(rec: EntityRecord, *, verbose: bool = False) -> str:
    lines = [str(rec)]
    if verbose:
        if rec.content_text:
            lines.append(textwrap.indent(rec.content_text[:400], "    "))
        if rec.display_blocks:
            for lang, block in rec.display_blocks.items():
                lines.append(f"    [{lang}]: {block[:100].replace(chr(10), ' ')}")
    return "\n".join(lines)


def fmt_connection(rec: ConnectionRecord, *, verbose: bool = False) -> str:
    lines = [str(rec)]
    if verbose and rec.content_text:
        lines.append(textwrap.indent(rec.content_text[:300], "    "))
    return "\n".join(lines)


def fmt_diagram(rec: DiagramRecord) -> str:
    return str(rec)


def main(argv: list[str] | None = None) -> int:
    args = list(argv if argv is not None else sys.argv[1:])
    if not args or args[0] in ("-h", "--help"):
        print(USAGE)
        return 0

    subcommand = args[0]
    args = args[1:]
    repo, args = repo_from_args(args)
    if not repo.exists():
        print(f"Error: repository path does not exist: {repo}", file=sys.stderr)
        return 1

    catalogs = process_runtime_catalogs()
    index = as_elements(shared_artifact_index(repo))
    registry = ArtifactRepository(
        index,
        excluded_entity_types=catalogs.ontology.entity_types_with_class("internal"),
        semantic_provider=semantic_provider_for(index),
        scope=UNRESTRICTED,
    )
    dispatch = {
        "stats": _cmd_stats,
        "entities": _cmd_entities,
        "connections": _cmd_connections,
        "diagrams": _cmd_diagrams,
        "get": _cmd_get,
        "graph": _cmd_graph,
        "search": _cmd_search,
    }
    handler = dispatch.get(subcommand)
    if handler is None:
        print(f"Unknown subcommand: {subcommand}\n{USAGE}", file=sys.stderr)
        return 1
    return handler(registry, args)


def _cmd_stats(registry: Any, args: list[str]) -> int:
    del args
    stats = registry.stats()
    entities_by_domain = stats.get("entities_by_domain", {})
    connections_by_type = stats.get("connections_by_type", {})

    print(f"Repository: {registry.repo_root}")
    print(f"  Entities:    {stats['entities']}")
    print(f"  Connections: {stats['connections']}")
    print(f"  Diagrams:    {stats['diagrams']}")
    print("  Entities by domain:")
    for domain, count in sorted(_safe_items(entities_by_domain)):
        print(f"    {domain:20s} {count}")
    print("  Connections by type:")
    for conn_type, count in sorted(_safe_items(connections_by_type)):
        print(f"    {conn_type:20s} {count}")
    return 0


def _cmd_entities(registry: Any, args: list[str]) -> int:
    domain_val, args = flag(args, "--domain")
    type_val, args = flag(args, "--type")
    status_val, args = flag(args, "--status")
    verbose_flag, args = bool_flag(args, "--verbose")
    recs = registry.list_entities(
        artifact_type=type_val,
        domain=domain_val,
        status=status_val,
    )
    print(f"{len(recs)} entities")
    for rec in recs:
        print(fmt_entity(rec, verbose=verbose_flag))
    return 0


def _cmd_connections(registry: Any, args: list[str]) -> int:
    type_val, args = flag(args, "--type")
    src_val, args = flag(args, "--source")
    tgt_val, args = flag(args, "--target")
    verbose_flag, args = bool_flag(args, "--verbose")
    recs = registry.list_connections(
        conn_type=type_val,
        source=src_val,
        target=tgt_val,
    )
    print(f"{len(recs)} connections")
    for rec in recs:
        print(fmt_connection(rec, verbose=verbose_flag))
    return 0


def _cmd_diagrams(registry: Any, args: list[str]) -> int:
    type_val, args = flag(args, "--type")
    status_val, args = flag(args, "--status")
    _, args = bool_flag(args, "--verbose")
    recs = registry.list_diagrams(
        diagram_type=type_val,
        status=status_val,
    )
    print(f"{len(recs)} diagrams")
    for rec in recs:
        print(fmt_diagram(rec))
    return 0


def _cmd_get(registry: Any, args: list[str]) -> int:
    if not args:
        print("Usage: get ID", file=sys.stderr)
        return 1
    artifact_id = args[0]
    rec = registry.get_entity(artifact_id) or registry.get_connection(artifact_id) or registry.get_diagram(artifact_id)
    if rec is None:
        print(f"Not found: {artifact_id}")
        return 1
    if isinstance(rec, EntityRecord):
        print(fmt_entity(rec, verbose=True))
    elif isinstance(rec, ConnectionRecord):
        print(fmt_connection(rec, verbose=True))
    else:
        print(fmt_diagram(rec))
    if (standing := _standing_line(registry, rec)) is not None:
        print(standing)
    return 0


def _cmd_graph(registry: Any, args: list[str]) -> int:
    hops_str, args = flag(args, "--hops")
    type_val, args = flag(args, "--type")
    max_hops = int(hops_str) if hops_str else 1
    if not args:
        print("Usage: graph [--hops N] [--type TYPE] ID", file=sys.stderr)
        return 1
    entity_id = args[0]
    entity = registry.get_entity(entity_id)
    if entity is None:
        print(f"Entity not found: {entity_id}")
        return 1

    print(f"Graph for {entity_id}: {entity.name}")
    print()
    print("Direct connections:")
    _print_direct_connections(registry, entity_id=entity_id, conn_type=type_val)
    if max_hops > 1:
        _print_neighbors(registry, entity_id=entity_id, max_hops=max_hops, conn_type=type_val)
    return 0


def _print_direct_connections(registry: Any, *, entity_id: str, conn_type: str | None) -> None:
    conns = registry.find_connections_for(entity_id, conn_type=conn_type)
    if not conns:
        print("  (none)")
        return
    for conn in conns:
        print(_format_connection_edge(conn, entity_id=entity_id))


def _format_connection_edge(conn: ConnectionRecord, *, entity_id: str) -> str:
    direction = "OUT" if entity_id in conn.source_ids else "IN "
    other = ", ".join(conn.target_ids) if direction == "OUT" else ", ".join(conn.source_ids)
    return f"  [{direction}] {conn.conn_type:20s} → {other}"


def _print_neighbors(registry: Any, *, entity_id: str, max_hops: int, conn_type: str | None) -> None:
    neighbors = direct_neighbors(entity_id, max_hops=max_hops, conn_type=conn_type, graph=registry)
    for hop, nids in sorted(neighbors.items(), key=lambda x: int(x[0])):
        print(f"\nHop {hop} neighbors:")
        for nid in sorted(nids):
            n = registry.get_entity(nid)
            label = n.name if n else nid
            print(f"  {nid}: {label}")


def _cmd_search(registry: Any, args: list[str]) -> int:
    limit_str, args = flag(args, "--limit")
    domain_val, args = flag(args, "--domain")
    entities_only, args = bool_flag(args, "--entities-only")
    include_conns, args = bool_flag(args, "--connections")
    include_diags, args = bool_flag(args, "--diagrams")
    limit = int(limit_str) if limit_str else 10
    query = " ".join(args)
    if not query:
        print("Usage: search [options] QUERY...", file=sys.stderr)
        return 1

    result = registry.search(
        query,
        limit=limit,
        domains=[domain_val] if domain_val else None,
        include_connections=False if entities_only else (include_conns or not entities_only),
        include_diagrams=False if entities_only else (include_diags or not entities_only),
    )
    print(result)
    standing_of = standing_reader(registry)
    for hit in result.hits:
        standing = standing_of(standing_subject(hit.record))
        if not isinstance(standing, EnterpriseBaseline):
            print(f"    {hit.record.artifact_id}: {standing}")
    return 0


def _safe_items(value: object) -> list[tuple[str, int]]:
    if isinstance(value, dict):
        out: list[tuple[str, int]] = []
        for key, count in value.items():
            out.append((str(key), int(count)))
        return out
    return []
