"""A candidate read over MCP a page at a time, put together as the one record REST answers.

`candidate_read` answers the record's header and a page of its operations; a test that compares the
two surfaces, or hands the operation list back as an undo does, wants the pages as one record.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from src.infrastructure.mcp.artifact_mcp import candidate_tools

_PAGE_KEYS = frozenset({"items", "next_cursor", "total"})


def whole_record(pages: Sequence[dict[str, Any]]) -> dict[str, Any]:
    """The read `pages` are the pages of: the record with every operation under `changes`."""
    first = pages[0]
    operations = [operation for page in pages for operation in page["items"]]
    record = {**first["record"], "changes": {**first["record"]["changes"], "operations": operations}}
    return {**{key: value for key, value in first.items() if key not in _PAGE_KEYS}, "record": record}


def read_whole_candidate(artifact_id: str, repo_root: str) -> dict[str, Any]:
    """Every page of `candidate_read`, as one record."""
    pages = [candidate_tools.candidate_read(artifact_id, repo_root=repo_root)]
    while (cursor := pages[-1]["next_cursor"]) is not None:
        pages.append(candidate_tools.candidate_read(artifact_id, repo_root=repo_root, cursor=cursor))
    return whole_record(pages)
