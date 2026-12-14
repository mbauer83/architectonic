"""The decisions reviewers made, kept on the enterprise remote beside `main` and never in its history.

**An ordinary branch, `arch/review-decisions`**, with a history of its own: no custom ref, so any git host
keeps it, and a plain clone fetches it. One small file per decision,

    reviews/<review id>/<decision id>.yaml

so two decisions never touch the same file, and each decision is one commit, pushed without force. The
proposing deployment reads the same branch at its reconciliation: a rejection reaches it from here.

**Compacted past a retention period** (`reviews.decision_retention_days`): a new root commit holding only the
decisions still within it replaces the history, pushed with a lease on the branch's last known value. Earlier
commits become unreachable and the host collects them, so the record — and the logins and reasons in it — is
bounded by one retention period.

This module is the one reader and writer of the record's format.
"""

from __future__ import annotations

import secrets
from collections.abc import Iterable, Mapping
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import yaml

from src.application.modeling.review_units import (
    ChangeKey,
    DecidedChange,
    DecisionRecord,
    change_kind,
    change_status,
)
from src.domain.yaml_documents import parse_yaml
from src.infrastructure.git._git_command import ask_origin, commit_with_identity, push_to_origin, run_repo_git
from src.infrastructure.git.git_repository_state import commit_of
from src.infrastructure.git.rehearsal_worktree import rehearsal_worktree

#: The branch the decisions are kept on.
DECISIONS_BRANCH = "arch/review-decisions"
DECISIONS_REF = f"origin/{DECISIONS_BRANCH}"

#: Where in the branch's tree the decisions sit.
_REVIEWS = "reviews"


class DecisionNotRecorded(RuntimeError):
    """The remote refused the decision twice; the message says what git said."""


def new_decision_id(now: datetime) -> str:
    """A decision's id: when it was made, to the second, and four random characters."""
    return f"{now.strftime('%Y%m%dT%H%M%SZ')}-{secrets.token_hex(2)}"


def decision_path(record: DecisionRecord) -> str:
    return f"{_REVIEWS}/{record.review_id}/{record.decision_id}.yaml"


def written(record: DecisionRecord) -> str:
    """The record as its file says it."""
    document: dict[str, Any] = {
        "decision": record.decision_id, "review": record.review_id, "tip": record.tip,
        "engagement": record.engagement, "kind": record.verdict, "decided_by": record.decided_by,
        "decided_at": record.decided_at,
        **({"reason": record.reason} if record.reason else {}),
        **({"commit": record.commit} if record.commit else {}),
        "changes": [
            {"kind": change.key.kind, "artifact_id": change.key.artifact_id, "name": change.name,
             "status": change.status, "digest": change.digest, "paths": list(change.paths)}
            for change in record.changes
        ],
    }
    # ASCII with escapes: a reason may hold any character a reviewer typed, and YAML folds some of them (a
    # NEL, U+0085) into a space when written as they are. Escaped, every one reads back as written.
    return str(yaml.safe_dump(document, sort_keys=False, allow_unicode=False))


def read(text: str) -> DecisionRecord | None:
    """The record a file states, or None where it is not one."""
    document = parse_yaml(text)
    if not isinstance(document, Mapping) or document.get("kind") not in ("accept", "reject"):
        return None
    raw_changes = document.get("changes")
    changes = tuple(
        DecidedChange(
            ChangeKey(kind, str(one["artifact_id"])), str(one.get("digest", "")), str(one.get("name", "")), status,
            tuple(str(path) for path in paths) if isinstance(paths := one.get("paths"), list) else (),
        )
        for one in (raw_changes if isinstance(raw_changes, list) else ())
        if isinstance(one, Mapping) and "artifact_id" in one
        and (kind := change_kind(str(one.get("kind")))) is not None
        and (status := change_status(str(one.get("status")))) is not None
    )
    return DecisionRecord(
        decision_id=str(document.get("decision", "")), review_id=str(document.get("review", "")),
        tip=str(document.get("tip", "")), engagement=str(document.get("engagement", "")),
        verdict="accept" if document["kind"] == "accept" else "reject", decided_by=str(document.get("decided_by", "")),
        decided_at=str(document.get("decided_at", "")), changes=changes,
        reason=str(document.get("reason") or ""), commit=str(document.get("commit") or ""),
    )


def recorded_decisions(repo: Path) -> tuple[DecisionRecord, ...]:
    """Every decision on the branch, as this checkout last fetched it, oldest first."""
    commit = commit_of(repo, DECISIONS_REF)
    if commit is None:
        return ()
    rc, out, _ = run_repo_git(repo, "ls-tree", "-r", "-z", "--name-only", commit, "--", _REVIEWS)
    paths = [path for path in out.split("\0") if path.endswith(".yaml")] if rc == 0 else []
    records = (_read_at(repo, commit, path) for path in paths)
    return tuple(sorted((r for r in records if r is not None), key=lambda r: (r.decided_at, r.decision_id)))


