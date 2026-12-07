"""A queued write carries its principal, and its commit is attributed to them (acceptance 1.7, 1.9; C15, SC14).

Old behaviour: the write queue knew no principal, and every commit was authored by the service identity.
"""

from __future__ import annotations

import subprocess
import threading
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from pathlib import Path
from typing import Any

import pytest

from src.application.access.acting import (
    CommitAttribution,
    NoActingPrincipal,
    acting_as,
    acting_principal,
    serve_accounts_only,
    serve_the_local_owner,
)
from src.application.mutation_authorization import (
    AuthorizationSnapshot,
    MutationRequest,
    RepositoryWrite,
    SyncHealth,
)
from src.config.git_identity import load_service_git_identity
from src.domain.identity.principal import LOCAL_USER, Principal, PrincipalId, SessionCredential, TokenCredential
from src.domain.identity.token_scope import TokenScope
from src.infrastructure.git._git_command import commit_with_identity
from src.infrastructure.workspace.mutation_gate import WorkspaceMutationGate
from src.infrastructure.write.authorized_mutation_executor import AuthorizedMutationExecutor

_ADA = Principal(PrincipalId("usr_ada"), SessionCredential("ses_1"))
_GRACE = Principal(
    PrincipalId("usr_grace"),
    TokenCredential("tok_1", "laptop agent", TokenScope(engagements=frozenset({"ENG-A"}), write=True)),
)
_ATTRIBUTIONS = {
    _ADA.id: CommitAttribution("Ada Lovelace", "ada@example.org", "ada", "ada"),
    _GRACE.id: CommitAttribution("Grace Hopper", "grace@example.org", 'grace via token "laptop agent"', "grace"),
}


class _Snapshots:
    def __init__(self, root: Path) -> None:
        self._root = root

    def snapshot(self) -> AuthorizationSnapshot:
        return AuthorizationSnapshot(
            engagement_root=self._root, enterprise_root=None, admin_mode=False, read_only=False, gate_block=None,
            sync_health=SyncHealth(),
        )


@pytest.fixture
def repository(tmp_path: Path) -> Path:
    root = tmp_path / "repo"
    root.mkdir()
    subprocess.run(["git", "init", "-q", "-b", "main", str(root)], check=True)
    return root


@pytest.fixture
def executor(repository: Path):  # type: ignore[no-untyped-def]
    worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="test-write-queue")

    def submit(_name: str, _principal: Principal, operation: Callable[[], Any]) -> Future[Any]:
        return worker.submit(operation)

    yield AuthorizedMutationExecutor(
        _Snapshots(repository), submitter=submit, gate=WorkspaceMutationGate(),
        attribution=lambda principal: _ATTRIBUTIONS.get(principal.id),
    )
    worker.shutdown(wait=True)


def _write_and_commit(repository: Path, name: str) -> Principal:
    (repository / f"{name}.md").write_text(name)
    subprocess.run(["git", "-C", str(repository), "add", "-A"], check=True)
    code, _out, error = commit_with_identity(repository, f"change {name}")
    assert code == 0, error
    return acting_principal()


def _log(repository: Path) -> list[dict[str, str]]:
    fields = "%s%x1f%an%x1f%ae%x1f%cn%x1f%ce%x1f%(trailers:key=Requested-by,valueonly,separator=%x20)"
    out = subprocess.run(
        ["git", "-C", str(repository), "log", f"--format={fields}"], check=True, capture_output=True, text=True,
    ).stdout
    keys = ("subject", "author", "author_email", "committer", "committer_email", "requested_by")
    return [dict(zip(keys, line.split("\x1f"), strict=True)) for line in out.splitlines() if line]


def _request(repository: Path) -> MutationRequest:
    return MutationRequest("engagement_authoring", RepositoryWrite(repository))


