"""The tree an accept would put on `main`: built, verified and committed in a worktree, then pushed.

Per kind, in this order: whole-file changes (entities, documents, icons, diagrams with their rendered images,
repository files) take the tip's file, or go where the tip removed it; relations are carried section by section
into their source's relations file (`relation_carry`). Then the whole tree is verified as every enterprise save
is (`assert_repository_verifies`), and committed under the service identity, naming who asked.

The worktree's own directory is named as the enterprise repository, because a repository's tier is read from
where it sits: verified anywhere else it would be checked as an engagement.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path

from src.application.modeling.review_read import ReviewRead
from src.application.modeling.review_refusal import ReviewConcern, ReviewRefused
from src.application.modeling.review_units import ChangeKey, ReviewUnit
from src.domain.artifact_id import connection_id_as_written
from src.infrastructure.git._git_command import (
    STAGE_ALL_BUT_RUNTIME_STATE,
    commit_with_identity,
    push_to_origin,
    run_repo_git,
)
from src.infrastructure.git.git_repository_state import UPSTREAM_BRANCH, current_commit
from src.infrastructure.git.rehearsal_worktree import rehearsal_worktree
from src.infrastructure.write.artifact_write.relation_carry import carry_relations, proposed_sections
from src.infrastructure.write.save_commit_verification import SaveVerificationError, assert_repository_verifies

#: The name an accept worktree's directory carries, which is what makes it read as the enterprise repository.
ENTERPRISE_LEAF = "enterprise-repository"


@dataclass
class AcceptTree:
    """A verified commit on top of `main`, in a worktree, ready to push."""

    worktree: Path
    commit: str = ""
    _pushed: bool = field(default=False, repr=False)

    def push_to_main(self) -> bool:
        """Push the commit to `main` without force; False where the remote refused because `main` moved."""
        rc, _, _ = push_to_origin(self.worktree, "origin", f"HEAD:refs/heads/{UPSTREAM_BRANCH}")
        self._pushed = rc == 0
        return self._pushed


@contextmanager
def build_accept_tree(
    enterprise_root: Path, review: ReviewRead, selection: frozenset[ChangeKey], message: str,
) -> Iterator[AcceptTree]:
    """`main` with the selection applied, verified and committed; `ReviewRefused` where it does not verify."""
    units = [review.graph.units[key] for key in sorted(selection)]
    with rehearsal_worktree(enterprise_root, start_point=review.main, leaf=ENTERPRISE_LEAF) as rehearsal, \
            rehearsal_worktree(enterprise_root, start_point=review.tip) as proposed:
        tree = rehearsal.path
        for unit in units:
            if unit.key.kind != "relation":
                _take_files(tree, review.tip, unit)
        _carry_relations(tree, proposed.path, [unit for unit in units if unit.key.kind == "relation"])
        _verify(tree, units)
        run_repo_git(tree, *STAGE_ALL_BUT_RUNTIME_STATE)
        rc, _, stderr = commit_with_identity(tree, message)
        if rc != 0:
            raise RuntimeError(f"Could not commit the accepted changes: {stderr}")
        yield AcceptTree(worktree=tree, commit=current_commit(tree) or "")


def _take_files(tree: Path, tip: str, unit: ReviewUnit) -> None:
    """Each path of a whole-file change as the tip has it: its bytes, or its absence."""
    for path in unit.paths:
        rc, _, _ = run_repo_git(tree, "cat-file", "-e", f"{tip}:{path}")
        if rc == 0:
            run_repo_git(tree, "checkout", tip, "--", path)
        else:
            run_repo_git(tree, "rm", "-q", "--ignore-unmatch", "--", path)


def _carry_relations(tree: Path, proposed: Path, relations: list[ReviewUnit]) -> None:
    """Each chosen relation's section into its source's relations file on `main`, the others left as they are."""
    by_file: dict[str, list[ReviewUnit]] = {}
    for unit in relations:
        by_file.setdefault(unit.paths[0], []).append(unit)
    for path, units in by_file.items():
        source, _target, _type = connection_id_as_written(units[0].key.artifact_id)
        carried = proposed_sections(proposed / path, [unit.key.artifact_id for unit in units])
        carry_relations(tree / path, source_entity=_source_as_stated(proposed / path, tree / path, source),
                        carried=carried)


def _source_as_stated(proposed: Path, current: Path, written: str) -> str:
    """The source entity as its relations file states it, so a carried file names it as the model does."""
    from src.infrastructure.write.artifact_write.parse_existing import parse_outgoing_file  # noqa: PLC0415

    for one in (proposed, current):
        if one.is_file():
            stated = parse_outgoing_file(one).frontmatter.get("source-entity")
            if isinstance(stated, str) and stated:
                return stated
    return written


def _verify(tree: Path, units: list[ReviewUnit]) -> None:
    try:
        assert_repository_verifies(tree)
    except SaveVerificationError as refused:
        named = {path: unit.key for unit in units for path in unit.paths}
        findings = tuple(
            ReviewConcern(next((key for path, key in named.items() if line.startswith(str(tree / path))), None),
                          line.replace(f"{tree}/", ""))
            for line in str(refused).splitlines()[1:]
        )
        raise ReviewRefused(
            "does_not_verify", "The repository would not verify with these changes; nothing was accepted.", findings,
        ) from refused
