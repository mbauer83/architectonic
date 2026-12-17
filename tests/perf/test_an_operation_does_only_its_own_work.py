"""Each main operation does the work it is for, and not a pass over the whole repository.

A diagram save once built a fresh index of its staging tree to look up how each element is named in the
picture — 2.2 s of every save on the self-model, more on a larger repository — and no gate saw it: the
only timing gate covered eight kinds of entity, relation and document write, and the browser suite
asserts outcomes, not durations. A budget in milliseconds is a statement about the machine; what an
operation *does* is not. So these count the work — indexes built or refreshed, files copied into a
stage, pictures drawn, catalogs built, directory walks over the repository — on a copy of the
self-model, where every one of those costs grows with the repository.

The expectations, each a test below:

* no write or read builds or refreshes an index — of a stage or of the repository — except an explicit
  reindex;
* a write copies into its stage what it writes and the repository's configuration, not what it reads;
* a diagram save draws its picture at most once, plus the check of the stored copy;
* no request builds the runtime catalogs again;
* no request walks the repository's directories.

Where an operation is known to break one, the test is a strict xfail naming the cause, so that the fix
turns it into a failure that asks for the mark to go.
"""

from __future__ import annotations

import os
import random
import shutil
import string
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from src.application.artifacts.repository import ArtifactRepository
from src.application.artifacts.visibility import UNRESTRICTED
from src.domain.repository.frontmatter import parse_frontmatter
from src.infrastructure import app_bootstrap
from src.infrastructure.artifact_index import service, shared_artifact_index
from src.infrastructure.mcp import mcp_artifact_server as mcp
from src.infrastructure.rendering import plantuml_runner
from src.infrastructure.rest.routers import state as s
from src.infrastructure.rest.routers.diagrams.router import router as diagrams_router
from src.infrastructure.write.artifact_write import staged_workspace
from tests.support.api_app import build_api_app
from tests.support.registered_mcp_tools import registered_mcp_tools
from tests.support.rendered_pictures import plantuml_available
from tests.support.rest_state import reset_state_for_test

SELF_MODEL = Path(__file__).resolve().parents[2] / "engagements" / "ENG-ARCH-REPO" / "architecture-repository"
TRANSACTIONS = "/.arch-repo/transactions/"
#: What a stage may copy beyond the repository's configuration: the files a write names. As
#: `test_a_single_write_stays_fast.test_a_stage_takes_the_configuration_and_what_the_write_names_not_the_repository`.
NAMED_FILES = 12

needs_plantuml = pytest.mark.skipif(not plantuml_available(), reason="plantuml.jar not found")


@dataclass
class Work:
    """What one operation did, counted."""

    indexes_built: list[list[str]] = field(default_factory=list)
    indexes_refreshed: list[list[str]] = field(default_factory=list)
    staged_copies: int = 0
    drawings: int = 0
    catalogs_built: int = 0
    walks: list[str] = field(default_factory=list)


@dataclass
class Model:
    repo: Path
    enterprise: Path
    diagram: str
    client: TestClient = field(init=False)


def _token(length: int = 7) -> str:
    return "".join(random.choice(string.ascii_letters + string.digits) for _ in range(length))


@pytest.fixture(scope="module")
def model(tmp_path_factory: pytest.TempPathFactory) -> Model:
    base = tmp_path_factory.mktemp("self-model")
    repo = base / "engagements" / "ENG-P" / "architecture-repository"
    shutil.copytree(SELF_MODEL, repo, ignore=shutil.ignore_patterns(".git", "transactions"))
    enterprise = base / "enterprise-repository"
    (enterprise / "model").mkdir(parents=True)
    (enterprise / ".arch-repo").mkdir()
    shutil.copy(repo / ".arch-repo" / "config.yaml", enterprise / ".arch-repo" / "config.yaml")
    shutil.copytree(repo / ".arch-repo" / "schemata", enterprise / ".arch-repo" / "schemata")
    # One write first: the index of the copy and the catalogs are built by it, and are not what is counted.
    warmed = mcp.artifact_create_entity(artifact_type="value", name="warm up", dry_run=False, repo_root=str(repo))
    assert warmed["wrote"]
    index = shared_artifact_index([repo])
    laid_out = [
        record for record in index.list_diagrams() if record.diagram_type.startswith("archimate")
        and len(((parse_frontmatter(record.path.read_text(encoding="utf-8")).get("layout") or {}).get("elements")
                 or {})) >= 3
    ]
    assert laid_out, "the self-model holds a laid-out ArchiMate diagram, or this says nothing"
    return Model(repo, enterprise, laid_out[0].artifact_id)


