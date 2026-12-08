"""What the `assurance` and `security-signals` skills bundle names is what the product declares.

The skills gate holds tool names, arguments and the edge types passed to `assurance_add_edge`. A method
reference also names node types, reference types, analysis methods, guidance topics, guidewords,
dispositions, risk scales and verifier codes, and the CI example names a route, its body and its refusals.
Each is held here against the product's own declaration, so a renamed value fails here instead of at an
agent following the reference:

* `assurance/references/stpa.md`, `cast.md`, `fmea.md`, `grc.md`, `assurance-case.md` and the skill's
  `SKILL.md`;
* `security-signals/references/ci-ingest.md`.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from src.application.assurance import guidance
from src.application.verification import assurance_findings
from src.domain.assurance.assurance_analysis import ANALYSIS_METHODS
from src.domain.assurance.constraint_dispositions import CONSTRAINT_DISPOSITION_SLUGS
from src.domain.assurance.failure_modes import FAILURE_GUIDEWORD_SLUGS, PERSISTED_ASSESSMENT_STATES
from src.domain.assurance.uca_guidewords import UCA_GUIDEWORD_SLUGS
from src.domain.repository.repo_default_assurance_schemata import ASSURANCE_ATTRIBUTE_SCHEMATA
from src.domain.yaml_documents import parse_yaml
from src.infrastructure.assurance.signal_ingest import INGEST_STATUS_CODES
from src.infrastructure.rest.route_policy import ROUTE_POLICY
from src.infrastructure.rest.routers.assurance._signals_routes import IngestSignalsBody
from src.infrastructure.skills.catalog import SERVED_SKILLS

ASSURANCE = SERVED_SKILLS / "assurance"
METHOD_REFERENCES = ("stpa.md", "cast.md", "fmea.md", "grc.md", "assurance-case.md")
CI_INGEST = SERVED_SKILLS / "security-signals" / "references" / "ci-ingest.md"
_ONTOLOGY = Path(__file__).resolve().parents[2] / "src" / "ontologies" / "assurance"


def _texts() -> dict[str, str]:
    files = [ASSURANCE / "SKILL.md", *(ASSURANCE / "references" / name for name in METHOD_REFERENCES)]
    return {path.name: path.read_text(encoding="utf-8") for path in files}


def _values(argument: str) -> set[tuple[str, str]]:
    pattern = re.compile(rf"""\b{argument}\s*=\s*["']([A-Za-z0-9-]+)["']""")
    return {(name, value) for name, text in _texts().items() for value in pattern.findall(text)}


def _yaml(name: str) -> dict[str, object]:
    with (_ONTOLOGY / name).open(encoding="utf-8") as handle:
        return dict(parse_yaml(handle))


def _enum(schema: str, attribute: str) -> set[str]:
    return set(ASSURANCE_ATTRIBUTE_SCHEMATA[schema]["properties"][attribute]["enum"])


@pytest.mark.parametrize(
    ("argument", "declared"),
    [
        ("node_type", lambda: set(_yaml("entities.yaml")["entity_types"])),  # type: ignore[arg-type]
        ("ref_type", lambda: set(_yaml("connections.yaml")["reference_types"])),  # type: ignore[arg-type]
        ("method", lambda: set(ANALYSIS_METHODS)),
        ("uca_type", lambda: set(UCA_GUIDEWORD_SLUGS)),
        ("failure_type", lambda: set(FAILURE_GUIDEWORD_SLUGS)),
        ("disposition", lambda: set(CONSTRAINT_DISPOSITION_SLUGS)),
        ("mode", lambda: _enum("attributes.failure-mode.schema.json", "mode")),
    ],
)
def test_every_value_a_reference_passes_is_declared(argument: str, declared: object) -> None:
    named = _values(argument)
    assert named, f"no reference passes {argument}: the check reads nothing"
    allowed = declared()  # type: ignore[operator]

    assert {(where, value) for where, value in named if value not in allowed} == set()


def test_every_guidance_topic_named_is_one_the_product_answers() -> None:
    named = {value for _where, value in _values("topic")}

    assert named and named <= set(guidance._GUIDANCE)  # noqa: SLF001 - the topic table is the declaration


def test_every_verifier_code_named_is_one_the_verifier_reports() -> None:
    codes = {
        kind.code for kind in vars(assurance_findings).values()
        if isinstance(kind, assurance_findings.AssuranceFindingKind)
    }
    named = {code for text in _texts().values() for code in re.findall(r"\b([EW]5\d\d)\b", text)}

    assert named and named <= codes, sorted(named - codes)


def test_the_risk_scales_and_treatments_are_the_schemas() -> None:
    text = _texts()["grc.md"]
    for attribute, phrase in (("likelihood", "`likelihood` is one of "), ("impact", "`impact` one of "),
                              ("treatment", "`treatment` is ")):
        stated = re.split(r"[.;]", text.split(phrase, 1)[1], maxsplit=1)[0].replace(" or ", ", ").replace("\n", " ")
        words = {word.strip() for word in stated.split(",")}
        assert words == _enum("attributes.risk.schema.json", attribute), attribute


def test_a_dismissed_failure_mode_is_recorded_as_the_schema_spells_it() -> None:
    text = _texts()["fmea.md"]

    assert '"assessment_state": "not-credible"' in text and "not-credible" in PERSISTED_ASSESSMENT_STATES
    for attribute in ("dismissed_by", "dismissal_rationale"):
        assert attribute in ASSURANCE_ATTRIBUTE_SCHEMATA["attributes.failure-mode.schema.json"]["properties"]
        assert f'"{attribute}"' in text


class TestTheCiIngestExample:
    text = CI_INGEST.read_text(encoding="utf-8")

    def test_the_route_it_posts_to_is_served(self) -> None:
        [path] = re.findall(r'"\$ARCH_URL(/api/[^"]+)"', self.text)
        template = re.sub(r"\$ARCH_ANCHOR", "{arch_artifact_id}", path)

        assert ("POST", template) in {(row.method, row.template) for row in ROUTE_POLICY}

    def test_the_body_it_sends_is_the_routes_body(self) -> None:
        sent = set(re.findall(r"\{bom: \., request_id: \$run, source: \"ci\"\}", self.text))
        assert sent, "the example's jq body changed: re-read it against the route"
        declared = set(IngestSignalsBody.model_fields)

        assert {"bom", "request_id", "source"} <= declared
        for key in ("bom", "vulnerabilities", "request_id", "source"):
            assert key in declared and f"`{key}`" in self.text

    def test_the_refusals_it_names_are_the_ingests(self) -> None:
        assert INGEST_STATUS_CODES["conflict"] == 409 and "409\n`conflict`" in self.text.replace("409 `", "409\n`")
        assert INGEST_STATUS_CODES["invalid"] == 422 and "422 `validation_error`" in self.text

    def test_the_token_and_the_engagement_address_are_the_backends(self) -> None:
        from src.infrastructure.backend import authentication

        assert authentication._BEARER.match("Bearer abc")  # noqa: SLF001 - the header the backend reads
        assert "Authorization: Bearer $ARCH_TOKEN" in self.text
        assert "/e/<engagement>/" in self.text
