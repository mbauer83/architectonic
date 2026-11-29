"""Which accounts and groups of a list a reader asks for, and in what order."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass

from src.domain.paging import SortKey


@dataclass(frozen=True, slots=True)
class AccountsAsked:
    """What narrows the list of accounts; nothing stated is every account."""

    #: Part of a login, a display name or an e-mail address, whatever its case.
    q: str | None = None
    state: str | None = None
    #: `local` or `provider`: how the account logs in.
    sign_in: str | None = None
    #: Accounts that end by themselves at or before this second.
    ending_by: int | None = None

    def admits(self, row: Mapping[str, object]) -> bool:
        if self.state is not None and row["state"] != self.state:
            return False
        if self.sign_in is not None and row["origin"] != self.sign_in:
            return False
        if self.ending_by is not None:
            ends = row["expires_at"]
            if not isinstance(ends, int) or ends > self.ending_by:
                return False
        return mentions(self.q, row["login"], row["display_name"], row["email"])


def mentions(sought: str | None, *texts: object) -> bool:
    """Whether one of `texts` holds `sought`, whatever its case. Nothing sought is admitted."""
    if not sought:
        return True
    folded = sought.casefold()
    return any(isinstance(text, str) and folded in text.casefold() for text in texts)


def _by_id(row: Mapping[str, object]) -> SortKey:
    return (str(row["id"]),)


def _by_login(row: Mapping[str, object]) -> SortKey:
    """By login, whatever its case; a purged account has none and comes last. The id makes it total."""
    login = row["login"]
    return ("0" if isinstance(login, str) else "1", login.casefold() if isinstance(login, str) else "", str(row["id"]))


def _by_creation(row: Mapping[str, object]) -> SortKey:
    """Oldest first: the second it was created, padded so that text orders as the number does."""
    return (f"{int(str(row['created_at'])):013d}", str(row["id"]))


#: `sort` → the place of a row in the list. Each is total, so a cursor names one place.
ORDERS: Mapping[str, Callable[[Mapping[str, object]], SortKey]] = {
    "id": _by_id, "login": _by_login, "created": _by_creation,
}