@pytest.fixture
def served(model: Model) -> Iterator[Model]:
    """*model*, with the diagrams' REST surface served over it, as the canvas reaches it."""
    s.init_state(ArtifactRepository(shared_artifact_index([model.repo]), scope=UNRESTRICTED), model.repo, None)
    try:
        with TestClient(build_api_app(diagrams_router)) as client:
            model.client = client
            yield model
    finally:
        reset_state_for_test()


@pytest.fixture
def work(monkeypatch: pytest.MonkeyPatch, served: Model) -> Work:
    """Counts from here on, of the work named in the module docstring."""
    counted = Work()
    built, refresh = service.ArtifactIndex.__init__, service.ArtifactIndex.refresh

    def recorded_init(self: service.ArtifactIndex, *args: object, **kwargs: object) -> None:
        built(self, *args, **kwargs)  # type: ignore[arg-type]
        counted.indexes_built.append([str(mount.root) for mount in self.repo_mounts])

    def recorded_refresh(self: service.ArtifactIndex) -> None:
        counted.indexes_refreshed.append([str(mount.root) for mount in self.repo_mounts])
        refresh(self)

    copy = staged_workspace.shutil.copy2

    def counted_copy(source: Path, destination: Path, **named: object) -> object:
        counted.staged_copies += 1
        return copy(source, destination, **named)  # type: ignore[arg-type]

    draw, check = plantuml_runner.PlantUmlRunner.draw, plantuml_runner.PlantUmlRunner.draw_for_check

    def counted_draw(self: plantuml_runner.PlantUmlRunner, *args: object, **kwargs: object) -> object:
        counted.drawings += 1
        return draw(self, *args, **kwargs)  # type: ignore[arg-type]

    def counted_check(self: plantuml_runner.PlantUmlRunner, *args: object, **kwargs: object) -> object:
        counted.drawings += 1
        return check(self, *args, **kwargs)  # type: ignore[arg-type]

    catalogs = app_bootstrap.build_runtime_catalogs

    def counted_catalogs(*args: object, **kwargs: object) -> object:
        counted.catalogs_built += 1
        return catalogs(*args, **kwargs)  # type: ignore[arg-type]

    roots = (str(served.repo), str(served.enterprise))

    def over_the_repository(top: object) -> bool:
        """A walk from a repository's root or one of its top-level directories, or a stage's."""
        text = str(top)
        for root in roots:
            if text.startswith(root):
                rest = [part for part in text[len(root):].split("/") if part]
                if "transactions" in rest and "staged" in rest:
                    rest = rest[rest.index("staged") + 1:]
                return len(rest) <= 1
        return False

    rglob, walk = Path.rglob, os.walk

    def counted_rglob(self: Path, pattern: str, *args: object, **kwargs: object) -> object:
        if over_the_repository(self):
            counted.walks.append(f"rglob {self} {pattern}")
        return rglob(self, pattern, *args, **kwargs)  # type: ignore[arg-type]

    def counted_walk(top: object, *args: object, **kwargs: object) -> object:
        if over_the_repository(top):
            counted.walks.append(f"walk {top}")
        return walk(top, *args, **kwargs)  # type: ignore[arg-type,call-overload]

    monkeypatch.setattr(service.ArtifactIndex, "__init__", recorded_init)
    monkeypatch.setattr(service.ArtifactIndex, "refresh", recorded_refresh)
    monkeypatch.setattr(staged_workspace.shutil, "copy2", counted_copy)
    monkeypatch.setattr(plantuml_runner.PlantUmlRunner, "draw", counted_draw)
    monkeypatch.setattr(plantuml_runner.PlantUmlRunner, "draw_for_check", counted_check)
    for module in (app_bootstrap, *_importers_of_build_runtime_catalogs()):
        monkeypatch.setattr(module, "build_runtime_catalogs", counted_catalogs)
    monkeypatch.setattr(Path, "rglob", counted_rglob)
    monkeypatch.setattr(os, "walk", counted_walk)
    return counted


