"""A diagram's whole arrangement, read back from the pages `artifact_query_diagram_layout` answers.

For a test that arranges a diagram and needs every key of it: the read is a page, and a test that took
the first page for the whole would pass until its diagram grew past one.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from src.infrastructure.mcp.artifact_mcp.layout_page import STORED_ONLY
from src.infrastructure.mcp.artifact_mcp.layout_tools import artifact_query_diagram_layout

_LISTED = {"element": "elements", "box": "boxes", "relation": "relations"}


def whole_arrangement(pages: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """The pages of one walk put together: the rows by part without their `part`, the stored layout
    merged section by section, and what every page states of the diagram."""
    whole: dict[str, Any] = {
        key: value for key, value in pages[0].items() if key not in {"items", "next_cursor", "total", "layout"}
    }
    whole.update({listed: [] for listed in _LISTED.values()})
    for page in pages:
        for row in page["items"]:
            if row["part"] != STORED_ONLY:
                whole[_LISTED[row["part"]]].append({key: value for key, value in row.items() if key != "part"})
        for section, entries in page.get("layout", {}).items():
            if isinstance(entries, Mapping):
                whole.setdefault("layout", {}).setdefault(section, {}).update(entries)
            else:
                whole.setdefault("layout", {})[section] = entries
    return whole


def read_whole_layout(artifact_id: str, repo_root: str) -> dict[str, Any]:
    """Every page of a stored diagram's layout read, followed to the last, as one arrangement."""
    pages = [artifact_query_diagram_layout(artifact_id, repo_root=repo_root)]
    while pages[-1]["next_cursor"] is not None:
        following = str(pages[-1]["next_cursor"])
        pages.append(artifact_query_diagram_layout(artifact_id, repo_root=repo_root, cursor=following))
    return whole_arrangement(pages)
