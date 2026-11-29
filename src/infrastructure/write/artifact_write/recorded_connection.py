"""Which recorded connection a caller named: in which endpoint's file it is written down, which of the
sections there it is, and what is said when it is not there — or is not the caller's to read."""

from collections.abc import Mapping
from pathlib import Path

from src.application.verification.artifact_verifier import ArtifactRegistry
from src.domain.artifact_id import stable_id
from src.infrastructure.write.artifact_write.single_write import is_unreadable_to_the_writer

from .connection import _resolve_outgoing_path


def not_found(connection_type: str, target_entity: str, outgoing_path: Path) -> ValueError:
    return ValueError(f"Connection '{connection_type} -> {target_entity}' not found in {outgoing_path.name}")


def refuse_a_relation_its_writer_cannot_read(
    repo_root: Path, connection_type: str, target_entity: str, outgoing_path: Path,
) -> None:
    """A relation to an entity the writer cannot read is one the writer cannot read, though it is
    written down beside an entity of their own. It is not found, in the words of one that is not there.

    The source needs no such check: it is looked up in the registry the operation was given, which reads
    as the writer reads.
    """
    if is_unreadable_to_the_writer(repo_root, "entity", target_entity):
        raise not_found(connection_type, target_entity, outgoing_path)


def is_the_connection(conn: Mapping[str, object], connection_type: str, target_entity: str) -> bool:
    """Whether a recorded connection is the one a caller named.

    The type must match exactly; the target matches on its stable id, so an address that omits the
    slug — or carries a stale one after a rename — still names the same artifact. Written once
    because it was written four times in this module, and a predicate spelled four ways is how one
    of the spellings ends up meaning something slightly different.
    """
    return (
        conn["connection_type"] == connection_type
        and stable_id(str(conn["target_entity"])) == stable_id(target_entity)
    )


def _records_it(path: Path, connection_type: str, target_entity: str) -> bool:
    if not path.exists():
        return False
    from .parse_existing import parse_outgoing_file  # noqa: PLC0415

    return any(
        is_the_connection(c, connection_type, target_entity)
        for c in parse_outgoing_file(path).connections
    )


def endpoint_that_records_it(
    registry: ArtifactRegistry, source_entity: str, target_entity: str, connection_type: str
) -> tuple[str, str, Path]:
    """Which endpoint's file actually holds this connection, and the endpoints in that order.

    A symmetric relationship has no direction — the ontology says so, the index buckets it as
    `symmetric` under *both* endpoints, and creation admits it from either side. It is still written
    down once, in one endpoint's `.outgoing.md`, so naming it from the other end found nothing and
    reported it missing. An author deleting `B —— A` was told no such connection existed while it sat
    in A's file, and the only way through was to know which end had happened to record it.

    Directed relationships are untouched: `A -> B` and `B -> A` are different connections, and
    looking for one under the other would delete the wrong thing.
    """
    named = _resolve_outgoing_path(registry, source_entity)
    if _records_it(named, connection_type, target_entity):
        return source_entity, target_entity, named

    from src.infrastructure.app_bootstrap import process_runtime_catalogs  # noqa: PLC0415

    if not process_runtime_catalogs().connections.is_symmetric(connection_type):
        return source_entity, target_entity, named

    try:
        other = _resolve_outgoing_path(registry, target_entity)
    except ValueError:
        # The other end is not there to have recorded it — or is not the caller's to read. Either way the
        # connection is not found beside the end that was named, and that is what is said.
        return source_entity, target_entity, named
    if _records_it(other, connection_type, source_entity):
        return target_entity, source_entity, other
    return source_entity, target_entity, named