def _importers_of_build_runtime_catalogs() -> list[object]:
    import sys  # noqa: PLC0415

    return [module for module in list(sys.modules.values())
            if module is not app_bootstrap and getattr(module, "build_runtime_catalogs", None)
            is app_bootstrap.build_runtime_catalogs]


# ── the operations ──────────────────────────────────────────────────────────────────────────────────────

def _stored(model: Model) -> dict[str, object]:
    detail = model.client.get(f"/api/diagrams/{model.diagram}")
    assert detail.status_code == 200, detail.text
    return detail.json()


def _composition(detail: dict[str, object]) -> dict[str, object]:
    body = {key: detail[key] for key in ("diagram_type", "name")}
    body["entity_ids"] = detail["entity_ids_used"]
    body["connection_ids"] = detail.get("connection_ids_used") or []
    if detail.get("authored_groupings"):
        body["authored_groupings"] = detail["authored_groupings"]
    return body


def _nudged(detail: dict[str, object], key: str | None = None) -> dict[str, object]:
    """A layout patch moving one placed element four units, stated against where it is."""
    elements = detail["layout"]["elements"]  # type: ignore[index]
    key = key or sorted(elements)[0]
    was = elements[key]
    return {"elements": {key: {"value": {"x": was["x"] + (4 if was["x"] % 8 == 0 else -4), "y": was["y"]},
                               "based_on": was}}}


def _written(answer: object) -> dict[str, object]:
    if hasattr(answer, "status_code"):
        assert answer.status_code == 200, answer.text  # type: ignore[attr-defined]
        answer = answer.json()  # type: ignore[attr-defined]
    assert isinstance(answer, dict) and answer.get("wrote") is True, str(answer)[:2000]
    return answer


def _save_layout(model: Model) -> object:
    detail = _stored(model)
    return model.client.put(f"/api/diagrams/{model.diagram}", json={
        **_composition(detail), "layout_patch": _nudged(detail), "dry_run": False})


def _patch_layout(model: Model) -> object:
    return model.client.patch(f"/api/diagrams/{model.diagram}/layout",
                              json={"patch": _nudged(_stored(model)), "dry_run": False})


def _arrange(model: Model) -> object:
    keys = sorted(_stored(model)["layout"]["elements"])[:2]  # type: ignore[index]
    edge = random.choice(["top", "bottom", "left", "right"])
    return model.client.post(f"/api/diagrams/{model.diagram}/layout/arrange", json={
        "intents": [{"intent": "align", "keys": keys, "edge": edge}], "dry_run": False})


def _mcp_replace(model: Model) -> object:
    from src.infrastructure.diagram_composition import DiagramReplacement  # noqa: PLC0415
    from src.infrastructure.mcp.artifact_mcp.layout_tools import artifact_replace_diagram  # noqa: PLC0415

    detail = _stored(model)
    return artifact_replace_diagram(artifact_id=model.diagram, replacement=DiagramReplacement(
        **_composition(detail), layout_patch=_nudged(detail), dry_run=False), repo_root=str(model.repo))


def _mcp_arrange(model: Model) -> object:
    from src.infrastructure.diagram_layout_wire import LayoutPatch  # noqa: PLC0415
    from src.infrastructure.mcp.artifact_mcp.layout_tools import artifact_arrange_diagram  # noqa: PLC0415

    return artifact_arrange_diagram(artifact_id=model.diagram, patch=LayoutPatch.model_validate(
        _nudged(_stored(model))), dry_run=False, repo_root=str(model.repo))


