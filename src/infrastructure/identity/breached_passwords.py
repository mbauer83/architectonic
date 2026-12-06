"""Passwords exposed in breaches, looked up offline in k-anonymity range files the operator provides.

The layout is the one the Pwned Passwords downloader writes with one file per prefix: a directory holding
`<PREFIX>.txt` for each five-character upper-case hexadecimal prefix of a SHA-1 hash, each line the rest of
a hash and a count, `SUFFIX:COUNT`. A password is breached when the suffix of its hash is listed in the file
of its prefix. Nothing leaves the machine, so a deployment that cannot call out can still refuse them.

A deployment that states no directory checks nothing; one that states a directory without range files in it
does not start, since it would accept every breached password while its operator believes otherwise.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

_PREFIX = 5


class RangeFiles:
    """The range files in one directory."""

    def __init__(self, directory: Path) -> None:
        if not directory.is_dir() or next(directory.glob("*.txt"), None) is None:
            raise ValueError(f"auth.breached_passwords names {directory}, which holds no range files (<PREFIX>.txt)")
        self._directory = directory

    def contains(self, password: str) -> bool:
        digest = hashlib.sha1(password.encode("utf-8"), usedforsecurity=False).hexdigest().upper()
        prefix, suffix = digest[:_PREFIX], digest[_PREFIX:]
        try:
            text = (self._directory / f"{prefix}.txt").read_text(encoding="ascii", errors="replace")
        except FileNotFoundError:
            return False
        return any(line.partition(":")[0].strip().upper() == suffix for line in text.splitlines())
