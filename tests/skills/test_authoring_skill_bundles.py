"""What the planning, modelling and reverse-modelling skills state beyond tool names is what the product declares.

The skills gate holds the tools and arguments a skill spells. It cannot read the tables and columns a reference
says a stress analysis has, the REST addresses a skill gives for parity, or the status and verdict words it uses.
Each is held here against the product's own declaration:

* `architecture-decisions`: its `SKILL.md` and `references/stress-analysis.md`;
* `architecture-modelling`: its `SKILL.md`, `references/diagrams.md` and `references/diagram-layout-example.md`;
* `reverse-architecture`: its `SKILL.md` and `references/infrastructure-as-code.md`.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, get_args

from src.application.change_sets.candidate_architecture import CandidateState
from src.domain.diagrams.layout import arrange_intents
from src.domain.diagrams.layout.layout_patch import SECTIONS, read_layout_patch
from src.domain.repository.repo_default_schemata import BASE_DOCUMENT_SCHEMAS
from src.domain.repository.repo_default_stress_analysis import (
    DEGRADES,
    DESIGN_SET,
    FAILS,
    INTEGRATION_ARCHITECTURE,
    NAIVE_ARCHITECTURE,
    STRESS_ANALYSIS,
    STRESS_ANALYSIS_SCHEMA,
    SURVIVES,
    TEST_SET,
)
from src.infrastructure.rest.route_policy import ROUTE_POLICY
from src.infrastructure.skills.catalog import SERVED_SKILLS

DECISIONS = SERVED_SKILLS / "architecture-decisions"
STRESS_REFERENCE = DECISIONS / "references" / "stress-analysis.md"
MODELLING = SERVED_SKILLS / "architecture-modelling"
DIAGRAMS_REFERENCE = MODELLING / "references" / "diagrams.md"
LAYOUT_EXAMPLE = MODELLING / "references" / "diagram-layout-example.md"
REVERSE = SERVED_SKILLS / "reverse-architecture"
INFRASTRUCTURE_REFERENCE = REVERSE / "references" / "infrastructure-as-code.md"
_VERIFIER_SOURCES = Path(__file__).resolve().parents[2] / "src"

_ROUTE = re.compile(r"`(GET|POST|PUT|PATCH|DELETE) (/api/[^`\s]+)`|`(/api/[^`\s]+)`")
_PARAMETER = re.compile(r"\{[^}]+\}")
_CODE = re.compile(r"`([^`]+)`")
#: A family of addresses, written `/api/candidates…`: held as a prefix some served address has.
_FAMILY = "…"
_FINDING_CODE = re.compile(r"\b([EWA]\d{3})\b")
_TYPE_ARGUMENT = re.compile(
    r"""\b(?:artifact_type|target)\s*=\s*["']([a-z0-9-]+)["']|\bfilter\s*=\s*\[["']([a-z0-9-]+)["']\]"""
)
_DIAGRAM_TYPE_ARGUMENT = re.compile(r"""\bdiagram_type\s*=\s*["']([a-z0-9-]+)["']""")


def _catalogue() -> dict[str, Any]:
    from src.infrastructure.mcp.artifact_mcp.write.entity import artifact_help

    return dict(artifact_help())


def _entity_types() -> set[str]:
    return {name for names in _catalogue()["entity_types_by_domain"].values() for name in names}


def _diagram_types() -> set[str]:
    return {entry["name"] for entry in _catalogue()["diagram_types"]}


def finding_codes_not_reported(text: str) -> set[str]:
    """Every verifier code `text` names that no rule under `src/` states."""
    named = set(_FINDING_CODE.findall(text))
    sources = "\n".join(
        path.read_text(encoding="utf-8")
        for folder in ("application/verification", "domain")
        for path in (_VERIFIER_SOURCES / folder).rglob("*.py")
    )
    return {code for code in named if f'"{code}"' not in sources}


def _shape(template: str) -> str:
    return _PARAMETER.sub("{}", template)


def rest_addresses_not_served(text: str) -> list[str]:
    """Every REST address `text` names in code that the route-policy manifest does not serve."""
    served = {(row.method, _shape(row.template)) for row in ROUTE_POLICY}
    templates = {_shape(row.template) for row in ROUTE_POLICY}
    unserved = []
    for method, path, bare in _ROUTE.findall(text):
        if method:
            if (method, _shape(path)) not in served:
                unserved.append(f"{method} {path}")
        elif bare.endswith(_FAMILY):
            if not any(template.startswith(bare.removesuffix(_FAMILY)) for template in templates):
                unserved.append(bare)
        elif _shape(bare) not in templates:
            unserved.append(bare)
    return unserved


