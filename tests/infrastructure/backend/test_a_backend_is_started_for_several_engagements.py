"""One backend is started for several engagements of the workspace, each reached at its own address. [4b.1]

`--engagement NAME` names an engagement the workspace configuration declares, to be served beside the
root the backend was started on. What is checked here is the start-up's own: which roots that resolves
to and what it refuses, that one write executor authorizes each change against the engagement it is
addressed to, and that the work nobody's request drives — the watchers, the refresh after a pull —
reaches every engagement served.
"""

from __future__ import annotations

import asyncio
from concurrent.futures import Future, ThreadPoolExecutor
from pathlib import Path
from typing import Any

import pytest
import yaml

import src.infrastructure.backend.arch_backend_app as backend_app
from src.application.access.acting import acting_as
from src.application.addressed_engagement import addressing
from src.application.mutation_authorization import (
    AuthorizationSnapshot,
    MutationRejected,
    MutationRequest,
    RepositoryWrite,
    SyncHealth,
)
from src.domain.identity.principal import LOCAL_USER, Principal
from src.infrastructure.backend.server_roots import engagements_also_served
from src.infrastructure.rest.routers import _served
from src.infrastructure.workspace.mutation_gate import WorkspaceMutationGate
from src.infrastructure.write.authorized_mutation_executor import AuthorizedMutationExecutor
from src.infrastructure.write.workspace_authorization import ServedAuthorizationSnapshots


class _Refused(Exception):
    pass


def _refuse(message: str) -> Any:
    raise _Refused(message)


@pytest.fixture
def workspace(tmp_path: Path) -> Path:
    config = {
        "enterprise": {"local": "enterprise-repository"},
        "engagements": {
            "active": "ENG-A",
            "available": {
                "ENG-A": {"local": "engagements/ENG-A/architecture-repository"},
                "ENG-B": {"local": "engagements/ENG-B/architecture-repository"},
            },
        },
    }
    (tmp_path / "arch-workspace.yaml").write_text(yaml.safe_dump(config), encoding="utf-8")
    return tmp_path


class TestWhichEngagementsAStartServes:
    def test_a_declared_engagement_is_served_from_the_root_the_workspace_gives_it(self, workspace: Path) -> None:
        first = workspace / "engagements" / "ENG-A" / "architecture-repository"

        also = engagements_also_served(["ENG-B"], {"ENG-A": first.resolve()}, _refuse, start=workspace)

        assert also == {"ENG-B": (workspace / "engagements" / "ENG-B" / "architecture-repository").resolve()}

    def test_naming_none_serves_only_the_root_it_was_started_on(self, workspace: Path) -> None:
        assert engagements_also_served([], {"ENG-A": workspace}, _refuse, start=workspace) == {}

    def test_a_name_the_workspace_does_not_declare_is_refused(self, workspace: Path) -> None:
        with pytest.raises(_Refused, match="declares no such engagement"):
            engagements_also_served(["ENG-Z"], {}, _refuse, start=workspace)

    @pytest.mark.parametrize("names", [["ENG-A"], ["ENG-B", "ENG-B"]], ids=["the-one-started-on", "named-twice"])
    def test_an_engagement_is_served_once(self, workspace: Path, names: list[str]) -> None:
        first = (workspace / "engagements" / "ENG-A" / "architecture-repository").resolve()

        with pytest.raises(_Refused, match="served already"):
            engagements_also_served(names, {"ENG-A": first}, _refuse, start=workspace)


class _Fixed:
    def __init__(self, root: Path, *, read_only: bool) -> None:
        self._root, self._read_only = root, read_only

    def snapshot(self) -> AuthorizationSnapshot:
        return AuthorizationSnapshot(
            engagement_root=self._root, enterprise_root=None, admin_mode=False, read_only=self._read_only,
            gate_block=None, sync_health=SyncHealth(),
        )


