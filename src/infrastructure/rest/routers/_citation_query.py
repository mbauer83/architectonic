"""The by-path filter a list route takes: `source_path` and `source_repository`, declared once.

What the two parameters mean, and the refusal of a path that is not a cited path, are stated here; the
reading itself is `src.domain.source_evidence.citation_query`, which the MCP listing asks as well.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, HTTPException, Query

from src.domain.source_evidence.citation_query import (
    CitationQuery,
    UnaskableCitationQuery,
    citation_query_asked,
)


def _citation_query(
    source_path: Annotated[str | None, Query(
        description="Only what cites this path in its source evidence: a file, a directory ending in '/', "
        "relative to the repository root. A cited directory covers every file under it; a directory asked "
        "for also matches what is cited under it.",
    )] = None,
    source_repository: Annotated[str | None, Query(
        description="With source_path: only citations of this repository. Addresses are compared without "
        "their scheme, login, '.git' suffix or trailing '/'. Absent, every cited repository is searched.",
    )] = None,
) -> CitationQuery | None:
    try:
        return citation_query_asked(source_path, source_repository)
    except UnaskableCitationQuery as exc:
        raise HTTPException(422, str(exc)) from None


#: A list route's by-path filter: None when no path was asked for.
CitationFilter = Annotated[CitationQuery | None, Depends(_citation_query)]
