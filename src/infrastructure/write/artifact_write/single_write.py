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

A write of the whole engagement that calls these operations once per artifact — a model import — is not
a write of one artifact and is not made a transaction per artifact: it states so (`written_in_place`) and
writes as it always did. Such an operation is not held to a space by the guard here, so it is one that a
role confined to a space is refused by the decision on the operation itself; the modules that may state
it are a short list held by a test.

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

from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import ExitStack, contextmanager
from contextvars import ContextVar
from dataclasses import replace
from functools import wraps
from pathlib import Path
from typing import Any, ParamSpec, TypeVar, cast

from src.application.artifacts.scoped_store import ScopedStore
from src.application.artifacts.visibility import UNRESTRICTED, reader_scope, reading_with, writer_scope
from src.application.artifacts.write_effects import OutsideYourScope, outside
from src.application.verification.artifact_verifier import ArtifactRegistry, ArtifactVerifier
from src.config.workspace_paths import infer_repo_scope
from src.infrastructure.app_bootstrap import process_runtime_catalogs
from src.infrastructure.write.artifact_write._artifact_deduplication import get_repository
from src.infrastructure.write.artifact_write.batch_transaction import (
    BatchCommitResult,
    commit_staged_repo,
    create_staging_repo,
    staged_write_guard,
)
from src.infrastructure.write.artifact_write.relation_ownership import (
    is_a_relations_file,
    relation_files_owned_from_the_other_end,
)
from src.infrastructure.write.artifact_write.single_write_paths import in_live, pictures_of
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


#: Whether what is being reported now is maintenance.
_MAINTAINING: ContextVar[bool] = ContextVar("maintaining", default=False)


@contextmanager
def maintaining() -> Iterator[None]:
    """What is reported as changed inside this block is maintenance: files the product rewrites to keep
    the model consistent with a write — the relations and diagrams that name a renamed entity, the
    documents that link to a moved one — and not the change the writer asked for.

    Maintenance is not held to the writer's scope (`write_effects`), so opening this block is a claim
    that must be true of everything reported in it. The modules that may are a list held by a test.
    Nor does it look things up as the writer reads (`as_the_writer_reads`): what it works on is what
    the product found, not what the writer named, and is as often content the writer cannot see. So it
    reads as the system does (`reading_with`): a diagram it redraws is drawn from the whole model, for
    every reader of it, and not from the writer's part of it — a diagram type that reads as whoever the
    drawing is for would otherwise draw another space's diagram without what its writer may not read.
    Outside a single write's stage nothing in the block is reported as maintenance.
    """
    stated = _MAINTAINING.set(True)
    try:
        with reading_with(lambda: UNRESTRICTED):
            yield
    finally:
        _MAINTAINING.reset(stated)


#: The diagrams the single write in progress leaves referring to what it deletes; None outside one.
_KEPT: ContextVar[list[str] | None] = ContextVar("left_referring", default=None)


def left_referring(diagram_id: str) -> None:
    """The write in progress leaves `diagram_id` as it was, naming what the write deletes: it is its own
    space's to deal with, and the write's journal record says that one was left (never which)."""
    kept = _KEPT.get()
    if kept is not None:
        kept.append(diagram_id)


#: Set while a whole-engagement operation writes its artifacts one by one, in place.
_IN_PLACE: ContextVar[bool] = ContextVar("written_in_place", default=False)


@contextmanager
def written_in_place() -> Iterator[None]:
    """For an operation on the whole engagement that calls the single-write operations once per artifact:
    its writes go to the repository in place, not through a transaction each."""
    stated = _IN_PLACE.set(True)
    try:
        yield
    finally:
        _IN_PLACE.reset(stated)


#: The staging roots of the single writes in progress, each with the live root it overlays.
_SINGLE_WRITES: dict[Path, Path] = {}


def live_root_of_a_single_write(repo_root: Path) -> Path | None:
    """The live repository a single write's stage overlays, where `repo_root` is such a stage.

    For a question about what exists *apart from the write being made* — is this id taken, is this name
    — which a single write may answer from the live repository: until it writes, its stage holds nothing
    the live one does not. A batch's stage is not one of these; it holds what its earlier items made.
    """
    return _SINGLE_WRITES.get(repo_root.resolve())