class TestOneExecutorAuthorizesForTheAddressedEngagement:
    @pytest.fixture
    def executor(self, tmp_path: Path):  # type: ignore[no-untyped-def]
        open_, shut = tmp_path / "a", tmp_path / "b"
        providers = {"ENG-A": _Fixed(open_, read_only=False), "ENG-B": _Fixed(shut, read_only=True)}
        for name, root in (("ENG-A", open_), ("ENG-B", shut)):
            _served.serve(_served.ServedEngagement(name, None, root), beside_the_others=True)  # type: ignore[arg-type]

        def current() -> _Fixed | None:
            served = _served.current()
            return providers.get(served.name) if served is not None else None

        worker = ThreadPoolExecutor(max_workers=1)

        def submit(_name: str, _principal: Principal, operation: Any) -> Future[Any]:
            return worker.submit(operation)

        yield AuthorizedMutationExecutor(
            ServedAuthorizationSnapshots(current), submitter=submit, gate=WorkspaceMutationGate(),
        ), open_, shut
        worker.shutdown(wait=True)

    def test_a_change_to_a_writable_engagement_runs_and_one_to_a_read_only_engagement_does_not(
        self, executor: tuple[AuthorizedMutationExecutor, Path, Path],
    ) -> None:
        run, open_, shut = executor

        with acting_as(LOCAL_USER), addressing("ENG-A"):
            made = run.run(MutationRequest("engagement_authoring", RepositoryWrite(open_)), lambda: "made",
                           operation_name="write")
        with acting_as(LOCAL_USER), addressing("ENG-B"), pytest.raises(MutationRejected):
            run.run(MutationRequest("engagement_authoring", RepositoryWrite(shut)), lambda: "made",
                    operation_name="write")

        assert made == "made"

    def test_a_change_addressed_to_one_engagement_cannot_name_anothers_root(
        self, executor: tuple[AuthorizedMutationExecutor, Path, Path],
    ) -> None:
        run, _open, shut = executor

        with acting_as(LOCAL_USER), addressing("ENG-A"), pytest.raises(MutationRejected):
            run.run(MutationRequest("engagement_authoring", RepositoryWrite(shut)), lambda: "made",
                    operation_name="write")

    def test_a_change_addressed_to_no_engagement_is_refused_where_several_are_served(
        self, executor: tuple[AuthorizedMutationExecutor, Path, Path],
    ) -> None:
        run, open_, _shut = executor

        with acting_as(LOCAL_USER), pytest.raises(ValueError, match="no engagement"):
            run.run(MutationRequest("engagement_authoring", RepositoryWrite(open_)), lambda: "made",
                    operation_name="write")


class _Counting:
    def __init__(self) -> None:
        self.refreshed = 0

    def refresh(self) -> None:
        self.refreshed += 1


class TestWorkNoRequestDrives:
    def test_every_engagement_served_is_watched(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        calls: list[dict[str, Any]] = []
        monkeypatch.setattr(backend_app, "auto_start_default_watcher", lambda **kw: calls.append(kw) or {})
        enterprise = tmp_path / "enterprise-repository"
        for name in ("ENG-A", "ENG-B"):
            _served.serve(
                _served.ServedEngagement(name, None, tmp_path / name, enterprise),  # type: ignore[arg-type]
                beside_the_others=True,
            )

        backend_app._watch_the_roots_this_backend_serves()

        assert [Path(call["repo_root"]).name for call in calls] == ["ENG-A", "ENG-B"]
        assert {call["enterprise_root"] for call in calls} == {str(enterprise)}

    def test_a_pull_refreshes_the_engagements_read_over_the_repository_that_moved(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        enterprise = tmp_path / "enterprise-repository"
        repos = {name: _Counting() for name in ("ENG-A", "ENG-B")}
        for name, repo in repos.items():
            _served.serve(
                _served.ServedEngagement(name, repo, tmp_path / name, enterprise),  # type: ignore[arg-type]
                beside_the_others=True,
            )

        asyncio.run(backend_app._on_repo_changed(tmp_path / "ENG-B"))
        after_its_own = {name: repo.refreshed for name, repo in repos.items()}
        asyncio.run(backend_app._on_repo_changed(enterprise))

        assert after_its_own == {"ENG-A": 0, "ENG-B": 1}
        assert {name: repo.refreshed for name, repo in repos.items()} == {"ENG-A": 1, "ENG-B": 2}
