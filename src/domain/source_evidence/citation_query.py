"""Which elements cite a path: the question the by-path read asks of a source-evidence block.

A query names a path in the cited-path syntax and, optionally, a repository. A block answers it when
one of its `Source Paths` covers the path — a directory covers every file under it, a file (with or
without a range) covers itself — and, where a repository is named, when its `Source Repository` names
the same one (`repository_address`). A query for a directory is also answered by a block citing
anything under that directory. Without a repository the query is answered in every repository the
model cites.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from src.domain.source_evidence.block import SOURCE_REPOSITORY, stated_paths
from src.domain.source_evidence.cited_path import CitedPath, UnreadableCitation, covers, read_cited_path
from src.domain.source_evidence.repository_address import same_repository


class UnaskableCitationQuery(ValueError):
    """The by-path filter was asked in a form that names no query."""


class UnreadableQueryPath(UnaskableCitationQuery):
    """The path a query names is not a cited path."""

    def __init__(self, refusal: UnreadableCitation) -> None:
        super().__init__(f"source_path {refusal.text!r} is not a cited path: {refusal.reason}")
        self.refusal = refusal


@dataclass(frozen=True)
class CitationQuery:
    """A path in a repository, and optionally the repository, that an element's citation may cover."""

    path: CitedPath
    repository: str | None = None

    @classmethod
    def of(cls, path: str, repository: str | None = None) -> CitationQuery:
        """The query for *path*, read as a cited path; `UnreadableQueryPath` when it is not one."""
        reading = read_cited_path(path)
        if isinstance(reading, UnreadableCitation):
            raise UnreadableQueryPath(reading)
        named = (repository or "").strip()
        return cls(reading, named or None)

    def _answered_by(self, cited: CitedPath) -> bool:
        if self.path.is_directory:
            under = f"{self.path.path}/"
            return cited.path == self.path.path or cited.path.startswith(under) or covers(cited, under)
        return covers(cited, self.path.path)

    def matches(self, values: Mapping[str, object]) -> bool:
        """Whether the source-evidence block in *values* answers this query."""
        repository = values.get(SOURCE_REPOSITORY)
        if not isinstance(repository, str) or not repository.strip():
            return False
        if self.repository is not None and not same_repository(repository, self.repository):
            return False
        readings = (read_cited_path(text) for text in stated_paths(values))
        return any(isinstance(cited, CitedPath) and self._answered_by(cited) for cited in readings)


def citation_query_asked(path: str | None, repository: str | None) -> CitationQuery | None:
    """The query a listing's `source_path` and `source_repository` ask, or None when no path is named.

    A repository without a path names nothing to look for and is refused, as is a path that is not a
    cited path; both refusals are `UnaskableCitationQuery`, which every surface answers as a bad request.
    """
    if not path:
        if repository:
            raise UnaskableCitationQuery("source_repository narrows source_path; name the path as well")
        return None
    return CitationQuery.of(path, repository)
