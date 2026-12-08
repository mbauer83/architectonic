"""An entity's display alias is read as its writer wrote it, by the one reader of a display block.

The writer states an element's label and alias on two lines of its display block, the label first and
unquoted: `label: <name>` then `alias: <alias>`. Two readers searched the block for the first `alias:`
anywhere — the record's parser and the relation rule's own copy — so a name that says "alias:" was read
as the alias, and a diagram drawing the element under the alias it was written with lost it. Held here
as the round trip, over a name the writer permits.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from src.application.artifacts.parsing import extract_archimate_label_alias, stated_display_alias
from src.application.verification._verifier_rules_puml_relations import _build_alias_lookup
from src.application.verification.artifact_verifier_registry import ArtifactRegistry
from src.infrastructure.artifact_index import shared_artifact_index
from src.infrastructure.mcp import mcp_artifact_server as mcp

_NAME = "Billing alias: legacy"


@pytest.fixture()
def repo(tmp_path: Path) -> Path:
    root = tmp_path / "engagements" / "ENG-T" / "architecture-repository"
    (root / "model").mkdir(parents=True)
    (root / "diagram-catalog" / "diagrams").mkdir(parents=True)
    return root


def _written(repo: Path) -> tuple[str, str]:
    """The element, and the alias its writer gave it (`PREFIX_random`)."""
    made = mcp.artifact_create_entity(
        artifact_type="application-component", name=_NAME, dry_run=False, repo_root=str(repo),
    )
    assert made["wrote"], made
    artifact_id = str(made["artifact_id"])
    alias = f"APP_{artifact_id.split('.')[1]}"
    assert f"alias: {alias}" in (repo / str(made["path"])).read_text(encoding="utf-8")
    return artifact_id, alias


def test_the_record_holds_the_alias_it_was_written_with(repo: Path) -> None:
    artifact_id, alias = _written(repo)

    record = ArtifactRegistry(shared_artifact_index([repo])).get_entity(artifact_id)

    assert record is not None and record.display_alias == alias
    assert record.display_label == _NAME


def test_the_relation_rule_resolves_the_alias_it_was_written_with(repo: Path) -> None:
    artifact_id, alias = _written(repo)
    registry = ArtifactRegistry(shared_artifact_index([repo]))

    lookup = _build_alias_lookup("", {"entity-ids-used": [artifact_id]}, registry, {})

    assert lookup.get(alias) == artifact_id
    assert "legacy" not in lookup


def test_another_modules_block_states_its_alias_too() -> None:
    """The relation rule resolved the alias of any module's block, not only ArchiMate's; kept."""
    blocks = {"sysml": "```yaml\nlabel: Pump alias: old\nalias: PRT_ab12cd\n```"}

    assert stated_display_alias(blocks) == "PRT_ab12cd"
    assert extract_archimate_label_alias(blocks) == ("", "")
