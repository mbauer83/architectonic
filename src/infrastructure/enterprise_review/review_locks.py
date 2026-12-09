"""One decision on a review at a time, on this deployment.

Two reviewers accepting from one review would each read the same open changes and build on the same `main`;
serialised, the second reads what the first left open and is refused only where its changes no longer are.
"""

from __future__ import annotations

import threading
from collections.abc import Iterator
from contextlib import contextmanager

_guard = threading.Lock()
_locks: dict[str, threading.Lock] = {}


@contextmanager
def review_lock(review_id: str) -> Iterator[None]:
    """Hold the review `review_id` for one decision."""
    with _guard:
        lock = _locks.setdefault(review_id, threading.Lock())
    with lock:
        yield