def rejected_at(repo: Path, review_id: str, tip: str) -> bool:
    """Whether a rejection is recorded on `review_id` as it was read at `tip`. A rejection decides everything
    still open on a review, so after one nothing of the submission at that tip is in front of a reviewer."""
    return any(
        record.review_id == review_id and record.tip == tip and record.verdict == "reject"
        for record in recorded_decisions(repo)
    )


def _read_at(repo: Path, commit: str, path: str) -> DecisionRecord | None:
    rc, out, _ = run_repo_git(repo, "show", f"{commit}:{path}")
    return read(out) if rc == 0 else None


def record_decision(repo: Path, record: DecisionRecord) -> None:
    """Add `record` to the branch on the remote: one commit, pushed without force, retried once after a fetch
    where someone else's decision reached the branch first."""
    for _attempt in range(2):
        if _push_with(repo, {decision_path(record): written(record)}, keep_existing=True,
                      message=f"Record decision {record.decision_id} on review {record.review_id}"):
            return
        fetch_decisions(repo)
    raise DecisionNotRecorded(f"The remote refused decision {record.decision_id} twice.")


def fetch_decisions(repo: Path) -> None:
    """Bring this checkout's copy of the branch up to the remote's."""
    ask_origin(repo, "fetch", "-q", "origin", f"+refs/heads/{DECISIONS_BRANCH}:refs/remotes/{DECISIONS_REF}")


def compact(repo: Path, *, retention_days: int, now: datetime) -> int:
    """Replace the branch's history with one commit holding only the decisions within retention.

    Returns how many decisions were dropped; nothing is pushed where none are old enough. Pushed with a lease
    on the commit read here, so a decision recorded meanwhile is never lost: the compaction is simply refused
    and tried again on its next run."""
    kept, dropped = _within(recorded_decisions(repo), now - timedelta(days=retention_days))
    if not dropped:
        return 0
    lease = commit_of(repo, DECISIONS_REF) or ""
    files = {decision_path(record): written(record) for record in kept}
    pushed = _push_with(repo, files, keep_existing=False, lease=lease,
                        message=f"Keep the review decisions of the last {retention_days} days")
    return len(dropped) if pushed else 0


def _within(records: Iterable[DecisionRecord], since: datetime) -> tuple[list[DecisionRecord], list[DecisionRecord]]:
    kept: list[DecisionRecord] = []
    dropped: list[DecisionRecord] = []
    for record in records:
        (kept if _decided_at(record) >= since else dropped).append(record)
    return kept, dropped


def _decided_at(record: DecisionRecord) -> datetime:
    try:
        return datetime.fromisoformat(record.decided_at.replace("Z", "+00:00"))
    except ValueError:
        return datetime.min.replace(tzinfo=UTC)


def _push_with(
    repo: Path, files: Mapping[str, str], *, keep_existing: bool, message: str, lease: str | None = None,
) -> bool:
    """Commit `files` in a worktree — on top of the branch, or as a new root — and push it to the branch."""
    parent = commit_of(repo, DECISIONS_REF) if keep_existing else None
    start = parent or commit_of(repo, "HEAD") or "HEAD"
    # A new root is committed on a branch of its own in the worktree, which outlives the worktree unless deleted.
    orphan = f"arch-decisions-{secrets.token_hex(4)}" if parent is None else None
    try:
        pushed = _commit_and_push(repo, start, orphan, files, message=message, lease=lease)
    finally:
        if orphan is not None:
            run_repo_git(repo, "branch", "-D", orphan)
    if pushed:
        fetch_decisions(repo)
    return pushed


def _commit_and_push(
    repo: Path, start: str, orphan: str | None, files: Mapping[str, str], *, message: str, lease: str | None,
) -> bool:
    with rehearsal_worktree(repo, start_point=start) as worktree:
        if orphan is not None:
            run_repo_git(worktree.path, "checkout", "-q", "--orphan", orphan)
            run_repo_git(worktree.path, "rm", "-rq", "--cached", "--ignore-unmatch", ".")
            run_repo_git(worktree.path, "clean", "-fdxq")
        for path, text in files.items():
            target = worktree.path / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text, encoding="utf-8")
        run_repo_git(worktree.path, "add", "--", *files)
        rc, _, _ = commit_with_identity(worktree.path, message)
        if rc != 0:
            return False
        lease_arguments = (f"--force-with-lease=refs/heads/{DECISIONS_BRANCH}:{lease}",) if lease is not None else ()
        rc, _, _ = push_to_origin(worktree.path, *lease_arguments, "origin", f"HEAD:refs/heads/{DECISIONS_BRANCH}")
    return rc == 0


def decided_now(now: datetime | None = None) -> tuple[datetime, str]:
    """The moment a decision is made, and how its record writes it: to the millisecond, because the records are
    ordered by it and an accept and the rejection of the rest can be made within one second."""
    moment = now or datetime.now(UTC)
    return moment, moment.strftime("%Y-%m-%dT%H:%M:%S.") + f"{moment.microsecond // 1000:03d}Z"