@pytest.mark.verifies("REQ@1796315253.1C92wEY")
def test_two_principals_interleaved_through_the_queue_each_get_their_own_author_and_trailer(
    repository: Path, executor: AuthorizedMutationExecutor,
) -> None:
    futures: list[tuple[Principal, Future[Principal]]] = []
    lock = threading.Lock()

    def submit_as(principal: Principal, index: int) -> None:
        with acting_as(principal):
            future = executor.submit(
                _request(repository), lambda: _write_and_commit(repository, f"{principal.id}-{index}"),
                operation_name="write",
            )
        with lock:
            futures.append((principal, future))

    threads = [
        threading.Thread(target=submit_as, args=(principal, index))
        for index in range(12) for principal in (_ADA, _GRACE)
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)

    assert all(future.result(timeout=30) == principal for principal, future in futures), (
        "each job ran as the principal that submitted it"
    )
    service = load_service_git_identity()
    commits = _log(repository)
    assert len(commits) == 24
    for commit in commits:
        owner = "usr_ada" if "usr_ada" in commit["subject"] else "usr_grace"
        attribution = _ATTRIBUTIONS[PrincipalId(owner)]
        assert (commit["author"], commit["author_email"]) == (attribution.author_name, attribution.author_email)
        assert commit["requested_by"] == attribution.requested_by
        assert (commit["committer"], commit["committer_email"]) == (service.name, service.email)


def test_a_token_write_names_the_token_in_its_trailer(repository: Path, executor: AuthorizedMutationExecutor) -> None:
    with acting_as(_GRACE):
        executor.run(_request(repository), lambda: _write_and_commit(repository, "one"), operation_name="write")

    (commit,) = _log(repository)
    assert commit["requested_by"] == 'grace via token "laptop agent"'
    assert commit["author"] == "Grace Hopper"


def test_the_worker_does_not_keep_the_last_jobs_principal(
    repository: Path, executor: AuthorizedMutationExecutor,
) -> None:
    with acting_as(_ADA):
        executor.run(_request(repository), lambda: _write_and_commit(repository, "ada"), operation_name="write")
    with acting_as(LOCAL_USER):
        ran_as = executor.run(
            _request(repository), lambda: _write_and_commit(repository, "local"), operation_name="write",
        )

    local, ada = _log(repository)
    service = load_service_git_identity()
    assert ran_as == LOCAL_USER
    assert ada["author"] == "Ada Lovelace"
    assert (local["author"], local["requested_by"]) == (service.name, "")


def test_a_job_for_nobody_is_refused_where_it_is_submitted(
    repository: Path, executor: AuthorizedMutationExecutor,
) -> None:
    ran: list[str] = []
    serve_accounts_only()
    try:
        with pytest.raises(NoActingPrincipal):
            executor.submit(_request(repository), lambda: ran.append("ran"), operation_name="write")
    finally:
        serve_the_local_owner()

    assert ran == []
    assert _log_or_empty(repository) == []


def _log_or_empty(repository: Path) -> list[dict[str, str]]:
    head = subprocess.run(["git", "-C", str(repository), "rev-parse", "-q", "--verify", "HEAD"], capture_output=True)
    return _log(repository) if head.returncode == 0 else []


def test_a_single_user_process_commits_as_the_service_with_no_trailer(
    repository: Path, executor: AuthorizedMutationExecutor,
) -> None:
    """Acceptance 1.8, 1.9: `auth.mode: none` keeps today's author."""
    executor.run(_request(repository), lambda: _write_and_commit(repository, "one"), operation_name="write")

    (commit,) = _log(repository)
    service = load_service_git_identity()
    assert (commit["author"], commit["author_email"]) == (service.name, service.email)
    assert commit["requested_by"] == ""


