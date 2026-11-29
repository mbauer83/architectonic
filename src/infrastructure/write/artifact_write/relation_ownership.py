"""Which relation files a writer changes by right of a relation's *other* end.

A relation is stored beside one of its ends, in that entity's relations file, in that entity's group. A
write that adds, changes or removes one changes that file — which, held to the writer's scope by where
it is, would make a relation between two groups the business of one of them, decided by which end the
relation happened to be written from.

The ontology says whose a relation is (`ownership`): the `source` end's, for a relation one end states
about another, or `either` end's, for one that says the same of both. So a relations file a writer may
not write by its place is theirs to change all the same where *every relation the write changes in it*
is of a type given to either end, and the writer may write that relation's other end.

Decided on what the write changes, read from the file before and after — never on what the request
named: a write that touches an association and, in the same file, a relation that is the storing end's
alone, is not admitted.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from pathlib import Path

from src.application.artifacts.visibility import VisibilityScope
from src.application.repo_path_helpers import group_fn
from src.infrastructure.write.artifact_write.parse_existing import parse_outgoing_file

OUTGOING_SUFFIX = ".outgoing.md"


def _relations(path: Path) -> dict[tuple[str, str], dict[str, object]]:
    """The relations a file states, by type and other end; none for a file that is not there."""
    if not path.is_file():
        return {}
    return {
        (str(stated["connection_type"]), str(stated["target_entity"])): stated
        for stated in parse_outgoing_file(path).connections
    }


def changed_relations(before: Path, after: Path) -> set[tuple[str, str]]:
    """The relations — type and other end — that differ between two states of a relations file."""
    was, now = _relations(before), _relations(after)
    return {key for key in was.keys() | now.keys() if was.get(key) != now.get(key)}


def is_a_relations_file(path: Path) -> bool:
    """Whether `path` is a file relations are written down in — one whose writer is decided by which of
    its relations a write changes, and not by where it lies."""
    return path.name.endswith(OUTGOING_SUFFIX)


def relation_files_owned_from_the_other_end(
    files: Iterable[Path],
    *,
    live_root: Path,
    staged_root: Path,
    tier: str,
    scope: VisibilityScope,
    is_either_ends: Callable[[str], bool],
    file_of_entity: Callable[[str], Path | None],
) -> set[Path]:
    """Those of `files` — staged relations files a write changed — that the writer changes by right of
    the other end of every relation the write changes in them.

    `file_of_entity` answers where an entity is stored in the live repository, or None for one that is
    not this repository's own; an other end that is not, gives no right.
    """
    owned: set[Path] = set()
    for staged in files:
        if not is_a_relations_file(staged):
            continue
        changed = changed_relations(live_root / staged.relative_to(staged_root), staged)
        if changed and all(
            is_either_ends(conn_type) and _writes_the_end(scope, tier, live_root, file_of_entity(other_end))
            for conn_type, other_end in changed
        ):
            owned.add(staged)
    return owned


def _writes_the_end(scope: VisibilityScope, tier: str, live_root: Path, stored_at: Path | None) -> bool:
    return stored_at is not None and scope.admits(tier, "connection", group_fn(stored_at, live_root))
