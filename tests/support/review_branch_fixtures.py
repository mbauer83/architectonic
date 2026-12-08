"""Review branches built by hand on a real enterprise remote, for tests of what a reviewer reads and decides.

A working branch is git: promotions and submissions put content on it, and so can a person pushing by hand.
These helpers do the second, so a test can state exactly which entities, relations, documents and diagrams a
branch adds, changes or removes. The proposer's clone pushes; the reviewer reads a second clone of the same
bare remote, as two deployments do.
"""

from __future__ import annotations

import subprocess
from collections.abc import Mapping, Sequence
from pathlib import Path

from src.application.modeling.artifact_write_formatting import format_outgoing_markdown
from tests.support.git_workflow_fixtures import git, valid_entity_md

#: The working-branch name the helpers push, and the review id it is addressed by.
REVIEW_ID = "20261208-091402"
BRANCH = f"arch/work-{REVIEW_ID}"

ADDED_A = "REQ@1000000701.RvA.added-requirement-alpha"
ADDED_B = "REQ@1000000702.RvB.added-requirement-beta"
DIAGRAM_ID = "DIA@1000000703.RvDia.review-view"
DOC_ID = "STD@1000000704.RvDoc.review-standard"
DOC_TWO_ID = "STD@1000000705.RvDocTwo.review-standard-two"


def entity_path(artifact_id: str) -> str:
    return f"model/motivation/requirement/{artifact_id}.md"


def outgoing_path(artifact_id: str) -> str:
    return f"model/motivation/requirement/{artifact_id}.outgoing.md"


def entity_file(artifact_id: str, name: str) -> tuple[str, str]:
    return entity_path(artifact_id), valid_entity_md(artifact_id, name)


def relations_file(source: str, *targets: str, connection_type: str = "archimate-association") -> tuple[str, str]:
    """The relations file of `source`, holding one relation of `connection_type` to each target."""
    return outgoing_path(source), format_outgoing_markdown(
        source_entity=source, version="0.1.0", status="draft", last_updated="2026-01-01",
        connections=[{"connection_type": connection_type, "target_entity": target} for target in targets],
    )


def document_file(artifact_id: str, title: str, *, links_to: Sequence[str] = ()) -> tuple[str, str]:
    """A standard under `docs/standard/`, linking to each path in `links_to` (repository-relative)."""
    links = "".join(f"See [it](../../{target}).\n\n" for target in links_to)
    return f"docs/standard/{artifact_id}.md", (
        "---\n"
        f"artifact-id: {artifact_id}\nartifact-type: document\ndoc-type: standard\ntitle: {title}\n"
        "version: 0.1.0\nstatus: draft\nlast-updated: '2026-01-01'\n---\n\n"
        f"# {title}\n\n{links}These guidelines cover naming.\n"
    )


def diagram_file(artifact_id: str, *, entities: Sequence[str] = (), connections: Sequence[str] = ()) -> tuple[str, str]:
    return f"diagram-catalog/diagrams/{artifact_id}.puml", (
        f"---\nartifact-id: {artifact_id}\nartifact-type: diagram\ndiagram-type: archimate-motivation\n"
        "name: Review view\nversion: 0.1.0\nstatus: draft\nlast-updated: '2026-01-01'\n"
        "entity-ids-used:\n" + "".join(f"  - {one}\n" for one in entities)
        + "connection-ids-used:\n" + "".join(f"  - {one}\n" for one in connections)
        + "---\n@startuml\n@enduml\n"
    )


def commit_on_main(
    clone: Path, files: Mapping[str, str], message: str = "the enterprise repository's own work",
) -> None:
    """`main` gains `files` on the remote; `clone` must be on `main`."""
    _write(clone, files)
    git(clone, "add", "-A")
    git(clone, "commit", "-q", "-m", message)
    git(clone, "push", "-q", "origin", "main")
    git(clone, "fetch", "-q", "origin")


def push_review_branch(
    proposer: Path, files: Mapping[str, str], *, removes: Sequence[str] = (), message: str = "Promoted work",
    trailers: Sequence[str] = ("Requested-by: m.keller", "Engagement: ENG-PAYMENTS"),
) -> None:
    """Commit `files` (and the removal of `removes`) on the working branch in `proposer` and push it."""
    current = git(proposer, "rev-parse", "--abbrev-ref", "HEAD")
    if current != BRANCH:
        git(proposer, "checkout", "-q", "-B", BRANCH, "origin/main")
    _write(proposer, files)
    for path in removes:
        git(proposer, "rm", "-q", path)
    git(proposer, "add", "-A")
    git(proposer, "commit", "-q", "-m", f"{message}\n\n" + "\n".join(trailers))
    git(proposer, "push", "-q", "origin", BRANCH)


def fresh_clone(enterprise: Path, into: Path) -> Path:
    remote = git(enterprise, "remote", "get-url", "origin").strip()
    subprocess.run(["git", "clone", "-q", remote, str(into)], check=True, capture_output=True)
    git(into, "config", "user.email", "reviewer@example.invalid")
    git(into, "config", "user.name", "Reviewer")
    return into


def refetch(clone: Path) -> None:
    git(clone, "fetch", "-q", "--prune", "origin")


def _write(root: Path, files: Mapping[str, str]) -> None:
    for path, text in files.items():
        target = root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
