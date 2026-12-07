"""The context and access gates shared by security-signal REST routes."""

from __future__ import annotations

from fastapi import status

from src.application.assurance.exposure import AssuranceExposurePolicy, exposure_policy_of
from src.application.security_signals.capability import SignalMutationDenied
from src.infrastructure.assurance.signal_gate import current_signal_mutation_capability
from src.infrastructure.mcp.assurance_mcp.context import AssuranceContext, get_assurance_context
from src.infrastructure.rest.contracts.errors import ApiError, DenialDetails
from src.infrastructure.rest.routers.assurance._http import store_locked as _store_locked


def readable_context() -> tuple[AssuranceContext, AssuranceExposurePolicy]:
    """The context for a read, or the locked refusal — one place, so no read forgets the gate."""
    ctx = get_assurance_context()
    policy = exposure_policy_of(ctx)
    if policy.check_locked():
        raise _store_locked()
    return ctx, policy


def mutating_context() -> AssuranceContext:
    """The context for a signal write, having passed the capability gate.

    A denial is an error rather than a 403 body a caller has to recognise: ``reason_code`` is what
    a client branches on, and ``store_locked`` is a different remedy from a withheld capability.
    """
    ctx = get_assurance_context()
    capability = current_signal_mutation_capability(unlocked=ctx.is_available())
    if isinstance(capability, SignalMutationDenied):
        if capability.reason_code == "store_locked":
            raise _store_locked()
        raise ApiError(
            status.HTTP_403_FORBIDDEN,
            "signal_mutation_denied",
            capability.message,
            DenialDetails(reason_code=capability.reason_code),
        )
    if ctx.snapshot_store is None:  # unreachable when the capability allowed the write
        raise _store_locked()
    return ctx
