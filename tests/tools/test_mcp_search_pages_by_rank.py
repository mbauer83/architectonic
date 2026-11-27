"""`artifact_query_search_artifacts` answers one page of its ranking, and the cursor continues it.

The tool was bounded by a limit with no way past it: a reader who wanted the eleventh hit could not
ask for it. Walking the ranking one hit at a time must visit what one large page holds, in the same
order, each once — and a row names its hit without the machine-local path, which
`artifact_query_read_artifact` states for the one hit a reader opens.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from src.infrastructure.mcp import mcp_artifact_server
from tests.support.search_visibility_fixtures import QUERY, build_engagement_repo


def _search(root: Path, **arguments: Any) -> dict[str, Any]:
    tool = mcp_artifact_server.mcp_read._tool_manager._tools["artifact_query_search_artifacts"].fn  # noqa: SLF001
    return tool(QUERY, repo_root=str(root), repo_scope="engagement", **arguments)


def test_walking_the_ranking_one_hit_at_a_time_visits_what_one_page_holds(tmp_path: Path) -> None:
    root = build_engagement_repo(tmp_path)
    whole = [hit["artifact_id"] for hit in _search(root, limit=50)["items"]]

    walked: list[str] = []
    cursor: str | None = None
    for _ in range(len(whole) + 1):
        page = _search(root, limit=1, **({"cursor": cursor} if cursor else {}))
        walked.extend(hit["artifact_id"] for hit in page["items"])
        cursor = page["next_cursor"]
        if cursor is None:
            break

    assert len(whole) > 1
    assert walked == whole


def test_a_hit_carries_no_file_path(tmp_path: Path) -> None:
    root = build_engagement_repo(tmp_path)

    answer = _search(root, limit=50)

    assert answer["items"]
    assert "path" not in answer.get("every_row", {})
    assert all("path" not in hit for hit in answer["items"])
