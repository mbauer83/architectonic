"""What committed to the index while a full refresh was reading the disk.

A full refresh reads every file without the index lock and takes the write lock only to swap its
picture in. Two things can commit in between, and the swap would silently undo both:

- an incremental write (`apply_file_changes`) of a file the scan had already passed — the scan never saw
  it, so the swap removes it, and the watcher drops the file as the echo of a write already applied;
- another full refresh that began later and so read a newer disk.

The journal answers both at the swap. Each refresh opens a `RefreshScan` before it reads anything; every
incremental write records its paths into every scan still open; and a scan is installed only if no scan
that began after it has been installed already. The index re-reads the recorded paths after the swap.
The journal itself takes no index lock: its callers hold the index's write lock when they record or
install, which is what orders a write against a swap.
"""

from __future__ import annotations

import threading
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class RefreshScan:
    """One full refresh between the start of its read and its swap."""

    ticket: int
    #: Paths an incremental write committed after this scan began.
    committed_since: set[Path] = field(default_factory=set)


class RefreshJournal:
    def __init__(self) -> None:
        self._mu = threading.Lock()
        self._next_ticket = 0
        self._newest_installed = -1
        self._open: dict[int, RefreshScan] = {}

    def begin(self) -> RefreshScan:
        """Open a scan; call before the refresh reads any file."""
        with self._mu:
            scan = RefreshScan(ticket=self._next_ticket)
            self._next_ticket += 1
            self._open[scan.ticket] = scan
            return scan

    def record(self, paths: Iterable[Path]) -> None:
        """An incremental write committed these paths; every open scan may have missed them."""
        recorded = tuple(paths)
        with self._mu:
            for scan in self._open.values():
                scan.committed_since.update(recorded)

    def install(self, scan: RefreshScan) -> bool:
        """Close the scan; False when a scan that began later is installed already, so this one is stale."""
        with self._mu:
            self._open.pop(scan.ticket, None)
            if scan.ticket < self._newest_installed:
                return False
            self._newest_installed = scan.ticket
            return True

    def abandon(self, scan: RefreshScan) -> None:
        """Close a scan that will not be installed. Idempotent, so it can run after `install`."""
        with self._mu:
            self._open.pop(scan.ticket, None)
