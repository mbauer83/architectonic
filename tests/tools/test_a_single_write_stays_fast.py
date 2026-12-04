"""Publishing a single write through a transaction costs little more than writing it in place.

Single writes were put on the transaction path so that what a write changes is judged before it is
there. The first version paid for the whole log on every write — a synced copy of the file, an intent,
a completion marker, and a scan of the staged tree for a uniqueness question — and one entity write on
the self-model took about 0.13 s where it had taken under 0.01 s. An author does not notice 0.13 s
once; an agent writing two hundred entities waits half a minute for nothing.

Two budgets, both on a copy of the self-model, because the costs that mattered grew with the repository
and a fixture of two entities hid them. Both are stated against the same write made **in place** on the
same machine in the same run, and not in milliseconds alone: a budget in milliseconds is a statement
about the machine. 25 ms held on a developer's machine, where a transaction adds 4 to 6 ms, and failed
seven of eight kinds on a CI runner under coverage, where everything is five times slower and the same
transaction adds 25 to 37 ms. The proportion is what the two machines agree on: a transaction adds one
and a half to three times the in-place write on both, and the defect this file exists for added
thirteen times.

* What the transaction *adds*. Each kind of write is timed the ordinary way and in place
  (`written_in_place`), alternating, in the same process on the same content, and the difference of the
  **fastest** of each is held to a multiple of the in-place write. The fastest run is the one the
  machine interfered with least: a median moved by a millisecond or two under a six-worker test run and
  failed the budget on load alone, which is a gate that reports the weather. What this is for costs many
  times the write itself on every run — a log restored, a tree scanned — and no run of twenty-one is
  fast with that in it.
* What a *run* of writes takes, per write, against the fastest in-place create: the same measurement
  found that adding a relation took over half a second written in place — every "is this end an
  enterprise entity" recomputed the scope of every entity by reading the workspace configuration from
  disk, and the runtime catalogs were rebuilt for each relation.
"""

from __future__ import annotations

import shutil
import time
from collections.abc import Callable
from pathlib import Path

import pytest

from src.infrastructure import app_bootstrap
from src.infrastructure.mcp import mcp_artifact_server as mcp
from src.infrastructure.write.artifact_write.single_write import written_in_place

SELF_MODEL = Path(__file__).resolve().parents[2] / "engagements" / "ENG-ARCH-REPO" / "architecture-repository"
#: What publishing through a transaction may add to the fastest single write: this many times the same
#: write made in place. Measured 1.5 to 1.9 on a developer machine and 1.1 to 3.1 on a CI runner under
#: coverage; the version that restored the log and scanned the tree on every write added 13.
ADDED_SHARE = 4.0
#: …and never less than this, so that a write too fast to measure against is not held to noise.
ADDED_FLOOR_SECONDS = 0.025
#: A run of single writes, as an agent that does not batch makes them: what each may take on average, as
#: a multiple of the fastest in-place create. About 3 on both machines; the defect was past 50.
RUN_LENGTH, RUN_SHARE = 100, 8.0
#: …and never less than this per write, for the same reason as the floor above.
RUN_FLOOR_SECONDS = 0.050
_ROUNDS = 21
INFLUENCE = "archimate-influence"
_ADR = "## Context\n\nContext.\n\n## Decision\n\nDecision.\n\n## Consequences\n\nConsequences.\n"


@pytest.fixture(scope="module")
def repo(tmp_path_factory: pytest.TempPathFactory) -> Path:
    root = tmp_path_factory.mktemp("self-model") / "engagements" / "ENG-P" / "architecture-repository"
    shutil.copytree(SELF_MODEL, root, ignore=shutil.ignore_patterns(".git", "transactions"))
    # One write first: the index of the copy is built by it, and is not what is measured.
    assert _create(root, "warm up")["wrote"]
    return root


def _create(repo: Path, name: str) -> dict[str, object]:
    return mcp.artifact_create_entity(artifact_type="value", name=name, dry_run=False, repo_root=str(repo))


def _timed(act: Callable[[], dict[str, object]]) -> float:
    started = time.perf_counter()
    answer = act()
    elapsed = time.perf_counter() - started
    assert answer.get("wrote"), answer
    return elapsed


def _fastest(repo: Path, kind: str) -> tuple[float, float]:
    """The fastest of `_ROUNDS` writes of `kind`, through a transaction and in place, taken alternately."""
    staged, in_place = [], []
    for number in range(_ROUNDS):
        for times, mode in ((staged, "tx"), (in_place, "ip")):
            label = f"{kind} {mode} {number} {time.time_ns()}"
            if mode == "ip":
                with written_in_place():
                    times.append(_one(repo, kind, label))
            else:
                times.append(_one(repo, kind, label))
    return min(staged), min(in_place)


