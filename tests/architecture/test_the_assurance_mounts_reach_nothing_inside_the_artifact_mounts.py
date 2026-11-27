"""The assurance MCP mounts import nothing from the artifact mounts' package.

What all four mounts share lives in `src/infrastructure/mcp/` beside them: the registration point
(`operation_server`), the safety presets (`tool_annotations`), the location confinement and the
`tools/call` handler (`call_tool_normalizer`). The handler used to live under `artifact_mcp/`, so the
assurance server reached into the other surface's package for the one choke point every answer
passes, which is where the response budget is about to be measured. A shared piece found inside one
surface is a layering inversion waiting for its first surface-specific edit.
"""

from __future__ import annotations

import ast
from pathlib import Path

from tests.support.source_paths import REPO_ROOT, SRC

_ARTIFACT_PACKAGE = "src.infrastructure.mcp.artifact_mcp"
_ASSURANCE_SOURCES = (
    SRC / "infrastructure" / "mcp" / "mcp_assurance_server.py",
    *sorted((SRC / "infrastructure" / "mcp" / "assurance_mcp").rglob("*.py")),
)


def _imports_of_the_artifact_package(path: Path) -> list[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    named = [
        alias.name for node in ast.walk(tree) if isinstance(node, ast.Import) for alias in node.names
    ] + [node.module or "" for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)]
    return sorted(module for module in named if module.startswith(_ARTIFACT_PACKAGE))


def test_no_assurance_mount_module_imports_the_artifact_package() -> None:
    offenders = {
        str(path.relative_to(REPO_ROOT)): found
        for path in _ASSURANCE_SOURCES
        if (found := _imports_of_the_artifact_package(path))
    }

    assert offenders == {}, (
        "move what both surfaces need to src/infrastructure/mcp/ rather than reaching into "
        f"artifact_mcp/: {offenders}"
    )


def test_the_shared_call_handler_is_beside_the_mounts() -> None:
    from src.infrastructure.mcp import call_tool_normalizer, mcp_artifact_server, mcp_assurance_server

    assert mcp_artifact_server.install_call_tool_normalizer is call_tool_normalizer.install_call_tool_normalizer
    assert mcp_assurance_server.install_call_tool_normalizer is call_tool_normalizer.install_call_tool_normalizer