#: The registry of the write in progress as it is whole, where the one its operation was given is what
#: the writer reads of it; None where the two are the same.
_WHOLE: ContextVar[ArtifactRegistry | None] = ContextVar("whole_registry", default=None)


#: The registry of the write in progress as its writer reads it, where that is less than all of it.
_SEEN: ContextVar[ArtifactRegistry | None] = ContextVar("seen_registry", default=None)


def as_the_writer_reads(registry: ArtifactRegistry | None) -> ArtifactRegistry | None:
    """`registry` — one an operation holds for verifying, which is all of the repository — as the writer
    of the write in progress reads it, for looking up what the write *names*. An operation that takes no
    registry of its own looks things up in its verifier's; what the writer cannot read must not be found
    there either."""
    return registry if _MAINTAINING.get() else _SEEN.get() or registry


def verified_as_the_writer_reads(verifier: ArtifactVerifier) -> ArtifactVerifier:
    """`verifier`, judging the artifact the write in progress names as its writer reads the repository: a
    reference to what they cannot read is refused as one to what does not exist, in the same words. The
    whole repository was the measure, so a reference to another space's element was valid where one to
    nothing was refused (E402), and the answer told which. Maintenance is verified against all of it."""
    seen = _SEEN.get()
    return verifier if seen is None or _MAINTAINING.get() else verifier.over(seen)


def whole_registry(seen: ArtifactRegistry) -> ArtifactRegistry:
    """Everything the repository holds, for the checks that keep it consistent. An operation is given a
    registry that reads as its writer reads — what the writer cannot read is not found, as what does not
    exist is not — and a check on what a change would *break* has to see the rest as well. What such a
    check finds there is never said back: see `LeavesHiddenContentInconsistent`."""
    return _WHOLE.get() or seen


def is_hidden_from_the_writer(path: Path, repo_root: Path) -> bool:
    """Whether `path`, a file under the `repo_root` an operation was given, is content the writer of the
    write in progress cannot read. For an operation that finds what it was asked for by listing a
    directory and not through its registry: what is hidden is passed over, so that it is not found.

    `repo_root` is a stage when the write is being made and the repository itself when it is previewed;
    a preview that asked only of stages found everything, and said what it found.
    """
    scope = reader_scope()
    if scope.is_unrestricted:
        return False
    try:  # by spelling: where the file is under the root it was listed from, wherever that resolves to
        relative = path.absolute().relative_to(repo_root.absolute())
    except ValueError:
        return False
    live = live_root_of_a_single_write(repo_root) or repo_root
    return bool(outside(scope, infer_repo_scope(live), live, [relative.as_posix()]))


def is_unreadable_to_the_writer(repo_root: Path, kind: str, artifact_id: str) -> bool:
    """Whether the repository holds a `kind` with this id that the writer of the write in progress cannot
    read. Where a file lies does not always say: a diagram in the writer's own collection that draws
    another space's entity is not theirs to read. Asked of the repository as the reader reads it."""
    scope = reader_scope()
    if scope.is_unrestricted or _MAINTAINING.get():  # maintenance works on what the product found
        return False
    held = get_repository(root_apart_from_this_write(repo_root))
    found = getattr(held, f"get_{kind}")
    return found(artifact_id) is not None and getattr(held.read_as(scope), f"get_{kind}")(artifact_id) is None


def root_apart_from_this_write(repo_root: Path) -> Path:
    """The repository as it is apart from the write being made: the live root a single write's stage
    overlays, else `repo_root` itself. For what a write reads *around* itself — the model a diagram is
    drawn from, the documents beside the one being verified — which its stage does not hold."""
    return live_root_of_a_single_write(repo_root) or repo_root


_P = ParamSpec("_P")
_R = TypeVar("_R", bound=WriteResult)


def _as_left(result: WriteResult) -> str | None:
    """What a preview shows of its file: the text the write left in the stage, which a write's own answer
    need not carry; none where the write removed the file."""
    if result.content is not None or not result.path.is_file():
        return result.content
    return result.path.read_text(encoding="utf-8")


def _as_read(store: object) -> object:
    """`store` as the reader bound to this unit of work reads it; itself for a reader of everything."""
    scope = reader_scope()
    return store if scope.is_unrestricted else ScopedStore(store, scope)  # type: ignore[arg-type]


