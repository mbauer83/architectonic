"""Whatever an element is called, its display block's label reads back as that name in every reader.

The ontologies wrote `label: <name>` bare, so a name holding `: ` made the block invalid YAML and every
YAML reading of it (`extract_display_section`, the renderer's block reader) lost the label; one holding
an apostrophe was cut short at it by the record's line reader. The pair is held here over the names a
line can hold, not over the names the writer happens to be given today.
"""

from __future__ import annotations

from typing import Any

import pytest
from hypothesis import example, given, settings
from hypothesis import strategies as st

from src.application.artifacts.parsing import extract_archimate_label_alias, extract_display_blocks
from src.application.modeling.artifact_write_formatting import format_entity_markdown
from src.domain.ontology_representation.display_block import relabelled_display_block
from src.domain.ontology_representation.ontology_protocol import OntologyModule
from src.infrastructure.rendering._archimate_includes import parse_archimate_display_block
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


def _labels_read(module_name: str, block: str) -> dict[str, Any]:
    module = MODULES[module_name]
    parsed = module.extract_display_section(block) or {}
    labels: dict[str, Any] = {"extract_display_section": parsed.get("label")}
    if module_name == "archimate":
        labels["record"] = extract_archimate_label_alias({"archimate": block})
        labels["renderer"] = parse_archimate_display_block(block).get("label")
    return labels


def _assert_every_reader_reads(module_name: str, block: str, name: str) -> None:
    labels = _labels_read(module_name, block)
    expected: dict[str, Any] = {reader: _expected(name) for reader in labels}
    if "record" in labels:
        expected["record"] = (_expected(name), ALIAS)
    assert labels == expected


@pytest.mark.parametrize("module_name", MODULES)
@pytest.mark.parametrize("name", KNOWN)
def test_a_named_element_reads_back_by_every_reader(module_name: str, name: str) -> None:
    _assert_every_reader_reads(module_name, _stored_block(MODULES[module_name], name), name)


@pytest.mark.parametrize("module_name", MODULES)
@settings(max_examples=200, deadline=None)
@given(name=NAMES)
@example(name=": ")
def test_any_single_line_name_reads_back_by_every_reader(module_name: str, name: str) -> None:
    _assert_every_reader_reads(module_name, _stored_block(MODULES[module_name], name), name)


@settings(max_examples=200, deadline=None)
@given(name=NAMES)
def test_a_renamed_element_reads_back_under_its_new_name(name: str) -> None:
    block = relabelled_display_block(_stored_block(archimate, "Before"), name)

    _assert_every_reader_reads("archimate", block, name)


@pytest.mark.parametrize("name", KNOWN[:4])
def test_a_bare_label_written_before_quoting_reads_as_written(name: str) -> None:
    label, alias = extract_archimate_label_alias({"archimate": f"```yaml\nlabel: {name}\nalias: {ALIAS}\n```"})

    assert (label, alias) == (name, ALIAS)
