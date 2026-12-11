"""A bulk write tries every item, so one answer names every item it refuses.

It stopped at the first refused item and answered the rest "Skipped because an earlier batch item
failed": a batch with four unwritable items took four calls to say so. Nothing staged is published, so
trying the rest costs nothing. The one item not tried is one naming what a refused item would have made;
it says which item it waits on instead of failing for the artifact's absence.

A dry run and a real run stage the same way, so both give the same reasons.
"""

from pathlib import Path
from typing import Any

import pytest

from src.domain.repository.shipped_defaults import shipped_schemata
from src.infrastructure.artifact_index import shared_artifact_index
from src.infrastructure.mcp.artifact_mcp.bulk.write import artifact_bulk_write

_SERVES = "archimate-serving"


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    root = tmp_path / "engagements" / "ENG-T" / "architecture-repository"
    (root / "model").mkdir(parents=True)
    (root / "diagram-catalog" / "diagrams").mkdir(parents=True)
    for shipped in shipped_schemata():
        (root / shipped.location).parent.mkdir(parents=True, exist_ok=True)
        (root / shipped.location).write_text(shipped.text, encoding="utf-8")
    return root


def _items() -> list[dict[str, Any]]:
    return [
        {"op": "create_entity", "_ref": "nothing", "artifact_type": "not-a-real-type", "name": "Nothing"},
        {"op": "create_entity", "_ref": "post", "artifact_type": "function", "name": "Post an entry"},
        {"op": "create_entity", "_ref": "close", "artifact_type": "function", "name": "Close a period"},
        {"op": "create_entity", "_ref": "ledger", "artifact_type": "application-component", "name": "Ledger",
         "properties": {"Source Repository": "https://example.org/ledger.git", "Source Paths": 7}},
        {"op": "add_connection", "source_entity": "$ref:post", "connection_type": _SERVES,
         "target_entity": "$ref:close"},
        {"op": "add_connection", "source_entity": "$ref:post", "connection_type": "archimate-association",
         "target_entity": "$ref:nothing"},
    ]


def _errors(payload: dict[str, Any]) -> list[str]:
    return [str(item.get("error", "")) for item in payload["items"]]


@pytest.mark.parametrize("dry_run", [True, False])
def test_every_refused_item_gives_its_own_reason_in_one_answer(repo: Path, dry_run: bool) -> None:
    payload = artifact_bulk_write(items=_items(), dry_run=dry_run, repo_root=str(repo), detail="full")
    errors = _errors(payload)

    assert payload["committed"] is False
    assert "not-a-real-type" in errors[0]
    assert "'function' to 'function'" in errors[4], errors
    # An item staged on its own account says the batch was not committed, and why is stated elsewhere.
    assert errors[1].startswith("Rolled back:") and errors[2].startswith("Rolled back:")
    # What only the verification of the whole refuses is found too, although an item was refused before it.
    findings = payload["batch_verification"]
    assert findings["executed"] is True and findings["valid"] is False
    assert "E042" in str(findings["results"]) and "Source Paths" in str(findings["results"])
    assert not list((repo / "model").rglob("*.md"))
    assert shared_artifact_index([repo]).list_entities() == []


def test_an_item_naming_what_a_refused_item_would_have_made_says_which_it_waits_on(repo: Path) -> None:
    errors = _errors(artifact_bulk_write(items=_items(), dry_run=True, repo_root=str(repo), detail="full"))

    assert errors[5].startswith("Skipped because it names what item 0 of this batch would have created"), errors


def test_a_dry_run_and_a_real_run_refuse_for_the_same_reasons(repo: Path) -> None:
    previewed = artifact_bulk_write(items=_items(), dry_run=True, repo_root=str(repo), detail="full")
    refused = artifact_bulk_write(items=_items(), dry_run=False, repo_root=str(repo), detail="full")

    assert _errors(previewed) == _errors(refused)
    codes = [
        sorted(issue["code"] for result in payload["batch_verification"]["results"] for issue in result["issues"])
        for payload in (previewed, refused)
    ]
    assert codes[0] == codes[1] != []
