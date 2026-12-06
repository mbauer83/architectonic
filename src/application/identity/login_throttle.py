"""How wrong passwords hold back further tries, without keeping an account's holder out.

Wrong passwords are counted for an account and the client address they come from. An address that has
given `limit` wrong ones in a row is not checked again for that account until `lock_seconds` have passed
since its last; then its count starts afresh. Another address is still checked, so whoever knows the
password signs in while somebody else guesses.

Guessing from many addresses is slowed instead. Once the addresses still held to account have given twice
the limit between them, every address is allowed one wrong password per period, not `limit`. The first try
from an address is always checked, so the right password still signs in at once.

Counting by account alone, as this did, let anybody keep a known login out: the limit's worth of wrong
passwords locked it for everyone, and one more after each period locked it again.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from src.application.identity.records import AddressFailures, LoginFailures

#: How many times the limit the addresses of one account give together before each is allowed one try.
PRESSURE = 2

#: What a failure is counted under where the connection named no address.
NO_ADDRESS = "unknown"


@dataclass(frozen=True, slots=True)
class Throttle:
    limit: int
    lock_seconds: int

    def _counted(self, failures: Iterable[AddressFailures], now: int) -> tuple[AddressFailures, ...]:
        return tuple(one for one in failures if now - one.last_failure_at < self.lock_seconds)

    def slowed(self, failures: Iterable[AddressFailures], now: int) -> bool:
        """Whether the account is guessed at from several addresses: each is then allowed one try a period."""
        return sum(one.consecutive for one in self._counted(failures, now)) >= self.limit * PRESSURE

    def checks(self, failures: Iterable[AddressFailures], address: str, now: int) -> bool:
        """Whether a password from `address` is looked at now."""
        counted = self._counted(failures, now)
        own = next((one.consecutive for one in counted if one.address == address), 0)
        return own < (1 if self.slowed(counted, now) else self.limit)

    def worth_telling(self, since_last_login: int) -> bool:
        """Whether this wrong password is one the system administrators are told of: the one that reaches
        the limit, and each that doubles the count after it, so that guessing on writes them a few lines
        and not one for every try."""
        doublings, remainder = divmod(since_last_login, self.limit)
        return remainder == 0 and doublings > 0 and doublings & (doublings - 1) == 0


@dataclass(frozen=True, slots=True)
class FailedSince:
    """What an account's holder is told when they sign in after wrong passwords were tried on it."""

    count: int
    latest_at: int
    latest_address: str


def failed_since(total: LoginFailures | None, by_address: Iterable[AddressFailures]) -> FailedSince | None:
    if total is None:
        return None
    latest = max(by_address, key=lambda one: one.last_failure_at, default=None)
    return FailedSince(total.consecutive, total.last_failure_at, latest.address if latest else NO_ADDRESS)
