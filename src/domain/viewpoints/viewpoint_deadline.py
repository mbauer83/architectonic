"""Cooperative execution deadline shared by viewpoint evaluation phases."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from time import monotonic


class ViewpointExecutionTimeoutError(RuntimeError):
    """Raised when evaluation reaches its execution deadline."""

    def __init__(self, elapsed_seconds: float, timeout_seconds: float) -> None:
        super().__init__(f"viewpoint execution exceeded {timeout_seconds}s (took {elapsed_seconds:.2f}s)")
        self.elapsed_seconds = elapsed_seconds
        self.timeout_seconds = timeout_seconds


@dataclass(frozen=True)
class ViewpointDeadline:
    now: Callable[[], float] = monotonic
    start: float = 0.0
    timeout_seconds: float = float("inf")

    def elapsed(self) -> float:
        return self.now() - self.start

    def limit(self, seconds: float) -> float:
        if self.timeout_seconds == float("inf"):
            return seconds
        elapsed = self.elapsed()
        if elapsed >= self.timeout_seconds:
            raise ViewpointExecutionTimeoutError(elapsed, self.timeout_seconds)
        return min(seconds, self.timeout_seconds - elapsed)

    def check(self) -> None:
        self.limit(self.timeout_seconds)