def _one(repo: Path, kind: str, label: str) -> float:
    """Time one write of `kind`; whatever it needs first is made in place and not timed."""
    if kind == "create entity":
        return _timed(lambda: _create(repo, label))
    if "document" in kind:
        def document() -> dict[str, object]:
            return mcp.artifact_create_document(
                doc_type="adr", title=label, body=_ADR, dry_run=False, repo_root=str(repo))

        if kind == "create document":
            return _timed(document)
        with written_in_place():
            made = str(document()["artifact_id"])
        return _timed(lambda: mcp.artifact_edit_document(
            artifact_id=made, title=f"{label} retitled", dry_run=False, repo_root=str(repo)))
    with written_in_place():
        subject = str(_create(repo, label)["artifact_id"])
        other = str(_create(repo, f"{label} other")["artifact_id"]) if "relation" in kind else ""
        if kind in ("edit relation", "remove relation"):
            assert mcp.artifact_add_connection(
                source_entity=subject, connection_type=INFLUENCE, target_entity=other, dry_run=False,
                repo_root=str(repo),
            )["wrote"]
    match kind:
        case "edit entity":
            return _timed(lambda: mcp.artifact_edit_entity(
                artifact_id=subject, summary="described", dry_run=False, repo_root=str(repo)))
        case "delete entity":
            return _timed(lambda: mcp.artifact_delete_entity(artifact_id=subject, dry_run=False, repo_root=str(repo)))
        case "add relation":
            return _timed(lambda: mcp.artifact_add_connection(
                source_entity=subject, connection_type=INFLUENCE, target_entity=other, dry_run=False,
                repo_root=str(repo)))
        case "edit relation":
            return _timed(lambda: mcp.artifact_edit_connection(
                source_entity=subject, target_entity=other, connection_type=INFLUENCE, description="described",
                dry_run=False, repo_root=str(repo)))
        case "remove relation":
            return _timed(lambda: mcp.artifact_edit_connection(
                source_entity=subject, target_entity=other, connection_type=INFLUENCE, operation="remove",
                dry_run=False, repo_root=str(repo)))
    raise AssertionError(kind)


@pytest.mark.parametrize("kind", [
    "create entity", "edit entity", "delete entity", "add relation", "edit relation", "remove relation",
    "create document", "edit document",
])
def test_a_transaction_adds_little_to_one_write(repo: Path, kind: str) -> None:
    staged, in_place = _fastest(repo, kind)

    added, allowed = staged - in_place, max(ADDED_FLOOR_SECONDS, ADDED_SHARE * in_place)
    measured = f"{kind}: {staged * 1000:.1f} ms through a transaction, {in_place * 1000:.1f} ms in place"
    assert added <= allowed, f"{measured} — {added * 1000:.1f} ms added, {allowed * 1000:.0f} ms allowed"


def test_a_run_of_single_writes_stays_within_its_budget(repo: Path) -> None:
    _, in_place = _fastest(repo, "create entity")
    started = time.perf_counter()
    for number in range(RUN_LENGTH):
        assert _create(repo, f"run {number} {time.time_ns()}")["wrote"]
    each = (time.perf_counter() - started) / RUN_LENGTH

    allowed = max(RUN_FLOOR_SECONDS, RUN_SHARE * in_place)
    assert each <= allowed, (
        f"{RUN_LENGTH} single writes took {each * 1000:.1f} ms each; {in_place * 1000:.1f} ms in place, "
        f"{allowed * 1000:.0f} ms allowed"
    )


_KINDS = [
    "create entity", "edit entity", "delete entity", "add relation", "edit relation", "remove relation",
    "create document", "edit document",
]


@pytest.mark.parametrize("kind", _KINDS)
def test_no_single_write_builds_the_runtime_catalogs_again(
    repo: Path, kind: str, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The process holds its catalogs. Building them re-reads every ontology and viewpoint declaration
    from disk, and adding a relation did that each time — 40 ms that a budget on the whole write is too
    coarse to see. Counted, not timed."""
    _one(repo, kind, f"{kind} first {time.time_ns()}")  # whatever is built once is built by now
    built: list[int] = []
    build = app_bootstrap.build_runtime_catalogs

    def counting(*given: object, **named: object) -> object:
        built.append(1)
        return build(*given, **named)  # type: ignore[arg-type]

    monkeypatch.setattr(app_bootstrap, "build_runtime_catalogs", counting)

    _one(repo, kind, f"{kind} counted {time.time_ns()}")

    assert built == [], f"{kind} built the runtime catalogs {len(built)} time(s)"


@pytest.mark.parametrize("kind", ["create entity", "edit entity", "add relation", "create document", "edit document"])
def test_a_stage_takes_the_configuration_and_what_the_write_names_not_the_repository(
    repo: Path, kind: str, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A transaction's stage holds copies. What it copies is the repository's configuration and the files
    the write names — a number that does not grow with the repository. Copying what it merely *lists*
    would make every write cost the size of the model."""
    from src.infrastructure.write.artifact_write import staged_workspace  # noqa: PLC0415

    configuration = sum(
        1 for path in (repo / ".arch-repo").rglob("*") if path.is_file() and "transactions" not in path.parts
    )
    in_the_repository = sum(1 for _ in repo.rglob("*.md"))
    copied: list[Path] = []
    copy = staged_workspace.shutil.copy2

    def counting(source: Path, destination: Path, **named: object) -> object:
        copied.append(Path(source))
        return copy(source, destination, **named)  # type: ignore[arg-type]

    _one(repo, kind, f"{kind} uncounted {time.time_ns()}")
    monkeypatch.setattr(staged_workspace.shutil, "copy2", counting)

    _one(repo, kind, f"{kind} counted {time.time_ns()}")

    assert in_the_repository > 1000, "the fixture is the self-model, or this says nothing"
    assert len(copied) <= configuration + 12, (
        f"{kind} copied {len(copied)} files into its stage; the configuration is {configuration} of them"
    )
