"""A candidate's operations written onto the model in one staged transaction, or not at all.

What is written and what refuses it are decided in `application/change_sets/candidate_apply.py`.
This module translates the operations into the bulk write's items (`to_bulk_items`) and hands them to
the bulk write's transaction core, which stages every item, verifies the repository as a whole and
commits all of them or none. The entity removals go into the same batch: the public bulk write
leaves them to the bulk delete, which would make one candidate two transactions.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from src.application.change_sets.candidate_apply import Application
from src.application.group_registry import load_group_registry
from src.domain.provisional_reference import named_in_text
from src.infrastructure.mcp.artifact_mcp.bulk.change_set_items import GroupName, Untranslatable, to_bulk_items
from src.infrastructure.mcp.artifact_mcp.bulk.write import CHANGE_SET_OPS, write_batch
from src.infrastructure.mcp.artifact_mcp.bulk.write_refusals import BATCH_VERIFICATION_FAILED

#: What an item says when it was refused for another item's sake: the cause is stated elsewhere.
_NOT_THE_CAUSE = ("Skipped because", "Rolled back:", BATCH_VERIFICATION_FAILED)


@dataclass(frozen=True, slots=True)
class Written:
    """What the write path answered: whether it committed, and the refusal when it would not."""

    committed: bool
    refusal: str | None
    operation_id: str | None


def write_operations(application: Application, root: Path, *, dry_run: bool) -> Written:
    """Write what *application* applies, as one batch. Nothing to write commits trivially."""
    if not application.applying.operations:
        return Written(committed=not dry_run, refusal=None, operation_id=None)
    try:
        items = to_bulk_items(
            application.applying, slug_of_group=_slug_of_group(root), resolved=application.ids,
            beneath=application.named,
        )
    except Untranslatable as refusal:
        return Written(committed=False, refusal=str(refusal), operation_id=None)
    batch = [*items.write, *items.delete]
    answer = write_batch(
        items=batch, accepted_ops=CHANGE_SET_OPS, tool_name="candidate_apply", dry_run=dry_run, repo_root=str(root),
    )
    return Written(
        committed=bool(answer.get("committed")), refusal=_refusal_of(answer, batch),
        operation_id=str(answer.get("operation_id") or "") or None,
    )


def _slug_of_group(root: Path) -> GroupName:
    """A model project's directory name for its id. A set may also name it by slug, which stays."""
    slugs = {entry.id: entry.slug for entry in load_group_registry(root).model_projects}
    return lambda group: slugs.get(group, group)


def _refusal_of(answer: dict[str, Any], batch: list[dict[str, Any]]) -> str | None:
    """Every reason the write path refused the batch for, one to a line, or None when it accepted it.

    Each item's reason is led by what the item does, since a rule's own words name types and not the
    operation they refused. A finding only the verification of the whole makes names its file.
    """
    rows = answer.get("items")
    answered: list[Any] = rows if isinstance(rows, list) else []
    causes = [
        f"{_what(item)}: {row['error']}" for item, row in zip(batch, answered, strict=False)
        if isinstance(row, dict) and row.get("error") and not str(row["error"]).startswith(_NOT_THE_CAUSE)
    ]
    verification = answer.get("batch_verification")
    if isinstance(verification, dict) and verification.get("executed") and not verification.get("valid"):
        causes += [
            f"{result.get('path')}: {issue.get('code')}: {issue.get('message')}"
            for result in verification.get("results", []) if isinstance(result, dict) and not result.get("valid")
            for issue in result.get("issues", []) if isinstance(issue, dict) and issue.get("severity") == "error"
        ]
    if causes or answer.get("failed_count"):
        return named_in_text("\n".join(causes), _names_created(batch)) or "The write path refused the operations."
    return None


def _names_created(batch: list[dict[str, Any]]) -> dict[str, str]:
    """What each alias of the batch stands for to a reader: the id chosen for it, or else its name."""
    return {
        str(item["_ref"]): str(item.get("artifact_id") or f"'{item.get('name')}'")
        for item in batch if item.get("_ref")
    }


def _what(item: dict[str, Any]) -> str:
    """What a bulk item does, in the words its operation was recorded in."""
    if "source_entity" in item:
        return f"{item.get('op')} {item['source_entity']} {item.get('connection_type')} {item.get('target_entity')}"
    return f"{item.get('op')} {item.get('artifact_id') or item.get('name')}"
