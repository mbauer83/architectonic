"""Work the server starts itself acts as the system, and every unrestricted read says whose it is. [SC14]

Two registers, each over the whole of `src/`:

* **Where work is started off the caller's line** — a thread, a timer, a task, an executor, a queue. Each
  such place is either the start of the server's own work, whose entry point binds `SYSTEM`
  (`system_work.as_the_system`) and is checked here to do so; a runner whose jobs carry the principal they
  were submitted with (`acting.carried_by`); work that inherits the context of the code that started it,
  named; or work that reads and writes no repository content and so acts for nobody, with the reason.
  A new place that starts work fails until it is given a row.

* **Where the repository is read with `UNRESTRICTED`.** Each use outside the domain and the module that
  defines it is classified: the system's own work under a named entry point; the whole repository that
  every per-principal reader narrows; a read inside a submitted job that the write path makes for the
  integrity of the write; or a command on the host. A new use fails until it is classified. There is no
  fifth kind: a path that reads for one principal reads with `reader_scope()`. Four such paths were once
  listed here, the candidate service's three and the view derivation, and the list was emptied (B197).

Before this register `SYSTEM` was defined and bound nowhere: start-up, the watcher, the index refresh and
the remote poll ran as nobody, which a single-user process reads as the local user, and an account
purged at start-up was journalled as purged by `local-user`.
"""

from __future__ import annotations

import ast
from dataclasses import dataclass
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]
_SRC = _ROOT / "src"

# ── What starts work ──────────────────────────────────────────────────────────────────────────────────

#: Calls that start work on another thread or task, or build something that will.
_STARTERS = frozenset({"Thread", "Timer", "create_task", "ensure_future", "ThreadPoolExecutor", "SerialExecutionQueue"})


@dataclass(frozen=True)
class System:
    """The server's own work. `entry` (`path::qualname`) binds `SYSTEM` where it starts."""

    entry: str


@dataclass(frozen=True)
class Carried:
    """A runner whose every job is submitted with its principal and runs as it (`acting.carried_by`)."""

    why: str


@dataclass(frozen=True)
class Inherits:
    """Started inside a unit of work that is already bound, and runs in a copy of its context."""

    why: str


@dataclass(frozen=True)
class ForNobody:
    """Reads and writes no repository content; acts for nobody."""

    why: str


Started = System | Carried | Inherits | ForNobody

_BACKEND = "src/infrastructure/backend"
_MCP = "src/infrastructure/mcp/artifact_mcp"

#: Entry points of the server's own work that start no thread of their own: start-up runs on the main thread.
_ENTRY_POINTS = frozenset({
    f"{_BACKEND}/_start_up.py::open_what_is_served",
    f"{_MCP}/watch_tools.py::_watcher_loop",
    f"{_MCP}/_background_refresh_queue.py::refresh_worker",
    "src/infrastructure/git/git_sync.py::GitSyncManager._poll_loop",
})

_STARTS: dict[str, Started] = {
    # The server's own work.
    f"{_MCP}/watch_tools.py::_start_watcher::Thread": System(f"{_MCP}/watch_tools.py::_watcher_loop"),
    f"{_MCP}/context.py::enqueue_background_refresh::Thread": System(
        f"{_MCP}/_background_refresh_queue.py::refresh_worker"),
    "src/infrastructure/git/git_sync.py::GitSyncManager.start::create_task": System(
        "src/infrastructure/git/git_sync.py::GitSyncManager._poll_loop"),
    # Runners: each job carries the principal it was submitted with.
    "src/infrastructure/concurrency/serial_execution_queue.py::SerialExecutionQueue._get_executor::"
    "ThreadPoolExecutor": Carried("SerialExecutionQueue.submit takes the principal and wraps the job with it"),
    f"{_MCP}/write_queue.py::_get_executor::ThreadPoolExecutor": Carried(
        "the model write queue's _submit takes the principal and wraps the job with it"),
    "src/infrastructure/assurance/write_serialization.py::<module>::SerialExecutionQueue": Carried(
        "run_write submits as acting_principal(), in a copy of the caller's context"),
    "src/infrastructure/verification/pass_runner.py::<module>::SerialExecutionQueue": Carried(
        "run_verification_pass submits as acting_principal(): the pass runs as whoever asked for it"),
    # Started inside a bound unit of work.
    "src/infrastructure/git/git_sync_enterprise.py::ent_on_main::create_task": Inherits(
        "the auto-unblock after a failed pull, started from the poll loop, which acts as the system"),
    "src/infrastructure/backend/sync_status_cache.py::_cached_measurements::create_task": Inherits(
        "measures git state for the request that asked; reads no repository content"),
    # Acts for nobody. A pool's thread starts with an empty context, so nothing in it may ask whom it acts for.
    "src/infrastructure/artifact_index/_combined_support.py::<module>::ThreadPoolExecutor": ForNobody(
        "fans one index read out over two roots, below the scope layer (artifact_index asks no scope); the "
        "caller's ScopedStore filters the answer"),
    "src/application/verification/_verifier_stdlib_adapters.py::ThreadPoolVerifierScheduler.run::"
    "ThreadPoolExecutor": ForNobody("verifies files inside a pass; application/verification asks no scope"),
    f"{_BACKEND}/arch_backend_app.py::_request_watchdogs::Timer": ForNobody(
        "logs a slow request and dumps stacks; reads no content"),
    f"{_BACKEND}/log_rotation.py::keep_bounded::Thread": ForNobody("rotates the backend log file"),
    "src/infrastructure/rendering/plantuml_process.py::_Running.__init__::Thread": ForNobody(
        "drains the PlantUML process's output pipe"),
    "src/infrastructure/rendering/plantuml_process.py::PlantUmlProcess._stop_when_idle::Timer": ForNobody(
        "stops an idle PlantUML process"),
    "src/infrastructure/rest/routers/events.py::_next_event::ensure_future": Inherits(
        "races an event stream's queue against the stop signal, inside the stream's own request"),
}