class TestWhatAnAccountIsAttributedAs:
    def test_a_session_and_a_token_of_one_account(self, tmp_path: Path) -> None:
        from src.application.identity.tokens import mint_token, principal_of_token
        from tests.support.access_fixtures import serving_accounts
        from tests.support.identity_fixtures import NOW, account

        served = serving_accounts(tmp_path)
        ada = account(served.identity, "ada")
        scope = TokenScope(engagements=frozenset({"ENG-A"}), write=True)
        minted = mint_token(served.identity, ada.id, name='lap"top\nSigned-off-by: someone', scope=scope, now=NOW)
        by_token = principal_of_token(served.identity, minted.text, source=None, now=NOW)
        assert by_token is not None

        in_session = served.access.attribution_of(Principal(ada.id, SessionCredential("ses_1")))
        through_token = served.access.attribution_of(by_token)

        assert in_session == CommitAttribution("Ada", "ada@example.org", "ada", "ada")
        assert through_token is not None
        assert through_token.requested_by == "ada via token \"lap'top Signed-off-by: someone\""
        assert through_token.account == "ada", "the account alone, whatever carried the request"
        assert "\n" not in through_token.requested_by

    def test_an_account_without_an_address_gets_one_that_names_nobody(self, tmp_path: Path) -> None:
        from src.application.identity.accounts import create_account
        from tests.support.access_fixtures import serving_accounts
        from tests.support.identity_fixtures import NOW, PASSWORD

        served = serving_accounts(tmp_path)
        plain = create_account(served.identity, login="plain", password=PASSWORD, actor="test", now=NOW)

        attribution = served.access.attribution_of(Principal(plain.id, SessionCredential("ses_1")))

        assert attribution == CommitAttribution("plain", f"{plain.id}@localhost", "plain", "plain")

    def test_the_local_owner_and_the_servers_own_work_are_the_service(self, tmp_path: Path) -> None:
        from src.domain.identity.principal import SYSTEM
        from tests.support.access_fixtures import serving_accounts

        served = serving_accounts(tmp_path)

        assert served.access.attribution_of(LOCAL_USER) is None
        assert served.access.attribution_of(SYSTEM) is None


@pytest.mark.verifies("REQ@1796315253.GvnkDiA")
class TestTheScopesTravelWithTheJob:
    """[4.6] The worker is another thread, where nothing is bound: what a job may see and change is carried
    with it, as who it acts for is."""

    def test_a_job_reads_and_writes_with_its_submitters_scopes(
        self, repository: Path, executor: AuthorizedMutationExecutor,
    ) -> None:
        from src.application.artifacts.visibility import (
            NOTHING,
            Readable,
            VisibilityScope,
            reader_scope,
            reading_with,
            writer_scope,
            writing_with,
        )

        sees = VisibilityScope.of((Readable("engagement", "entity", frozenset({"open"})),))

        with acting_as(_ADA), reading_with(lambda: sees), writing_with(lambda: NOTHING):
            job = executor.submit(
                _request(repository), lambda: (reader_scope(), writer_scope()), operation_name="write",
            )

        assert job.result(timeout=30) == (sees, NOTHING)

    def test_the_next_job_does_not_inherit_them(
        self, repository: Path, executor: AuthorizedMutationExecutor,
    ) -> None:
        from src.application.artifacts.visibility import NOTHING, reader_scope, reading_with, writer_scope, writing_with

        with acting_as(_ADA), reading_with(lambda: NOTHING), writing_with(lambda: NOTHING):
            executor.submit(_request(repository), lambda: None, operation_name="write").result(timeout=30)
        with acting_as(_GRACE):
            after = executor.submit(
                _request(repository), lambda: (reader_scope(), writer_scope()), operation_name="write",
            ).result(timeout=30)

        assert after[0].is_unrestricted and after[1].is_unrestricted

    def test_a_job_is_about_the_engagement_its_submitter_addressed(
        self, repository: Path, executor: AuthorizedMutationExecutor,
    ) -> None:
        from src.application.addressed_engagement import addressed_engagement, addressing

        def submit_for(name: str | None) -> Future[str | None]:
            with acting_as(_ADA), addressing(name):
                return executor.submit(_request(repository), addressed_engagement, operation_name="write")

        jobs = [submit_for(name) for name in ("ENG-A", "ENG-B", None, "ENG-A")]

        assert [job.result(timeout=30) for job in jobs] == ["ENG-A", "ENG-B", None, "ENG-A"]

    def test_a_job_performs_the_catalogue_operation_it_was_submitted_for(
        self, repository: Path, executor: AuthorizedMutationExecutor,
    ) -> None:
        """What its journalled writes name; where an interface gives no catalogue id, its operation name."""
        from src.application.write_journal import performed_operation

        with acting_as(_ADA):
            named = executor.submit(
                _request(repository), performed_operation, operation_name="handler",
                operation_id="entities_delete_entity",
            )
            unnamed = executor.submit(_request(repository), performed_operation, operation_name="handler")

        assert (named.result(timeout=30), unnamed.result(timeout=30)) == ("entities_delete_entity", "handler")
        assert performed_operation() is None, "and it is bound for the job only"