def _rows(text: str, first_header: str) -> list[list[str]]:
    """The body rows of the table in `text` whose first header cell is `first_header`."""
    lines = text.splitlines()
    start = next(index for index, line in enumerate(lines) if line.startswith(f"| {first_header} |"))
    rows = []
    for line in lines[start + 2:]:
        if not line.startswith("|"):
            break
        rows.append([cell.strip() for cell in line.strip("|").split("|")])
    return rows


class TestTheStressAnalysisReference:
    text = STRESS_REFERENCE.read_text(encoding="utf-8")

    def test_its_tables_and_columns_are_the_document_types(self) -> None:
        declared = {
            table["name"]: [column["name"] for column in table["columns"]]
            for section in STRESS_ANALYSIS_SCHEMA["sections"]
            for table in section.get("tables", [])
        }
        stated = {
            _CODE.findall(row[0])[0]: _CODE.findall(row[1]) for row in _rows(self.text, "Table")
        }

        assert stated == declared

    def test_its_document_type_and_words_are_declared(self) -> None:
        words = (STRESS_ANALYSIS, DESIGN_SET, TEST_SET, NAIVE_ARCHITECTURE, INTEGRATION_ARCHITECTURE)
        verdicts = (SURVIVES, DEGRADES, FAILS)

        assert all(f"`{word}`" in self.text for word in (*words, *verdicts))

    def test_every_rest_address_it_names_is_served(self) -> None:
        assert _ROUTE.findall(self.text), "the reference names no REST address: the check reads nothing"
        assert rest_addresses_not_served(self.text) == []


class TestThePlanningSkill:
    text = (DECISIONS / "SKILL.md").read_text(encoding="utf-8")

    def test_every_rest_address_it_names_is_served(self) -> None:
        assert _ROUTE.findall(self.text), "the skill names no REST address: the check reads nothing"
        assert rest_addresses_not_served(self.text) == []

    def test_the_states_it_sets_are_each_kinds_own(self) -> None:
        decision = set(BASE_DOCUMENT_SCHEMAS["adr"]["frontmatter_schema"]["properties"]["status"]["enum"])
        candidate = set(get_args(CandidateState))

        assert set(re.findall(r'status="([a-z-]+)"', self.text)) <= decision
        assert set(re.findall(r'"state": "([a-z-]+)"', self.text)) <= candidate
        assert {"draft", "accepted", "superseded"} <= decision and "rejected" in candidate

    def test_a_candidates_description_is_as_long_as_it_says(self) -> None:
        from src.application.change_sets import candidate_architecture

        assert "at most 300 characters" in self.text
        assert candidate_architecture.DESCRIPTION_LIMIT == 300


class TestTheModellingSkill:
    skill = (MODELLING / "SKILL.md").read_text(encoding="utf-8")
    diagrams = DIAGRAMS_REFERENCE.read_text(encoding="utf-8")

    def test_every_rest_address_named_is_served(self) -> None:
        for text in (self.skill, self.diagrams):
            assert _ROUTE.findall(text), "no REST address named: the check reads nothing"
            assert rest_addresses_not_served(text) == []

    def test_every_element_and_diagram_type_passed_is_in_the_catalogue(self) -> None:
        text = self.skill + self.diagrams
        elements = {first or second for first, second in _TYPE_ARGUMENT.findall(text)}
        diagrams = set(_DIAGRAM_TYPE_ARGUMENT.findall(text))

        assert elements and elements <= _entity_types()
        assert diagrams and diagrams <= _diagram_types()

    def test_the_diagram_types_the_reference_chooses_between_are_the_catalogues(self) -> None:
        choosing = self.diagrams.split("## Choosing", 1)[1].split("\n## ", 1)[0]
        named = {word for word in _CODE.findall(choosing) if re.fullmatch(r"[a-z0-9-]+", word)} - {"assurance"}

        assert named and named <= _diagram_types() | {"viewpoint"}

    def test_the_arrange_intents_are_the_ones_arranging_takes(self) -> None:
        arranging = self.diagrams.split("## Arranging", 1)[1].split("\n## ", 1)[0]
        declared = set(arrange_intents._FIELDS)  # noqa: SLF001 - the declaration is the subject
        named = {word for word in _CODE.findall(arranging) if word in declared or word.endswith("_grouping")}

        assert named == declared

    def test_every_finding_code_named_is_one_the_verifier_reports(self) -> None:
        assert _FINDING_CODE.findall(self.skill + self.diagrams)
        assert finding_codes_not_reported(self.skill + self.diagrams) == set()

    def test_the_statuses_are_an_elements(self) -> None:
        status = self.skill.split("**Status.**", 1)[1].split("\n\n", 1)[0]

        assert set(_CODE.findall(status)) == set(_catalogue()["conventions"]["statuses"])


