"""Bringing a store back to what the journal says, and refusing to serve one that is behind it.

The journal records what was taken away and what was given back. Replaying it over a store reads each
subject's last entry: if that entry took something away, it is taken away again. An entry that gave
something back cancels the removal before it and grants nothing by itself, so a replay never widens.

A store is behind its journal when it belongs to another store instance (its epoch is not the journal's
latest) or when its generation is below the journal's highest. Either means the file was put there by
something other than this product's restore, and credentials revoked since may work again; such a store
is not served.

Restoring replays the journal and then starts a new epoch. Session ids and tokens are hashed under a key
made from the epoch, so every one issued before the restore stops working: the journal on disk may itself
have come back with the backup, and what it no longer records cannot be replayed. [Q-C]
"""

from __future__ import annotations

from dataclasses import dataclass, replace

from src.application.identity.accounts import end_everything_of, purge
from src.application.identity.client_grants import GRANT_ENDED
from src.application.identity.context import Identity
from src.application.identity.ports import IdentityChange, JournalEntry
from src.application.identity.records import RoleAssignment, StoreMeta
from src.domain.identity.principal import PrincipalId

#: What each kind of entry is about, and whether it takes away.
_NARROWING = {
    "account-disabled": True,
    "account-enabled": False,
    "account-purged": True,
    "token-revoked": True,
    GRANT_ENDED: True,
    "assignment-removed": True,
    "assignment-added": False,
    "membership-removed": True,
    "membership-added": False,
}
_PURGED = "account-purged"


@dataclass(frozen=True, slots=True)
class StoreBehindJournal:
    """Why a store is not served."""

    reason: str


def high_water(entries: tuple[JournalEntry, ...]) -> tuple[str, int] | None:
    """The journal's latest epoch and the highest generation recorded in it, or None for an empty journal."""
    if not entries:
        return None
    epoch = entries[-1].epoch
    return epoch, max(entry.generation for entry in entries if entry.epoch == epoch)


def store_behind_journal(meta: StoreMeta, entries: tuple[JournalEntry, ...]) -> StoreBehindJournal | None:
    mark = high_water(entries)
    if mark is None:
        return None
    epoch, generation = mark
    if meta.epoch != epoch:
        return StoreBehindJournal("the identity store is not the one the revocation journal was last written for")
    if meta.generation < generation:
        return StoreBehindJournal(
            f"the identity store is at generation {meta.generation} and the revocation journal at {generation}: "
            "the store is older than revocations already made"
        )
    return None


def _subject_key(entry: JournalEntry) -> tuple[str, ...]:
    return tuple(f"{name}={value}" for name, value in sorted(entry.subject.items()))


def _standing(entries: tuple[JournalEntry, ...]) -> tuple[JournalEntry, ...]:
    """Each subject's last entry, where that entry takes away. A purge stands whatever followed it."""
    last: dict[tuple[str, ...], JournalEntry] = {}
    for entry in entries:
        if entry.kind not in _NARROWING:
            continue
        key = _subject_key(entry)
        if key in last and last[key].kind == _PURGED:
            continue
        last[key] = entry
    return tuple(entry for entry in last.values() if _NARROWING[entry.kind])


def _apply(change: IdentityChange, entry: JournalEntry) -> None:
    subject = entry.subject
    match entry.kind:
        case "account-disabled" | "account-purged":
            account = change.account(PrincipalId(subject["account"]))
            if account is None:
                return
            if account.state == "active":
                account = replace(account, state="disabled", disabled_at=entry.at)
                change.replace_account(account)
            end_everything_of(change, account.id, entry.at)
            if entry.kind == _PURGED and account.state != "purged":
                purge(change, account)
        case "token-revoked":
            change.revoke_token(subject["token"], entry.at)
        case "client-grant-ended":
            change.end_oauth_family(subject["grant"], entry.at)
        case "assignment-removed":
            change.remove_assignment(
                RoleAssignment(
                    subject["subject_kind"],  # type: ignore[arg-type]  # written by `accounts`, read back as text
                    subject["subject_id"], subject["role"], subject["resource"],
                ),
                actor="journal-replay", at=entry.at,
            )
        case "membership-removed":
            change.remove_membership(subject["group"], PrincipalId(subject["account"]))


def replay(change: IdentityChange, entries: tuple[JournalEntry, ...]) -> int:
    """Take away again everything the journal says is taken away. Returns how many entries stood."""
    standing = _standing(entries)
    for entry in standing:
        _apply(change, entry)
    return len(standing)


def restore(identity: Identity, *, by: str, now: int) -> StoreMeta:
    """Replay the journal over the store as it is on disk, then start a new epoch. See the module text."""
    entries = identity.journal.entries()
    mark = high_water(entries)
    with identity.store.writing() as change:
        replay(change, entries)
        floor = max(change.meta().generation, mark[1] if mark else 0, *(entry.generation for entry in entries), 0)
        meta = change.start_new_epoch(generation_floor=floor)
        change.add_notice(at=now, kind="restored", detail=f"The identity store was restored by OS user {by}.")
        identity.journal.append(
            at=now, kind="restored", subject={"by": by}, generation=meta.generation, epoch=meta.epoch,
        )
    return meta