def _as_its_writer_reads(operation: Callable[..., _R], args: tuple[Any, ...], given: dict[str, Any]) -> _R:
    """`operation` run where it is — a dry run, a call inside another's stage — with the registry it
    looks things up in reading as its writer reads, and the whole one kept for its consistency checks."""
    verifier = given.get("verifier")
    registry = given.get("registry") or getattr(verifier, "registry", None)
    if not isinstance(registry, ArtifactRegistry) or reader_scope().is_unrestricted or _WHOLE.get() is not None:
        return operation(*args, **given)
    seen = ArtifactRegistry(_as_read(registry.store))  # type: ignore[arg-type]
    whole_before, seen_before = _WHOLE.set(registry), _SEEN.set(seen)
    try:
        return operation(*args, **({**given, "registry": seen} if given.get("registry") is not None else given))
    finally:
        _WHOLE.reset(whole_before)
        _SEEN.reset(seen_before)


def _owned_from_the_other_end(directly: set[Path], live: Path, staged: Path) -> set[Path]:
    """The relations files among what the write changed directly that are the writer's by the other end
    of every relation changed in them (`relation_ownership`). Not asked for a writer of everything."""
    scope = writer_scope()
    if scope.is_unrestricted:
        return set()
    # The index of this repository alone: an other end it does not hold is not this repository's own.
    return relation_files_owned_from_the_other_end(
        directly, live_root=live, staged_root=staged.resolve(), tier=infer_repo_scope(live), scope=scope,
        is_either_ends=process_runtime_catalogs().connections.is_either_ends,
        file_of_entity=get_repository(live).find_file_by_id,
    )


def published_through_a_transaction_unless(
    writes_nothing_here: Callable[[Mapping[str, Any]], bool],
) -> Callable[[Callable[_P, _R]], Callable[_P, _R]]:
    """`published_through_a_transaction`, for an operation some of whose calls are not a write of this
    repository's content: `writes_nothing_here` says so from the call's arguments."""
    return lambda operation: _staged(operation, writes_nothing_here)


def published_through_a_transaction(operation: Callable[_P, _R]) -> Callable[_P, _R]:
    """`operation`, publishing what it writes to a live repository in one transaction."""
    return _staged(operation, lambda _given: False)


def published_through_a_transaction_previewed_in_its_stage(operation: Callable[_P, _R]) -> Callable[_P, _R]:
    """`published_through_a_transaction`, for an operation whose preview must see its own write: one that
    then brings into line what the write leaves behind — the diagrams drawing a relation it deletes — and
    could not find them out of line in the live repository, where nothing has happened yet. Its dry run
    is the write, made in its stage and published nowhere, so it answers and refuses as the write would."""
    return _staged(operation, lambda _given: False, previewed_in_its_stage=True)


def _refuse_a_preview_of_what_would_be_refused(previewed: WriteResult, live: Path) -> None:
    """A preview answers as the write would. One that would write its artifact where its writer may not
    is refused as that write is, in the same words — it used to answer with the plan, and the write
    that followed was then refused.

    Judged on the file the preview says it would write. A relation's file is left to the write: whose
    it is depends on which of its sections changed, which only the write knows.
    """
    scope = writer_scope()
    if scope.is_unrestricted or is_a_relations_file(previewed.path):
        return
    try:
        relative = previewed.path.absolute().relative_to(live.absolute())
    except ValueError:
        return
    if outside(scope, infer_repo_scope(live), live, [relative.as_posix()]):
        raise OutsideYourScope(1)


