#!/usr/bin/env python3
"""Generate the MCP tool reference tables and the skills table in the documentation."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from src.infrastructure.docs.mcp_docs import (
    collect_tools,
    generate_documents,
    render_arch_read_table,
    render_arch_write_table,
    render_assurance_read_table,
    render_assurance_write_table,
    unknown_readme_mentions,
    write_documents,
)
from src.infrastructure.docs.skills_docs import collect_skills, render_skills_table
from src.infrastructure.mcp.mcp_artifact_server import mcp_read, mcp_write
from src.infrastructure.mcp.mcp_assurance_server import mcp_assurance_read, mcp_assurance_write
from src.infrastructure.skills.catalog import stale_shared_copies, write_shared_copies


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="fail if generated MCP docs are stale")
    parser.add_argument("--repo-root", type=Path, default=Path.cwd(), help="repository root")
    args = parser.parse_args()

    repo_root = args.repo_root.resolve()
    skills_root = repo_root / "skills"
    if not args.check:
        # The skills table counts each skill's files, so the copies are written before it is rendered.
        write_shared_copies(skills_root)
    arch_read = collect_tools(mcp_read)
    arch_write = collect_tools(mcp_write)
    assurance_read = collect_tools(mcp_assurance_read)
    assurance_write = collect_tools(mcp_assurance_write)

    regions = {
        "arch-read": render_arch_read_table(arch_read),
        "arch-write": render_arch_write_table(arch_write),
        "assurance-read": render_assurance_read_table(assurance_read),
        "assurance-write": render_assurance_write_table(assurance_write),
        "skills": render_skills_table(collect_skills(skills_root)),
    }
    documents = generate_documents(repo_root, regions)

    known_tools = {
        tool.name
        for group in (arch_read, arch_write, assurance_read, assurance_write)
        for tool in group
    }
    unknown = unknown_readme_mentions(repo_root, known_tools)
    if unknown:
        print(f"WARNING: README mentions unknown MCP tool(s): {', '.join(sorted(unknown))}", file=sys.stderr)

    stale = [document for document in documents if document.changed]
    stale_copies = stale_shared_copies(skills_root)
    if args.check:
        for document in stale:
            print(document.diff(), end="")
        for path in stale_copies:
            print(f"stale copy of a shared skill file: {path.relative_to(repo_root)}")
        return 1 if stale or stale_copies else 0

    write_documents(documents)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
