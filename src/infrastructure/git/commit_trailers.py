"""The trailers a commit made by this server carries: who asked, and whose work it holds.

The one place their words are composed. A save commits everything the working tree holds and is
authored by whoever saves (`commit_with_identity`), so three things are said below its message:

* `Requested-by: <login>` — who asked for this commit, and the token where a token carried the request;
* `Changed-by: <account> — <n> writes` — one per account whose writes the commit carries, in the order
  their first write was made (`write_journal`);
* `Maintained-for: <account> (<operation>) — <n> files` — one per write that rewrote other content to
  keep the model consistent with itself, with `, <n> diagrams left referring to it` where a deletion left
  a diagram naming what it deleted;
* `Engagement: <engagement>` — on a commit to a working branch, the engagement whose work it carries; and on
  an accept commit, with `Reviewed-from: <branch> at <commit>` and `Decision: <decision id>`, the review it
  accepted from.

And the one place they are read back (`trailer_values`), so a review asks a branch's commits who proposed it
through the same words that wrote them.

**No path, and no artifact, is ever named here.** A maintained file may lie in a space the readers of the
log cannot see; `git log -- <file>` finds the commit for those who can, and the count is all that is said
to everyone else.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence

from src.application.write_journal import WriteRecord

#: The trailer naming who asked for a change the service committed for them.
REQUESTED_BY_TRAILER = "Requested-by"
#: The trailer naming an account whose writes the commit carries.
CHANGED_BY_TRAILER = "Changed-by"
#: The trailer naming a write that maintained other content, and for whom.
MAINTAINED_FOR_TRAILER = "Maintained-for"
#: The trailer naming the engagement whose work a commit on a working branch carries, and that a review
#: of the enterprise repository is proposed by.
ENGAGEMENT_TRAILER = "Engagement"
#: The trailers an accept commit on `main` names the review by: the branch and tip it was read at, and the
#: decision that recorded it.
REVIEWED_FROM_TRAILER = "Reviewed-from"
DECISION_TRAILER = "Decision"


def _counted(count: int, one: str, many: str) -> str:
    return f"{count} {one if count == 1 else many}"


def work_trailers(records: Iterable[WriteRecord]) -> list[str]:
    """The `Changed-by:` and `Maintained-for:` lines for the records a commit carries (`carried_by`)."""
    carried = list(records)
    writes: dict[str, int] = {}
    for record in carried:
        writes[record.account] = writes.get(record.account, 0) + 1
    lines = [
        f"{CHANGED_BY_TRAILER}: {account} — {_counted(count, 'write', 'writes')}" for account, count in writes.items()
    ]
    for record in carried:
        said = [_counted(len(record.maintained), "file", "files")] if record.maintained else []
        if record.kept:
            said.append(f"{_counted(len(record.kept), 'diagram', 'diagrams')} left referring to it")
        if said:
            lines.append(f"{MAINTAINED_FOR_TRAILER}: {record.account} ({record.operation}) — {', '.join(said)}")
    return lines


def with_trailers(message: str, requested_by: str | None, trailers: Sequence[str]) -> str:
    """`message` with its trailers as one block after it, `Requested-by:` first; as it is without any."""
    lines = [*([f"{REQUESTED_BY_TRAILER}: {requested_by}"] if requested_by else []), *trailers]
    return f"{message.rstrip()}\n\n" + "\n".join(lines) if lines else message


def trailer(key: str, value: str) -> str:
    """One trailer line."""
    return f"{key}: {value}"


def trailer_values(message: str, key: str) -> tuple[str, ...]:
    """Every value `message`'s trailer block gives `key`, in order: the lines of its last paragraph that read
    `<key>: <value>`. A message whose last paragraph is not a trailer block gives none."""
    block = message.strip().rsplit("\n\n", 1)[-1].splitlines()
    pairs = [line.partition(": ") for line in block]
    if not block or any(not sep or not name or " " in name for name, sep, _ in pairs):
        return ()
    return tuple(value.strip() for name, _, value in pairs if name == key)