def _sources() -> list[Path]:
    return sorted(path for path in _SRC.rglob("*.py") if "__pycache__" not in path.parts)


def _relative(path: Path) -> str:
    return path.relative_to(_ROOT).as_posix()


def _called_name(call: ast.Call) -> str | None:
    func = call.func
    return func.attr if isinstance(func, ast.Attribute) else func.id if isinstance(func, ast.Name) else None


class _Sites(ast.NodeVisitor):
    """`path::qualname::what` for every node `found` accepts, `qualname` the enclosing function or class."""

    def __init__(self, path: str) -> None:
        self.path, self.scope, self.sites = path, [], []

    def _enter(self, node: ast.AST, name: str) -> None:
        self.scope.append(name)
        self.generic_visit(node)
        self.scope.pop()

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        self._enter(node, node.name)

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        self._enter(node, node.name)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        self._enter(node, node.name)

    def where(self) -> str:
        return f"{self.path}::{'.'.join(self.scope) or '<module>'}"


class _Starts(_Sites):
    def visit_Call(self, node: ast.Call) -> None:
        if (name := _called_name(node)) in _STARTERS:
            self.sites.append(f"{self.where()}::{name}")
        self.generic_visit(node)


class _UnrestrictedReads(_Sites):
    def visit_Name(self, node: ast.Name) -> None:
        if node.id == "UNRESTRICTED" and isinstance(node.ctx, ast.Load):
            self.sites.append(self.where())


def _found(visitor: type[_Sites], paths: list[Path]) -> set[str]:
    sites: set[str] = set()
    for path in paths:
        found = visitor(_relative(path))
        found.visit(ast.parse(path.read_text(encoding="utf-8")))
        sites.update(found.sites)
    return sites


def _definition(entry: str) -> ast.FunctionDef | ast.AsyncFunctionDef | None:
    path, qualname = entry.split("::")
    names = qualname.split(".")
    body: list[ast.stmt] = ast.parse((_ROOT / path).read_text(encoding="utf-8")).body
    for name in names[:-1]:
        body = next((n.body for n in body if isinstance(n, ast.ClassDef) and n.name == name), [])
    return next(
        (n for n in body if isinstance(n, ast.FunctionDef | ast.AsyncFunctionDef) and n.name == names[-1]), None,
    )


def _calls_as_the_system(node: ast.expr) -> bool:
    return isinstance(node, ast.Call) and _called_name(node) == "as_the_system"