class TestTheLayoutExample:
    """The worked example's patches are layout patches the product reads, and the reference's table of
    sections and route parts is the layout block's."""

    example = LAYOUT_EXAMPLE.read_text(encoding="utf-8")
    arranging = DIAGRAMS_REFERENCE.read_text(encoding="utf-8").split("## Arranging", 1)[1].split("\n## ", 1)[0]

    def test_every_patch_it_states_is_read_as_a_layout_patch(self) -> None:
        patches = [json.loads(body) for body in re.findall(r"patch=(\{.*?\n\})\)", self.example, re.DOTALL)]

        assert len(patches) == 2
        for patch in patches:
            assert not read_layout_patch(patch).is_empty()

    def test_the_route_it_states_holds_every_part_a_route_has(self) -> None:
        (route,) = [
            entry["value"] for body in re.findall(r"patch=(\{.*?\n\})\)", self.example, re.DOTALL)
            for entry in json.loads(body).get("relations", {}).values()
        ]

        assert {"from", "to", "via", "label"} <= set(route)

    def test_the_sections_and_route_parts_named_are_the_layout_blocks(self) -> None:
        named = set(_CODE.findall(self.arranging))

        assert set(SECTIONS) <= named
        assert {"from", "to", "via", "label", "from_text", "to_text"} <= {word.strip('"') for word in named}


class TestTheReverseModellingSkill:
    skill = (REVERSE / "SKILL.md").read_text(encoding="utf-8")
    infrastructure = INFRASTRUCTURE_REFERENCE.read_text(encoding="utf-8")

    def test_every_type_the_infrastructure_mapping_assigns_is_an_element_type(self) -> None:
        rows = _rows(self.infrastructure, "In the code")
        assigned = {word for row in rows for word in _CODE.findall(row[1])}
        domains = {first or second for first, second in _TYPE_ARGUMENT.findall(self.infrastructure)}

        assert len(rows) >= 5 and all(_CODE.findall(row[1]) for row in rows)
        assert assigned <= _entity_types()
        assert domains and domains <= set(_catalogue()["entity_types_by_domain"])

    def test_every_other_type_and_relation_it_names_is_declared(self) -> None:
        named = {word for word in _CODE.findall(self.infrastructure) if re.fullmatch(r"[a-z]+(-[a-z]+)+", word)}
        relations = {name for names in _catalogue()["connection_types_by_language"].values() for name in names}

        assert any(word.startswith("archimate-") for word in named)
        assert named <= _entity_types() | relations

    def test_the_source_citation_is_the_one_the_verifier_reads(self) -> None:
        from src.domain.source_evidence import block as source_evidence

        keys = set(_CODE.findall(self.skill)) & {"Source Repository", "Source Revision", "Source Paths"}

        assert keys == {
            source_evidence.SOURCE_REPOSITORY, source_evidence.SOURCE_REVISION, source_evidence.SOURCE_PATHS,
        }
        assert finding_codes_not_reported(self.skill) == set() and _FINDING_CODE.findall(self.skill)

    def test_the_status_it_gives_a_removed_resource_is_an_elements(self) -> None:
        assert "`deprecated`" in self.skill and "`draft`" in self.skill
        assert {"deprecated", "draft"} <= set(_catalogue()["conventions"]["statuses"])


def test_a_finding_code_no_rule_states_is_reported() -> None:
    assert finding_codes_not_reported("E186 and W999") == {"W999"}


def test_an_address_nothing_serves_is_reported() -> None:
    """The checker itself, on text it must refuse."""
    assert rest_addresses_not_served("`GET /api/no-such-thing` and `/api/nor-this…`") == [
        "GET /api/no-such-thing", "/api/nor-this…",
    ]
