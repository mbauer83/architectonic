"""An accept between its push and its decision record, kept so a crash between the two is resolved.

The accept commit reaches `main` first; the decision is recorded after. A process that stops in between leaves
a commit on `main` and no record of it, so the intent — the decision as it will be recorded, with the commit —
is written to the deployment's runtime state before the push and removed once recorded. Before the next decision
on this deployment, each intent left behind is resolved: its commit on `main` gets its decision recorded, and an
intent whose commit never landed is dropped, because a decision is never recorded for a commit that did not.
"""

from __future__ import annotations

import json
from pathlib import Path

from src.application.modeling.review_units import DecisionRecord
from src.domain.repository.repo_layout import RUNTIME_STATE_DIR
from src.infrastructure.enterprise_review.decision_records import read, record_decision, written
from src.infrastructure.git.git_repository_state import UPSTREAM_REF, is_ancestor

_INTENTS = "review-accepts"


def _folder(enterprise_root: Path) -> Path:
    return enterprise_root / RUNTIME_STATE_DIR / _INTENTS


def remember(enterprise_root: Path, record: DecisionRecord) -> None:
    folder = _folder(enterprise_root)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{record.decision_id}.json").write_text(json.dumps({"record": written(record)}), encoding="utf-8")


def forget(enterprise_root: Path, decision_id: str) -> None:
    (_folder(enterprise_root) / f"{decision_id}.json").unlink(missing_ok=True)


def resolve(enterprise_root: Path) -> tuple[str, ...]:
    """Record the decision of every accept whose commit reached `main`, drop the others; what was recorded."""
    folder = _folder(enterprise_root)
    recorded: list[str] = []
    for intent in sorted(folder.glob("*.json")) if folder.is_dir() else ():
        record = read(json.loads(intent.read_text(encoding="utf-8"))["record"])
        if record is not None and record.commit and is_ancestor(enterprise_root, record.commit, UPSTREAM_REF):
            record_decision(enterprise_root, record)
            recorded.append(record.decision_id)
        intent.unlink(missing_ok=True)
    return tuple(recorded)
