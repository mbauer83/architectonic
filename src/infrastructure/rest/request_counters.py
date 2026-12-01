"""The request limits' counters, kept in this process (`access.request_counters.RequestCounters`).

A token bucket per rate key, refilled evenly over the minute, and a count of places held per at-once key, under
one lock so a request's claims are taken together or not at all. The clock is injectable, so a test states the
time rather than waiting for it. Counts start empty when the process starts and are not shared with any other.
"""

from __future__ import annotations

import math
import threading
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field

from src.application.access.request_counters import AtOnce, Claim, Refused

#: Above this many buckets, the ones that would be full again and hold nothing in flight are forgotten.
_KEYS_KEPT = 4096
_MINUTE = 60.0
#: How long a caller refused for a place at once is asked to wait: a running operation ends in its own time.
_AT_ONCE_WAIT = 1


@dataclass(slots=True)
class _Bucket:
    tokens: float
    at: float
    per_minute: int

    def refilled(self, now: float) -> float:
        return min(float(self.per_minute), self.tokens + (now - self.at) * self.per_minute / _MINUTE)


@dataclass
class InProcessCounters:
    clock: Callable[[], float] = time.monotonic
    _lock: threading.Lock = field(default_factory=threading.Lock)
    _held: dict[str, int] = field(default_factory=dict)
    _buckets: dict[str, _Bucket] = field(default_factory=dict)

    def take(self, claims: Sequence[Claim]) -> Refused | None:
        with self._lock:
            now = self.clock()
            for claim in claims:
                wait = self._wait(claim, now)
                if wait is not None:
                    return Refused(claim, wait)
            self._forget_the_idle(now)
            for claim in claims:
                self._take(claim, now)
        return None

    def release(self, claim: AtOnce) -> None:
        with self._lock:
            left = self._held.get(claim.key, 0) - 1
            if left > 0:
                self._held[claim.key] = left
            else:
                self._held.pop(claim.key, None)

    def _wait(self, claim: Claim, now: float) -> int | None:
        """Whole seconds until `claim` could be taken; None where it can be now."""
        if isinstance(claim, AtOnce):
            return _AT_ONCE_WAIT if self._held.get(claim.key, 0) >= claim.places else None
        bucket = self._buckets.get(claim.key)
        if bucket is None:
            return None
        tokens = bucket.refilled(now)
        if tokens >= 1:
            return None
        return max(1, math.ceil((1 - tokens) * _MINUTE / claim.per_minute))

    def _take(self, claim: Claim, now: float) -> None:
        if isinstance(claim, AtOnce):
            self._held[claim.key] = self._held.get(claim.key, 0) + 1
            return
        bucket = self._buckets.get(claim.key)
        tokens = float(claim.per_minute) if bucket is None else bucket.refilled(now)
        self._buckets[claim.key] = _Bucket(tokens - 1, now, claim.per_minute)

    def _forget_the_idle(self, now: float) -> None:
        """Keep the table bounded: a bucket that would be full again remembers nothing worth keeping."""
        if len(self._buckets) <= _KEYS_KEPT:
            return
        for key in [key for key, bucket in self._buckets.items() if bucket.refilled(now) >= bucket.per_minute]:
            del self._buckets[key]