def _staged(
    operation: Callable[_P, _R], writes_nothing_here: Callable[[Mapping[str, Any]], bool],
    *, previewed_in_its_stage: bool = False,
) -> Callable[_P, _R]:
    @wraps(operation)
    def staged_operation(*args: Any, **given: Any) -> _R:
        live = Path(str(given["repo_root"])).resolve()
        previewing = previewed_in_its_stage and bool(given.get("dry_run"))
        if not given.get("dry_run") and not writer_scope().is_unrestricted and writes_nothing_here(given):
            # Recorded as a change to enterprise content: kept in a store of its own that no space holds,
            # so it is not a write a role in a space makes.
            raise OutsideYourScope(1)
        if (
            args or (given.get("dry_run") and not previewing) or _IN_PLACE.get() or live_root_for(live) is not None
            or writes_nothing_here(given)
        ):
            unpublished = _as_its_writer_reads(operation, args, given)
            if given.get("dry_run") and not _IN_PLACE.get() and live_root_for(live) is None:
                _refuse_a_preview_of_what_would_be_refused(unpublished, live)
            return unpublished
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
        directly: set[Path] = set()

        def reported(path: Path) -> None:
            touched.add(path)
            if not _MAINTAINING.get():
                directly.add(path)

        _SINGLE_WRITES[staged.resolve()] = live
        drawing = ExitStack()  # a diagram drawn in the stage is joined through the stage's own store
        try:
            overrides: dict[str, Any] = {"repo_root": staged, "clear_repo_caches": reported}
            if previewing:
                overrides["dry_run"] = False  # the write, made where nothing of it is published
            whole: ArtifactRegistry | None = None
            seen: ArtifactRegistry | None = None
            if registry is not None:
                catalogs = verifier.runtime_catalogs if verifier is not None else process_runtime_catalogs()

                def stage_over(store: object) -> StagedStore:
                    return StagedStore(
                        live=store, live_root=live, staged_root=staged, touched_paths=touched,  # type: ignore[arg-type]
                        domain_names=catalogs.ontology.known_domain_names(),
                    )

                def over_the_stage(store: object) -> ArtifactRegistry:
                    return ArtifactRegistry(stage_over(store))

                whole_store = stage_over(registry.store)
                drawing.enter_context(whole_store.drawing_its_diagrams())
                whole = ArtifactRegistry(whole_store)
                # What the operation looks things up in reads as its writer reads: an artifact the
                # writer cannot read is not found, in the words of one that does not exist.
                seen = whole if reader_scope().is_unrestricted else over_the_stage(_as_read(registry.store))
                if given.get("registry") is not None:
                    overrides["registry"] = seen
                if verifier is not None:
                    overrides["verifier"] = verifier.over(whole)  # what is written is verified against all of it
            whole_before = _WHOLE.set(whole)
            seen_before = _SEEN.set(None if whole is None or seen is whole else seen)
            afterwards: list[Callable[[], Sequence[str]]] = []
            waiting, kept = _AFTERWARDS.set(afterwards), _KEPT.set([])
            with staged_write_guard(staged):
                try:
                    result = operation(*args, **{**given, **overrides})
                except Exception as refusal:
                    # What an operation says when it refuses names files where it looked for them. The
                    # staging copy is gone when that is read, and is nobody's business: restated.
                    refusal.args = tuple(
                        said.replace(str(staged.resolve()), str(live)) if isinstance(said, str) else said
                        for said in refusal.args
                    )
                    raise
                finally:
                    left = _KEPT.get() or []
                    _AFTERWARDS.reset(waiting)
                    _KEPT.reset(kept)
                    _WHOLE.reset(whole_before)
                    _SEEN.reset(seen_before)
                directly.update(pictures_of(touched, staged) - touched)
                touched.update(pictures_of(touched, staged))
                beside_the_stage = sorted(str(path) for path in touched if live_root_for(path) is None)
                if beside_the_stage:
                    raise RuntimeError(
                        f"{operation.__name__} wrote outside its transaction: {', '.join(beside_the_stage)}"
                    )
                if result.wrote and touched and not previewing:
                    commit_staged_repo(
                        live_root=live, staged_root=staged, touched_paths=touched, rebuild_index=published,
                        log_one_file=False,
                        # Maintenance is what was reported only as such: a file the write also changed
                        # directly is the writer's change, whatever else touched it.
                        exempt_paths=(touched - directly) | _owned_from_the_other_end(directly, live, staged),
                        maintained_paths=touched - directly, kept=left,
                    )
            restated = in_live(result, staged.resolve(), live)
            if previewing:
                _refuse_a_preview_of_what_would_be_refused(restated, live)
                return replace(restated, wrote=False, content=_as_left(result))
            told = [warning for tell in afterwards for warning in tell()] if result.wrote else []
            return replace(restated, warnings=[*restated.warnings, *told]) if told else restated
        finally:
            drawing.close()
            _SINGLE_WRITES.pop(staged.resolve(), None)
            staging.cleanup()

    return cast(Callable[_P, _R], staged_operation)
