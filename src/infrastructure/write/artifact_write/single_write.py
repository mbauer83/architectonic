"""A write of one artifact publishes through the staged transaction, as a batch of one.

The operation functions of this package write the files of the repository they are given. Called on the
live repository they used to write it in place, file by file: a refusal after the first file left the
rest to a hand-written rollback, and — what this is for — nothing judged the whole of what a write
changes before it was there. A write names one artifact and may reach others; the decision that counts
is made on the files it is about to publish (`write_effects`), and that is made where a transaction is
published.

So an operation marked here runs against a staging copy of the repository and its changes are published
together or not at all. It is given the staged root, a registry that reads the live repository with the
staged changes over it, and a verifier over that registry; what it reports as changed becomes the
transaction. The caller's own `clear_repo_caches` hears the live paths once they are published.

An edit that lands on enterprise content writes nothing of this repository's own: it is recorded as a
change, by a mechanism with its own store and its own reading of what is pending. Such a call is not a
write of repository content and is not staged (`published_through_a_transaction_unless`).

Three other calls are passed through unchanged: a dry run, which writes nothing; a call that is already inside
a stage (a batch, a canvas save, an operation another one calls), which is that stage's; and a call whose
registry is not one this can read the live repository through — a stand-in — because an operation that
found its files through it would write the live repository from inside a stage.

What an operation reports as changed must lie in the stage. A path that does not is a write that went
past it, and nothing is published: the transaction would otherwise publish a set that is not what was
written.

What an operation tells another tier about its write — a rename announced to the stores that hold the
old id — waits until the write is published (`after_publishing`): told earlier, a write that is then
refused would have changed that tier for nothing.

This is the operation boundary because it is the one place both transports pass: the tool functions
resolve a root and call these functions, and the REST handlers call them directly.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from contextvars import ContextVar
from dataclasses import replace
from functools import wraps
from pathlib import Path
from typing import Any, ParamSpec, TypeVar, cast

from src.application.repository_confinement import is_within
from src.application.verification.artifact_verifier import ArtifactRegistry, ArtifactVerifier
from src.infrastructure.app_bootstrap import process_runtime_catalogs
from src.infrastructure.write.artifact_write.batch_transaction import (
    BatchCommitResult,
    commit_staged_repo,
    create_staging_repo,
    location_in_live,
    path_in_live,
    staged_write_guard,
    text_in_live,
)
from src.infrastructure.write.artifact_write.staged_state import StagedStore
from src.infrastructure.write.artifact_write.staged_workspace import live_root_for
from src.infrastructure.write.artifact_write.types import WriteResult

#: What the stage this context is running in will do once its transaction is published; None outside one.
_AFTERWARDS: ContextVar[list[Callable[[], Sequence[str]]] | None] = ContextVar("after_publishing", default=None)


def after_publishing(tell: Callable[[], Sequence[str]]) -> Sequence[str]:
    """Run `tell` once the write this is part of is published, and answer the warnings it gives.

    Inside a single write's stage it is kept until then and the warnings join the write's answer; anywhere
    else — a batch, which publishes at its own end — it runs now, as it always did.
    """
    waiting = _AFTERWARDS.get()
    if waiting is None:
        return tell()
    waiting.append(tell)
    return []


_P = ParamSpec("_P")
_R = TypeVar("_R", bound=WriteResult)


def _in_live(result: _R, staged: Path, live: Path) -> _R:
    """`result`, addressed to the repository the caller knows: the staging copy is gone when it is read."""
    verification = result.verification
    if verification is not None:
        verification = dict(verification)
        if "path" in verification:
            verification["path"] = path_in_live(verification["path"], staged_root=staged, live_root=live)
        verification["issues"] = [
            {**issue, "location": location_in_live(issue.get("location"), staged, live)}
            for issue in verification.get("issues", [])
        ]
    path = live / result.path.relative_to(staged) if is_within(result.path, staged) else result.path
    warnings = [text_in_live(warning, staged, live) for warning in result.warnings]
    return replace(result, path=path, warnings=warnings, verification=verification)


def published_through_a_transaction_unless(
    writes_nothing_here: Callable[[Mapping[str, Any]], bool],
) -> Callable[[Callable[_P, _R]], Callable[_P, _R]]:
    """`published_through_a_transaction`, for an operation some of whose calls are not a write of this
    repository's content: `writes_nothing_here` says so from the call's arguments."""
    return lambda operation: _staged(operation, writes_nothing_here)


def published_through_a_transaction(operation: Callable[_P, _R]) -> Callable[_P, _R]:
    """`operation`, publishing what it writes to a live repository in one transaction."""
    return _staged(operation, lambda _given: False)


def _staged(
    operation: Callable[_P, _R], writes_nothing_here: Callable[[Mapping[str, Any]], bool],
) -> Callable[_P, _R]:
    @wraps(operation)
    def staged_operation(*args: Any, **given: Any) -> _R:
        live = Path(str(given["repo_root"])).resolve()
        if args or given.get("dry_run") or live_root_for(live) is not None or writes_nothing_here(given):
            return operation(*args, **given)
        verifier = given.get("verifier")
        # An operation that takes no registry still verifies against the one its verifier holds.
        registry = given.get("registry") or getattr(verifier, "registry", None)
        if not isinstance(verifier, ArtifactVerifier | None) or not isinstance(registry, ArtifactRegistry | None):
            return operation(*args, **given)
        heard: Callable[[Path], None] = given["clear_repo_caches"]

        def published(commit: BatchCommitResult) -> None:
            for path in [*commit.changed_paths, *commit.deleted_paths]:
                heard(path)

        staging, staged = create_staging_repo(live)
        touched: set[Path] = set()
        try:
            overrides: dict[str, Any] = {"repo_root": staged, "clear_repo_caches": touched.add}
            if registry is not None:
                catalogs = verifier.runtime_catalogs if verifier is not None else process_runtime_catalogs()
                store = StagedStore(
                    live=registry.store, live_root=live, staged_root=staged, touched_paths=touched,  # type: ignore[arg-type]
                    domain_names=catalogs.ontology.known_domain_names(),
                )
                over_the_stage = ArtifactRegistry(store)
                if "registry" in given:
                    overrides["registry"] = over_the_stage
                if verifier is not None:
                    overrides["verifier"] = verifier.over(over_the_stage)
            afterwards: list[Callable[[], Sequence[str]]] = []
            waiting = _AFTERWARDS.set(afterwards)
            with staged_write_guard(staged):
                try:
                    result = operation(*args, **{**given, **overrides})
                finally:
                    _AFTERWARDS.reset(waiting)
                beside_the_stage = sorted(str(path) for path in touched if live_root_for(path) is None)
                if beside_the_stage:
                    raise RuntimeError(
                        f"{operation.__name__} wrote outside its transaction: {', '.join(beside_the_stage)}"
                    )
                if result.wrote and touched:
                    commit_staged_repo(
                        live_root=live, staged_root=staged, touched_paths=touched, rebuild_index=published,
                    )
            told = [warning for tell in afterwards for warning in tell()] if result.wrote else []
            restated = _in_live(result, staged.resolve(), live)
            return replace(restated, warnings=[*restated.warnings, *told]) if told else restated
        finally:
            staging.cleanup()

    return cast(Callable[_P, _R], staged_operation)
