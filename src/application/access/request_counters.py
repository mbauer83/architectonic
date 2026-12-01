"""The counters the request limits are kept in: a port, so where they are kept is an adapter's choice.

The limiter (`rest.rate_limits`) decides what a request claims — a place among a principal's heavy operations
running at once, one of a principal's heavy starts a minute, one of a credential's and an account's writes a
minute — and asks the counters to take every claim or none. It never sees how they are counted.

The adapter wired in keeps them in this process (`rest.request_counters.InProcessCounters`): a backend counts
its own requests and starts empty when it restarts. A deployment that runs several backend processes behind
one address would plug a shared counter store in here — one that takes every claim of a request atomically
— without the limiter or its callers changing.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True, slots=True)
class Rate:
    """At most `per_minute` takes under `key` in a minute, given back evenly over the minute."""

    #: The limit this claim stands for, as the `limits:` settings name it.
    limit: str
    key: str
    per_minute: int


@dataclass(frozen=True, slots=True)
class AtOnce:
    """At most `places` held under `key` at once; one is held until it is released."""

    limit: str
    key: str
    places: int


Claim = Rate | AtOnce


@dataclass(frozen=True, slots=True)
class Refused:
    """The claim that had nothing left, and the whole seconds until asking again could succeed."""

    claim: Claim
    wait_seconds: int


class RequestCounters(Protocol):
    """Where the limits' counts are kept."""

    def take(self, claims: Sequence[Claim]) -> Refused | None:
        """Take one under every claim, or nothing at all: None where all were taken, else the first claim
        that has nothing left now and how long until it would."""
        ...

    def release(self, claim: AtOnce) -> None:
        """Give back one place a successful `take` held under `claim`."""
        ...
