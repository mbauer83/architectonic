"""Password hashing with Argon2id, at the library's defaults (above the OWASP minimum).

`needs_rehash` lets the parameters move later: a hash made under older ones is replaced at the owner's
next successful login.

A hash or a verification takes 64 MiB while it runs, and anybody may ask for one by trying to log in. So
only a few run at once (`AT_ONCE`) and the rest wait their turn: what logins can take of the machine's
memory is that number of them, however many are tried together.
"""

from __future__ import annotations

import threading

from argon2 import PasswordHasher as _Argon2
from argon2.exceptions import InvalidHashError, VerificationError

#: How many hashes and verifications run together. Four are 256 MiB at the library's memory cost.
AT_ONCE = 4


class Argon2idHasher:
    def __init__(self, *, at_once: int = AT_ONCE) -> None:
        self._argon2 = _Argon2()
        self._turn = threading.BoundedSemaphore(at_once)
        # Hashed once, so that refusing an unknown account costs one verification like any other refusal.
        self._nobody = self._argon2.hash("no account has this password")

    def hash(self, password: str) -> str:
        with self._turn:
            return self._argon2.hash(password)

    def verifies(self, stored_hash: str, password: str) -> bool:
        with self._turn:
            try:
                return self._argon2.verify(stored_hash, password)
            except (VerificationError, InvalidHashError):
                return False

    def needs_rehash(self, stored_hash: str) -> bool:
        return self._argon2.check_needs_rehash(stored_hash)

    def spend_a_verification(self) -> None:
        self.verifies(self._nobody, "")
