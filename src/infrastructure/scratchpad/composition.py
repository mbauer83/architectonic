"""The scratchpad service and its served shape, composed once for both surfaces.

REST and MCP each built the service and each called `to_response`, with the same three arguments
spelled twice. A fourth — where a note's attribute schema comes from — would have been a third
thing for one of them to forget, and a surface that forgot it would serve notes with nothing to
say about their attributes while the other refused a lift over them. So both ask here.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from src.application.scratchpad.response import to_response
from src.application.scratchpad.service import ScratchpadService
from src.domain.scratchpad import Scratchpad
from src.infrastructure.scratchpad.bulk_write_lift import BulkWriteLiftWriter
from src.infrastructure.scratchpad.yaml_repository import YamlScratchpadRepository
from src.infrastructure.verification.attribute_schema_source import repository_attribute_schema


def scratchpad_service(repo_root: Path) -> ScratchpadService:
    from src.infrastructure.app_bootstrap import get_module_registry  # noqa: PLC0415

    return ScratchpadService(
        YamlScratchpadRepository(repo_root),
        get_module_registry(),
        BulkWriteLiftWriter(repo_root),
        attribute_schema=repository_attribute_schema(repo_root),
    )


def served(scratchpad: Scratchpad, *, group: str, repo_root: Path) -> dict[str, Any]:
    """The scratchpad as a read serves it, judged against this repository's vocabulary."""
    from src.infrastructure.app_bootstrap import get_module_registry  # noqa: PLC0415

    return to_response(
        scratchpad,
        group=group,
        registry=get_module_registry(),
        attribute_schema=repository_attribute_schema(repo_root),
    )