def _membership(model: Model) -> object:
    """Take the last member off, or put it back: what the canvas's Save sends after a remove or an add."""
    detail = _stored(model)
    members = list(detail["entity_ids_used"])  # type: ignore[arg-type]
    dropped = getattr(model, "_dropped", None)
    if dropped is None:
        dropped = members[-1]
        members.remove(dropped)
        connections = [one for one in detail["connection_ids_used"] if dropped.rsplit(".", 1)[0] not in one]  # type: ignore[union-attr]
        model._dropped = dropped  # type: ignore[attr-defined]
    else:
        members.append(dropped)
        connections = detail["connection_ids_used"]
        model._dropped = None  # type: ignore[attr-defined]
    return model.client.put(f"/api/diagrams/{model.diagram}", json={
        **_composition(detail), "entity_ids": members, "connection_ids": connections, "dry_run": False})


def _canvas_create(model: Model) -> object:
    detail = _stored(model)
    slug = _token(6).lower()
    created = f"ROL@1790000000.{_token()}.created-{slug}"
    return model.client.put(f"/api/diagrams/{model.diagram}", json={
        **_composition(detail), "entity_ids": [*detail["entity_ids_used"], created],  # type: ignore[list-item]
        "commands": [{"op": "model.element.create", "artifact_id": created, "name": f"Created {slug}",
                      "group": "uncategorized", "summary": "Made on the canvas."}],
        "layout_patch": {"elements": {created.rsplit(".", 1)[0]: {"value": {"x": 1400, "y": 80}}}},
        "dry_run": False})


def _bulk_create(model: Model) -> object:
    from src.infrastructure.mcp.artifact_mcp.bulk.write import artifact_bulk_write  # noqa: PLC0415

    answer = artifact_bulk_write(dry_run=False, repo_root=str(model.repo), items=[
        {"op": "create_entity", "artifact_type": "value", "name": f"Bulk {_token(5)} {number}"} for number in range(2)])
    assert answer.get("wrote") or answer.get("applied") or answer.get("ok", True), answer
    return {"wrote": True}


SAVES: dict[str, Callable[[Model], object]] = {
    "PUT layout": _save_layout, "PATCH layout": _patch_layout, "arrange": _arrange,
    "MCP replace": _mcp_replace, "MCP arrange": _mcp_arrange, "PUT membership": _membership,
}


def _counted(model: Model, work: Work, operation: Callable[[Model], object]) -> Work:
    """*operation* once uncounted — whatever is built once is built — and once counted."""
    _written(operation(model))
    for name in vars(work):
        value = getattr(work, name)
        if isinstance(value, list):
            value.clear()
        else:
            setattr(work, name, 0)
    _written(operation(model))
    return work


def _stages(roots: list[list[str]]) -> list[list[str]]:
    return [one for one in roots if any(TRANSACTIONS in root for root in one)]


def _configuration(repo: Path) -> int:
    return sum(1 for path in (repo / ".arch-repo").rglob("*") if path.is_file() and "transactions" not in path.parts)


# ── the expectations ────────────────────────────────────────────────────────────────────────────────────

@needs_plantuml
@pytest.mark.parametrize("kind", sorted(SAVES))
def test_a_diagram_save_builds_and_refreshes_no_index(model: Model, work: Work, kind: str) -> None:
    """Regression: every save built an index of its staging tree to name the elements in its picture."""
    counted = _counted(model, work, SAVES[kind])

    assert counted.indexes_built == [], f"{kind} built {counted.indexes_built}"
    assert counted.indexes_refreshed == [], f"{kind} refreshed {counted.indexes_refreshed}"


