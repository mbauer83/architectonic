"""A job is submitted with the principal it runs as, and a submission without one is refused at the call.

`acting.carried_by` is the one place that says what a job runs as; both queues that run jobs — the shared
`SerialExecutionQueue` and the model write queue — submit through it.
"""

from __future__ import annotations

from typing import Any

import pytest

from src.application.access.acting import JobWithoutPrincipal, acting_principal, carried_by
from src.domain.identity.principal import SYSTEM, ImplicitCredential, Principal, PrincipalId
from src.infrastructure.concurrency.serial_execution_queue import SerialExecutionQueue

_ADA = Principal(PrincipalId("usr_ada"), ImplicitCredential())
_TIMEOUT_S = 10


def _nobody() -> Any:
    """What a call site that forgot the principal passes: nothing that is one."""
    return None


class TestCarriedBy:
    def test_the_job_runs_as_the_principal_it_was_given(self) -> None:
        assert carried_by(_ADA, acting_principal)() == _ADA

    def test_a_job_for_nobody_is_refused_when_it_is_made_not_when_it_runs(self) -> None:
        ran: list[str] = []
        with pytest.raises(JobWithoutPrincipal):
            carried_by(_nobody(), lambda: ran.append("ran"))
        assert ran == []


class TestTheSerialQueue:
    def test_a_job_runs_on_the_worker_as_its_submitter(self) -> None:
        queue = SerialExecutionQueue("test-carried-principal")
        try:
            assert queue.submit(_ADA, acting_principal).result(timeout=_TIMEOUT_S) == _ADA
            assert queue.submit(SYSTEM, acting_principal).result(timeout=_TIMEOUT_S) == SYSTEM
        finally:
            queue.shutdown()

    def test_the_worker_keeps_no_principal_from_the_job_before(self) -> None:
        queue = SerialExecutionQueue("test-carried-principal")
        try:
            queue.run_sync(_ADA, lambda: None)
            assert queue.run_sync(SYSTEM, acting_principal) == SYSTEM
        finally:
            queue.shutdown()

    def test_a_submission_without_a_principal_is_refused_before_anything_is_queued(self) -> None:
        queue = SerialExecutionQueue("test-carried-principal")
        try:
            with pytest.raises(JobWithoutPrincipal):
                queue.submit(_nobody(), lambda: None)
            assert queue.pending() == 0
            assert queue.wait_until_idle(timeout_s=_TIMEOUT_S)
        finally:
            queue.shutdown()


class TestTheModelWriteQueue:
    def test_a_job_runs_on_the_write_worker_as_its_submitter(self) -> None:
        from src.infrastructure.mcp.artifact_mcp.write_queue import shutdown, submit_serialized

        try:
            assert submit_serialized("probe", _ADA, acting_principal).result(timeout=_TIMEOUT_S) == _ADA
        finally:
            shutdown()

    def test_a_submission_without_a_principal_is_refused_before_anything_is_queued(self) -> None:
        from src.infrastructure.artifact_index.coordination import get_write_queue_state_snapshot
        from src.infrastructure.mcp.artifact_mcp.write_queue import shutdown, submit_serialized

        try:
            with pytest.raises(JobWithoutPrincipal):
                submit_serialized("probe", _nobody(), lambda: None)
            assert get_write_queue_state_snapshot()["pending_jobs"] == 0
        finally:
            shutdown()
