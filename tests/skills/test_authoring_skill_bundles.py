"""What the planning, modelling and reverse-modelling skills state beyond tool names is what the product declares.

The skills gate holds the tools and arguments a skill spells. It cannot read the tables and columns a reference
says a stress analysis has, the REST addresses a skill gives for parity, or the status and verdict words it uses.
Each is held here against the product's own declaration:

* `architecture-decisions`: its `SKILL.md` and `references/stress-analysis.md`;
* `architecture-modelling`: its `SKILL.md` and `references/diagrams.md`.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, get_args

from src.application.change_sets.candidate_architecture import CandidateState
from src.domain.diagrams.layout import arrange_intents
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


def test_a_finding_code_no_rule_states_is_reported() -> None:
    assert finding_codes_not_reported("E186 and W999") == {"W999"}


def test_an_address_nothing_serves_is_reported() -> None:
    """The checker itself, on text it must refuse."""
    assert rest_addresses_not_served("`GET /api/no-such-thing` and `/api/nor-this…`") == [
        "GET /api/no-such-thing", "/api/nor-this…",
    ]
