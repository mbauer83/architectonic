"""How a REST deletion answers: no content when it has nothing to say, its result when it has.

A committed deletion that leaves nothing behind says nothing (204). A dry run reports its plan, and a
committed deletion that carries warnings — the assurance references it leaves pointing at an element
that no longer exists, the documents that still name it — reports its result, which is the same shape
the dry run answered (200). Answering such a deletion with 204 discarded the one statement its caller
needed after the act, which the dry run had made before it.
"""

from __future__ import annotations

from typing import Any

from fastapi import Response, status

from src.infrastructure.rest.routers import state as s

#: What a deletion's 200 answer is, for the operation's documented responses.
DELETION_WITH_RESULT = (
    "Dry-run plan, nothing deleted; or a committed deletion's result when it carries warnings, such as the "
    "assurance references it leaves pointing at an element that no longer exists"
)


def deletion_answer(result: Any, response: Response, *, dry_run: bool) -> dict[str, Any] | None:
    """The body of a deletion's answer, setting its status: 200 with the result, or 204 with none."""
    if dry_run or result.warnings:
        response.status_code = status.HTTP_200_OK
        return s.write_result_to_dict(result)
    response.status_code = status.HTTP_204_NO_CONTENT
    return None

