"""An identity context over a real store and journal in a temporary directory.

The password hasher is a stand-in that keeps the port's contract and costs nothing; the real Argon2id
hasher has its own test. Everything else is the product's.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from src.application.access.default_policies import ASSURANCE_WRITER, WRITER, clearance_role
from src.application.access.grants import Grant
from src.application.identity.accounts import create_account
from src.application.identity.context import Identity, IdentityPeriods
from src.application.identity.records import Account
from src.application.identity.roles import assign_role
from src.domain.assurance.classification import TLP_RED
from src.domain.identity.grant_scope import GrantScope
from src.infrastructure.identity.jsonl_journal import JsonlRevocationJournal
from src.infrastructure.identity.sqlite_store import SqliteIdentityStore

PASSWORD = "seven grey herons at dawn"
NOW = 1_800_000_000
#: The engagement the fixtures' backend serves, and accounts are given their role on.
ENGAGEMENT = "ENG-A"


@dataclass
class CountingHasher:
    """Keeps the port's contract in clear text, and counts the verifications it was asked for."""

    verifications: int = 0
    stale: set[str] = field(default_factory=set)

    def hash(self, password: str) -> str:
        return f"hashed:{password}"

    def verifies(self, stored_hash: str, password: str) -> bool:
        self.verifications += 1
        return stored_hash in (f"hashed:{password}", f"old:{password}")

    def needs_rehash(self, stored_hash: str) -> bool:
        return stored_hash.startswith("old:")

    def spend_a_verification(self) -> None:
        self.verifications += 1


def identity_in(
    directory: Path, *, periods: IdentityPeriods = IdentityPeriods(), pepper: bytes = b"pepper",
) -> Identity:
    """An identity context whose store and journal live under `directory`, on separate paths."""
    return Identity(
        store=SqliteIdentityStore(directory / "identity" / "identity.sqlite3"),
        journal=JsonlRevocationJournal(directory / "journal"),
        hasher=CountingHasher(),
        pepper=pepper,
        periods=periods,
    )


def account(
    identity: Identity, login: str, *, administrator: bool = False, role: str | None = WRITER, now: int = NOW,
) -> Account:
    """An account that — unless told otherwise — writes the fixture's engagement, as a colleague would."""
    made = create_account(
        identity, login=login, password=PASSWORD, display_name=login.title(), email=f"{login}@example.org",
        system_administrator=administrator, actor="test", now=now,
    )
    if role is not None:
        assign_role(identity, Grant("account", made.id, role, GrantScope(ENGAGEMENT)), actor="test", now=now)
    return made


def cleared(
    identity: Identity, holder: Account, level: str = TLP_RED, *, writes: bool = False, now: int = NOW,
) -> Account:
    """`holder`, cleared on the deployment to read the assurance store up to `level` — and, with `writes`,
    to write it."""
    roles = (clearance_role(level), ASSURANCE_WRITER) if writes else (clearance_role(level),)
    for role in roles:
        assign_role(identity, Grant("account", holder.id, role, GrantScope()), actor="test", now=now)
    return holder


def account_sharing_an_address(identity: Identity, login: str, email: str, *, now: int = NOW) -> Account:
    """An account whose address another account already has: written to the store directly, as no use
    case writes one any more — for what reads an address to be tested against a store that holds such
    a pair anyway."""
    from dataclasses import replace  # noqa: PLC0415

    made = create_account(identity, login=login, password=PASSWORD, actor="test", now=now)
    shared = replace(made, email=email)
    with identity.store.writing() as change:
        change.replace_account(shared)
    return shared