def _binds_the_system(function: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
    """Decorated with `as_the_system()`, or its body's outermost statement is `with as_the_system():`."""
    if any(_calls_as_the_system(decorator) for decorator in function.decorator_list):
        return not isinstance(function, ast.AsyncFunctionDef)
    statements = [s for s in function.body if not (isinstance(s, ast.Expr) and isinstance(s.value, ast.Constant))]
    return (
        len(statements) == 1 and isinstance(statements[0], ast.With)
        and any(_calls_as_the_system(item.context_expr) for item in statements[0].items)
    )


class TestWhatStartsWork:
    def test_every_place_that_starts_work_says_whom_it_acts_for(self) -> None:
        unregistered = sorted(_found(_Starts, _sources()) - set(_STARTS))

        assert not unregistered, (
            "These start work off the caller's line and say nothing of whom it acts for. Bind SYSTEM at the "
            "entry point (system_work.as_the_system) and register it as System, submit through a runner "
            f"that carries the principal (acting.carried_by), or give the reason it acts for nobody: {unregistered}"
        )

    def test_the_register_names_only_places_that_exist(self) -> None:
        assert not sorted(set(_STARTS) - _found(_Starts, _sources()))

    def test_every_entry_point_of_the_servers_own_work_binds_the_system(self) -> None:
        entries = _ENTRY_POINTS | {started.entry for started in _STARTS.values() if isinstance(started, System)}
        definitions = {entry: _definition(entry) for entry in sorted(entries)}

        assert all(definitions.values()), [entry for entry, found in definitions.items() if found is None]
        assert not [entry for entry, found in definitions.items() if found and not _binds_the_system(found)], (
            "Each entry point binds SYSTEM where it starts: @as_the_system() on a function a thread runs, "
            "`with as_the_system():` around the whole body of a coroutine"
        )

    def test_every_system_start_is_an_entry_point(self) -> None:
        assert {started.entry for started in _STARTS.values() if isinstance(started, System)} <= _ENTRY_POINTS


# ── Where the repository is read with UNRESTRICTED ───────────────────────────────────────────────────


@dataclass(frozen=True)
class Unrestricted:
    kind: str
    why: str


_SYSTEM_WORK = "the server's own work"
_THE_WHOLE = "the whole that per-principal readers narrow"
_WRITE_INTEGRITY = "a read for the integrity of a submitted write"
_HOST = "a command on the host"

_WRITE = "src/infrastructure/write/artifact_write"

_UNRESTRICTED: dict[str, Unrestricted] = {
    "src/application/access/system_work.py::as_the_system": Unrestricted(_SYSTEM_WORK, "binds it with SYSTEM"),
    "src/application/access/reader_visibility.py::visibility_of": Unrestricted(
        _THE_WHOLE, "the answer for a mask that reaches everything"),
    f"{_BACKEND}/_startup_repository.py::initialise_repo": Unrestricted(
        _THE_WHOLE, "the served repository, opened by start-up as the system; each request reads it through "
        "its principal's scope"),
    f"{_MCP}/context.py::whole_repo_cached": Unrestricted(
        _THE_WHOLE, "repo_for narrows it with read_as(reader_scope())"),
    f"{_WRITE}/_artifact_deduplication.py::get_repository": Unrestricted(
        _WRITE_INTEGRITY, "an id or name is unique over everything, seen or not"),
    f"{_WRITE}/_artifact_deduplication.py::repository_apart_from_this_write": Unrestricted(
        _WRITE_INTEGRITY, "an id or name is unique over everything a batch's stage holds, seen or not"),
    f"{_WRITE}/promotion_take_back.py::_held_references": Unrestricted(
        _WRITE_INTEGRITY, "every reference the engagement holds decides how a restored relation names its target"),
    f"{_WRITE}/promote_execute.py::execute_promotion": Unrestricted(
        _WRITE_INTEGRITY, "a promotion moves the engagement's content whole"),
    "src/infrastructure/enterprise_review/change_notice_store.py::awaiting_take_back_in": Unrestricted(
        _WRITE_INTEGRITY, "a reference awaits its take-back whoever can see it"),
    f"{_WRITE}/cleanup_broken_refs.py::_prepare_cleanup": Unrestricted(
        _WRITE_INTEGRITY, "a broken reference is broken whoever can see it"),
    f"{_WRITE}/hidden_dependents.py::reconcile_hidden_diagrams": Unrestricted(
        _WRITE_INTEGRITY, "reconciles the diagrams the deleter cannot see"),
    f"{_WRITE}/diagram_reconcile.py::reconcile_diagrams": Unrestricted(
        _WRITE_INTEGRITY, "a diagram is reconciled with the whole model it draws"),
    f"{_WRITE}/single_write.py::maintaining": Unrestricted(
        _WRITE_INTEGRITY, "what a write maintains — another space's diagrams among it — is redrawn for its own "
        "readers, from the whole model, and nothing found there is said back to the writer"),
    "src/application/artifacts/store_reach.py::StoreReach.of": Unrestricted(
        _THE_WHOLE, "the whole beside the reader's reading, to tell a hidden id from an id of nothing; what is "
        "answered is decided by the reader's reading alone, and the whole only keeps or counts"),
    "src/infrastructure/cli/artifact_query_cli.py::main": Unrestricted(_HOST, "arch-query, run by the operator"),
    "src/infrastructure/derivation_strategy_wiring.py::viewpoint_execution_derive": Unrestricted(
        _THE_WHOLE, "a derived set is stored for every reader of its diagram, so it is evaluated over the whole; "
        "refresher_reach answers it only to a refresher who reads all it reaches, and the stored set is read "
        "through the diagram, which the scoped store hides from a reader who cannot see all it selects"),
}

#: What an unrestricted read may be. A per-principal path is none of them.
_KINDS = frozenset({_SYSTEM_WORK, _THE_WHOLE, _WRITE_INTEGRITY, _HOST})


def _unrestricted_reads() -> set[str]:
    outside = [
        path for path in _sources()
        if not _relative(path).startswith("src/domain/") and path.name != "visibility.py"
    ]
    return _found(_UnrestrictedReads, outside)


class TestUnrestrictedReads:
    def test_every_unrestricted_read_says_whose_it_is(self) -> None:
        unclassified = sorted(_unrestricted_reads() - set(_UNRESTRICTED))

        assert not unclassified, (
            "These read the repository with UNRESTRICTED and are not classified. A request reads with its "
            "principal's scope (reader_scope()); the server's own work binds SYSTEM at its entry point. "
            f"Classify each: {unclassified}"
        )

    def test_the_register_names_only_reads_that_exist(self) -> None:
        assert not sorted(set(_UNRESTRICTED) - _unrestricted_reads())

    def test_no_per_principal_path_reads_everything(self) -> None:
        assert not {site: read.kind for site, read in _UNRESTRICTED.items() if read.kind not in _KINDS}
