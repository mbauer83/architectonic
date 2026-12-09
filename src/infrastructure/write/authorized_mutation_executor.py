"""Concrete AuthorizedMutationExecutor.

Composes the shared single-worker write queue with the workspace mutation gate:

    authorize (fresh snapshot) → ONE queue submission → fresh re-check inside the
    worker → gate acquired exactly once → execute the operation.

Every job carries who it runs for. The acting principal is read where the job is submitted — a
submission for nobody is refused there — and how its commits are attributed is resolved at that moment.
Both travel with the job as its own fields, as does the catalogue operation it performs; the worker
binds them around the operation and unbinds them after, so a job never runs as whoever the worker served
last. So do the scopes the submitter reads and writes with, and the engagement the request addressed:
what the job may see and change is what its submitter could when they asked, in the engagement they
asked about.

Handlers migrated onto this executor surrender their own queue/gate wrapping —
the executor owns the single submission; nested submission to the single-worker
queue deadlocks and is therefore forbidden by construction, not convention.
"""

from __future__ import annotations

from collections.abc import Callable
from concurrent.futures import Future
from typing import Protocol, TypeVar

from src.application.access.acting import CommitAttribution, acting_as, acting_principal
from src.application.addressed_engagement import addressed_engagement, addressing
from src.application.artifacts.visibility import reader_scope, reading_with, writer_scope, writing_with
from src.application.mutation_authorization import (
    AuthorizationSnapshot,
    AuthorizationSnapshotProvider,
    MutationDenied,
    MutationRejected,
    MutationRequest,
)
from src.application.mutation_policy import authorize
from src.application.write_journal import performing
from src.config.workspace_paths import using_served_roots
from src.domain.identity.principal import Principal
from src.infrastructure.workspace.mutation_gate import WorkspaceMutationGate

_T = TypeVar("_T")


class SerializedSubmitter(Protocol):
    """Submission port of the shared single-worker write queue: every job is submitted with its principal."""

    def __call__(self, operation_name: str, principal: Principal, operation: Callable[[], _T]) -> Future[_T]: ...


def _attributed_to_the_service(_principal: Principal) -> CommitAttribution | None:
    return None


class AuthorizedMutationExecutor:
    """The only path by which an interface executes an architecture-repository mutation."""

    def __init__(
        self,
        snapshots: AuthorizationSnapshotProvider,
        *,
        submitter: SerializedSubmitter,
        gate: WorkspaceMutationGate,
        attribution: Callable[[Principal], CommitAttribution | None] = _attributed_to_the_service,
    ) -> None:
        self._snapshots = snapshots
        self._submitter = submitter
        self._gate = gate
        self._attribution = attribution

    @property
    def snapshot_provider(self) -> AuthorizationSnapshotProvider:
        """The provider composing fresh per-operation snapshots — status read models
        consume the SAME source of authority the executor enforces."""
        return self._snapshots

    def _authorize_or_raise(self, request: MutationRequest) -> AuthorizationSnapshot:
        snapshot = self._snapshots.snapshot()
        decision = authorize(snapshot, request)
        if isinstance(decision, MutationDenied):
            raise MutationRejected(decision)
        return snapshot

    def submit(
        self, request: MutationRequest, operation: Callable[[], _T], *, operation_name: str,
        operation_id: str | None = None,
    ) -> Future[_T]:
        """Authorize now, then submit once; the worker re-checks a fresh snapshot
        and holds the write gate for exactly the duration of the operation.

        Raises `NoActingPrincipal` where the submission is made for nobody."""
        actor = acting_principal()
        attribution = self._attribution(actor)
        reads, writes, engagement = reader_scope(), writer_scope(), addressed_engagement()
        self._authorize_or_raise(request)

        def _authorized_and_gated() -> _T:
            # The engagement first: the fresh snapshot the worker re-checks is that engagement's.
            with addressing(engagement):
                snapshot = self._authorize_or_raise(request)
                with (
                    self._gate.writing(), acting_as(actor, attribution), performing(operation_id or operation_name),
                    reading_with(lambda: reads), writing_with(lambda: writes),
                    using_served_roots(
                        engagement_root=snapshot.engagement_root, enterprise_root=snapshot.enterprise_root,
                    ),
                ):
                    return operation()

        return self._submitter(operation_name, actor, _authorized_and_gated)

    def run(
        self, request: MutationRequest, operation: Callable[[], _T], *, operation_name: str,
        operation_id: str | None = None,
    ) -> _T:
        return self.submit(request, operation, operation_name=operation_name, operation_id=operation_id).result()


def build_workspace_mutation_executor(
    snapshots: AuthorizationSnapshotProvider,
    *,
    attribution: Callable[[Principal], CommitAttribution | None] = _attributed_to_the_service,
) -> AuthorizedMutationExecutor:
    """Compose the executor over the process-wide write queue and workspace gate.

    Call only from composition roots.
    """
    from src.infrastructure.mcp.artifact_mcp.write_queue import submit_serialized  # noqa: PLC0415
    from src.infrastructure.workspace.mutation_gate import get_workspace_gate  # noqa: PLC0415

    def _submitter(operation_name: str, principal: Principal, operation: Callable[[], _T]) -> Future[_T]:
        return submit_serialized(operation_name, principal, operation)

    return AuthorizedMutationExecutor(
        snapshots, submitter=_submitter, gate=get_workspace_gate(), attribution=attribution,
    )