@needs_plantuml
@pytest.mark.parametrize("kind", sorted(SAVES))
def test_a_diagram_save_draws_once_builds_no_catalogs_and_walks_no_directory(
    model: Model, work: Work, kind: str,
) -> None:
    counted = _counted(model, work, SAVES[kind])

    assert counted.drawings <= 2, f"{kind} drew {counted.drawings} pictures: once, and the stored copy's check"
    assert counted.catalogs_built == 0, f"{kind} built the runtime catalogs {counted.catalogs_built} time(s)"
    assert counted.walks == [], f"{kind} walked {counted.walks}"


@needs_plantuml
@pytest.mark.parametrize("kind", ["PUT layout", "PATCH layout"])
def test_a_diagram_save_copies_into_its_stage_only_what_it_writes(model: Model, work: Work, kind: str) -> None:
    """Regression: a record read through the stage copied the element's file and its outgoing file in, and the
    verifier's alias lookup asks for every element — about 1,100 files per save on the self-model."""
    counted = _counted(model, work, SAVES[kind])

    allowed = _configuration(model.repo) + NAMED_FILES
    assert counted.staged_copies <= allowed, f"{kind} copied {counted.staged_copies} files; {allowed} allowed"


@needs_plantuml
@pytest.mark.parametrize("kind", ["canvas create", "bulk create"])
def test_a_create_in_a_batch_or_a_canvas_save_indexes_no_stage(model: Model, work: Work, kind: str) -> None:
    """Regression: the uniqueness check of a create built and filled an index of the whole staging tree to ask
    whether one random part is taken (~0.9 s on the self-model)."""
    counted = _counted(model, work, _canvas_create if kind == "canvas create" else _bulk_create)

    assert _stages(counted.indexes_built) == [], f"{kind} built {_stages(counted.indexes_built)}"


def test_a_promotion_plan_refreshes_no_index(model: Model, work: Work) -> None:
    """Regression: plan_promotion -> originals_still_held -> engagement_files refreshed the shared engagement
    index, a rescan of the whole repository on every plan, a dry run included (~0.7 s on the self-model)."""
    from src.application.verification.artifact_verifier_registry import ArtifactRegistry  # noqa: PLC0415
    from src.infrastructure.write.artifact_write.promote_to_enterprise import plan_promotion  # noqa: PLC0415

    made = mcp.artifact_create_entity(artifact_type="value", name=f"Promote {_token(5)}", dry_run=False,
                                      repo_root=str(model.repo))
    repo = ArtifactRepository(shared_artifact_index([model.repo]), scope=UNRESTRICTED)
    registry = ArtifactRegistry(shared_artifact_index([model.repo, model.enterprise]))

    def plan(_model: Model) -> dict[str, object]:
        plan_promotion(str(made["artifact_id"]), registry, repo, engagement_root=model.repo,
                       enterprise_root=model.enterprise)
        return {"wrote": True}

    counted = _counted(model, work, plan)

    assert counted.indexes_refreshed == [], f"a promotion plan refreshed {counted.indexes_refreshed}"


@pytest.mark.xfail(strict=True, reason=(
    "edit_entity -> rename_entity_via_m4 -> plan_referrer_rewrites -> _referrer_sources lists every outgoing "
    "file and every document of the repository (staged_workspace.overlay_paths -> rglob over model/ and docs/) "
    "to find what refers to a moved entity, where the index's reverse references name them"))
def test_moving_an_entity_to_another_group_walks_no_directory(model: Model, work: Work) -> None:
    made = str(mcp.artifact_create_entity(artifact_type="value", name=f"Mover {_token(5)}", dry_run=False,
                                          repo_root=str(model.repo))["artifact_id"])
    groups = iter(["platform-core", "uncategorized"] * 2)

    def move(_model: Model) -> dict[str, object]:
        return mcp.artifact_edit_entity(artifact_id=made, group=next(groups), dry_run=False, repo_root=str(model.repo))

    counted = _counted(model, work, move)

    assert counted.walks == [], f"a group move walked {counted.walks}"


