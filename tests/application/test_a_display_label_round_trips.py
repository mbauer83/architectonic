"""Whatever an element is called, its display block's label reads back as that name.

The ontologies used to write `label: <name>` bare, so `: ` could make the block invalid YAML. These
tests cover the names a line can hold, the stored fence, and bare labels from before quoting.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from hypothesis import example, given, settings
from hypothesis import strategies as st

from src.application.artifacts.parsing import extract_archimate_label_alias, extract_display_blocks
from src.application.modeling.artifact_write_formatting import format_entity_markdown
from src.domain.ontology_representation.display_block import (
    DisplayBlock,
    UnreadableDisplayBlock,
    fenced_display_body,
    read_display_block,
    relabelled_display_block,
    render_display_block,
)
from src.domain.ontology_representation.ontology_protocol import OntologyModule
from src.domain.yaml_documents import parse_yaml
from src.infrastructure.write.artifact_write.parse_existing import parse_entity_file
from src.ontologies.archimate_4 import module as archimate
from src.ontologies.assurance import module as assurance
from src.ontologies.sysml_v2_min import module as sysml

ALIAS = "APP_Ab12Cd"
MODULES = {"archimate": archimate, "sysml": sysml, "assurance": assurance}

#: Any single line: what a name may be. A double quote is drawn as a single one, by design of the label.
NAMES = st.text(st.characters(exclude_categories=("Cs",), exclude_characters="\n\r"), min_size=1)

#: Names the self-model and the incidents carry, each of which some reader lost.
KNOWN = [
    "Repository Authoring Policy: Required Attribute Defaults",
    "Establish the Request's Principal",
    "Tool Interfaces: MCP, CLI, REST",
    "Billing alias: legacy",
    'Say "hello"',
    "'Tis the season",
    "# 1 priority",
    "Ingest - step # 2",
    "true",
    "1e3",
    "null",
    "- dash",
    "[draft] plan",
    "  padded  ",
    "C:\\path\\to",
    "Zürich: 東京 – café",
    "line\u2028separated",
]


def _expected(name: str) -> str:
    return name.replace('"', "'")


def _stored_block(module: OntologyModule, name: str) -> str:
    """The display block as an entity file holds it, fence included, read back by the record's reader."""
    content = format_entity_markdown(
        artifact_id="APP@1000000001.Ab12Cd.thing", artifact_type="application-component", name=name,
        version="0.1.0", status="draft", last_updated="2026-01-01", summary=None, properties=None,
        notes=None, display_section_id=module.display_section_id,
        display_content=module.render_display_section("application-component", name, ALIAS),
    )
    return extract_display_blocks(content)[module.display_section_id]


def _assert_display_reads_back(module_name: str, block: str, name: str) -> None:
    label = _expected(name)
    assert read_display_block(block) == DisplayBlock(label, ALIAS)
    if module_name == "archimate":
        assert extract_archimate_label_alias({"archimate": block}) == (label, ALIAS)


@pytest.mark.parametrize("module_name", MODULES)
@pytest.mark.parametrize("name", KNOWN)
def test_a_named_element_reads_back(module_name: str, name: str) -> None:
    _assert_display_reads_back(module_name, _stored_block(MODULES[module_name], name), name)


@pytest.mark.parametrize("name", KNOWN)
def test_archimate_writes_a_label_that_yaml_reads_as_text(name: str) -> None:
    block = _stored_block(archimate, name)
    body = fenced_display_body(block)
    assert body is not None
    assert parse_yaml(body) == {"label": _expected(name), "alias": ALIAS}


@pytest.mark.parametrize("module_name", MODULES)
@settings(max_examples=200, deadline=None)
@given(name=NAMES)
@example(name=": ")
def test_any_stored_single_line_name_reads_back(module_name: str, name: str) -> None:
    _assert_display_reads_back(module_name, _stored_block(MODULES[module_name], name), name)


@settings(max_examples=200, deadline=None)
@given(name=NAMES)
def test_a_renamed_element_reads_back_under_its_new_name(name: str) -> None:
    block = relabelled_display_block(_stored_block(archimate, "Before"), name)

    _assert_display_reads_back("archimate", block, name)


@settings(max_examples=200, deadline=None)
@given(name=NAMES)
@example(name='  Owner\'s "draft": #1  ')
@example(name="2026-02-31")
def test_the_written_body_reads_back(name: str) -> None:
    alias = "APP-123"
    body = render_display_block(name, alias)

    assert read_display_block(body) == DisplayBlock(_expected(name), alias)


@pytest.mark.parametrize("name", [*KNOWN[:4], "Ingest # 2", "# 1 priority", "true", "[draft] plan"])
def test_a_bare_label_written_before_quoting_reads_as_written(name: str) -> None:
    block = f"```yaml\nlabel: {name}\nalias: {ALIAS}\n```"

    _assert_display_reads_back("archimate", block, name)


@pytest.mark.parametrize(
    "raw",
    ["label: Test\nalias: [", "[Test, Alias]", "```yaml\nlabel: Test", "label: Test\ncustom-field: 2026-02-31"],
)
def test_an_unreadable_display_block_gives_a_reason(raw: str) -> None:
    result = read_display_block(raw)

    assert isinstance(result, UnreadableDisplayBlock)
    assert result.reason


@pytest.mark.parametrize("language", ["yaml", "yml", ""])
def test_an_edit_carries_the_stored_display_body_forward(tmp_path: Path, language: str) -> None:
    body = "label: Policy: Defaults\nalias: POL_123\ncustom-field: keep this # annotation"
    path = tmp_path / "entity.md"
    path.write_text(f"<!-- §display -->\n\n### archimate\n\n```{language}\n{body}\n```\n", encoding="utf-8")

    parsed = parse_entity_file(path)

    assert parsed.display_section_id == "archimate"
    assert parsed.display_content == body