@needs_plantuml
def test_the_main_reads_do_no_index_work_and_walk_no_directory(model: Model, work: Work) -> None:
    """The canvas's reads and an agent's: answered from the index the process holds."""
    diagram = model.diagram
    element = next(iter(_stored(model)["entity_ids_used"]))  # type: ignore[call-overload]
    tools = registered_mcp_tools()
    scoped = {"repo_root": str(model.repo), "repo_scope": "engagement"}

    def tool(name: str, *args: object, **kwargs: object) -> Callable[[], object]:
        return lambda: tools[name].fn(*args, **kwargs, **scoped)

    reads: list[Callable[[], object]] = [
        lambda: model.client.get(f"/api/diagrams/{diagram}"),
        lambda: model.client.get(f"/api/diagrams/{diagram}/context"),
        lambda: model.client.get(f"/api/diagrams/{diagram}/layout/geometry"),
        lambda: model.client.get(f"/api/diagrams/{diagram}/svg"),
        tool("artifact_query_read_artifact", element),
        tool("artifact_query_search_artifacts", "diagram"),
        tool("artifact_query_list_artifacts", limit=50),
        tool("artifact_query_find_neighbors", element),
        tool("artifact_query_stats"),
    ]
    for read in reads:
        read()  # whatever is built once is built
    work.indexes_built.clear()
    work.indexes_refreshed.clear()
    work.walks.clear()
    work.catalogs_built = 0

    for read in reads:
        answer = read()
        assert getattr(answer, "status_code", 200) == 200, getattr(answer, "text", answer)

    assert work.indexes_built == [] and work.indexes_refreshed == [], (work.indexes_built, work.indexes_refreshed)
    assert work.catalogs_built == 0
    assert work.walks == [], work.walks


def test_a_viewpoint_execution_derives_the_relationships_once(
    served: Model, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Regression: evaluate_viewpoint -> project_repository derived the relationships twice over nearly the
    same seed, in viewpoint_population_evaluation._resolve_derived_inclusion and again in _select_derived,
    ~2 s each on the self-model. An execution now holds one enumeration per bounds, which every term reads.
    requirements-realization's styling derived again per requirement and per rule, and exceeded the 10 s
    execution budget (504); a requirement the shared search did not decide now gets one search of its own.

    What is held is the work, counted: not the deployment's wall-clock budget, which a shared CI runner at half
    speed breaches on a run that takes 5.6 s here. The budget is lifted for this test so that a slow machine
    cannot fail it and a fast one cannot hide a derivation."""
    from src.domain.relationships import relationship_enumerations as shared  # noqa: PLC0415
    from src.domain.relationships import relationship_reachability as reachability  # noqa: PLC0415
    from src.infrastructure.rest.routers.viewpoints import router as viewpoints_module  # noqa: PLC0415
    from src.infrastructure.rest.routers.viewpoints.router import router as viewpoints_router  # noqa: PLC0415

    enumeration = reachability.RelationshipEnumeration
    derived: list[int] = []

    class Counted(enumeration):  # type: ignore[misc, valid-type]
        def __init__(self, *args: object, **kwargs: object) -> None:
            derived.append(1)
            super().__init__(*args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(reachability, "RelationshipEnumeration", Counted)
    monkeypatch.setattr(shared, "RelationshipEnumeration", Counted)
    monkeypatch.setattr(viewpoints_module, "viewpoints_execution_timeout_seconds", lambda: 600.0)
    with TestClient(build_api_app(viewpoints_router)) as client:
        answer = client.post("/api/viewpoints/execute", json={"slug": "business-technology-support"})
        assert answer.status_code == 200, answer.text
        assert len(derived) <= 1, f"one execution derived the relationships {len(derived)} times"
        before = len(derived)
        answer = client.post("/api/viewpoints/execute", json={"slug": "requirements-realization"})

    assert answer.status_code == 200, answer.text
    styled = len(answer.json()["entities"])
    searches = len(derived) - before
    # One shared search, and one of its own for each requirement it left undecided: never one per element
    # styled and per rule, as before.
    assert searches < styled, f"styling {styled} elements derived the relationships {searches} times"
