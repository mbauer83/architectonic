"""B205 — a diagram whose `entity-ids-used` names an entity its body does not draw is reported (E309).

Two projected C4 diagrams of the self-model recorded two dozen entities their bodies did not draw, and the
verifier reported none of them, for two reasons:

* E309 was asked only of a body that declares its elements, and a C4 body is rendered from its own
  records — although it declares each model element it draws under that element's display alias;
* it found each entity's alias by reading the entity's file under the diagram's path two levels up,
  which is the repository only for a diagram stored directly in the catalogue. For one in a group's
  folder it looked in the catalogue and found nothing.

The alias is now the model's record's, and a body draws an entity by declaring its alias or by a part a
binding ties to it — a lifeline, a classifier, an action is named by its diagram-local id.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import pytest

from src.application.verification.artifact_verifier_rules import check_puml_structure
from src.application.verification.artifact_verifier_types import VerificationResult

DRAWN = "APP@1000000000.AaaAaa.drawn"
STALE = "APP@1000000001.BbbBbb.stale"
BOUND = "APP@1000000002.CccCcc.bound"
ALIASES = {DRAWN: "APP_AaaAaa", STALE: "APP_BbbBbb", BOUND: "APP_CccCcc"}


@lru_cache(maxsize=1)
def _diagram_types():
    from src.infrastructure.app_bootstrap import build_module_registry, build_runtime_catalogs  # noqa: PLC0415

    return build_runtime_catalogs(build_module_registry()).diagram_types


def _diagram(diagram_type: str, *, bindings: str = "") -> str:
    return f"""---
artifact-id: CC@1000000009.DdDdDd.containers
artifact-type: diagram
name: Containers
diagram-type: {diagram_type}
entity-ids-used:
- {DRAWN}
- {STALE}
- {BOUND}
{bindings}---
@startuml
title Containers
Container(APP_AaaAaa, "Drawn", "Python")
lane_1 -> lane_2
@enduml
"""


_BOUND = f"""bindings:
- id: b1
  subject: {{kind: entity, id: lane_1}}
  correspondence_kind: represents
  target: {{entity_id: {BOUND}}}
- id: malformed
  subject: {{kind: nothing}}
"""


def _reported(diagram_type: str, *, bindings: str = "") -> list[str]:
    # In a group's folder, where the old lookup looked in the catalogue rather than the repository.
    path = Path("repo/diagram-catalog/diagrams/platform-core/CC@1000000009.DdDdDd.containers.puml")
    content = _diagram(diagram_type, bindings=bindings)
    from src.domain.repository.frontmatter import parse_frontmatter  # noqa: PLC0415

    result = VerificationResult(path=path, file_type="diagram")
    check_puml_structure(
        content, parse_frontmatter(content), result, str(path), diagram_type_catalog=_diagram_types(),
        display_alias_of=ALIASES.get,
    )
    return [issue.message for issue in result.issues if issue.code == "E309"]


def test_a_c4_diagram_recording_an_entity_it_does_not_draw_is_reported() -> None:
    reported = _reported("c4-container")

    assert any(STALE in message for message in reported), reported
    assert not any(DRAWN in message for message in reported), reported


def test_an_entity_a_binding_draws_a_part_for_is_drawn() -> None:
    reported = _reported("c4-container", bindings=_BOUND)

    assert not any(BOUND in message for message in reported), reported
    assert any(STALE in message for message in reported), reported


def test_an_entity_the_model_does_not_hold_is_left_to_the_reference_rules() -> None:
    path = Path("repo/diagram-catalog/diagrams/CC@1000000009.DdDdDd.containers.puml")
    content = _diagram("c4-container")
    from src.domain.repository.frontmatter import parse_frontmatter  # noqa: PLC0415

    result = VerificationResult(path=path, file_type="diagram")
    check_puml_structure(
        content, parse_frontmatter(content), result, str(path), diagram_type_catalog=_diagram_types(),
        display_alias_of=lambda _id: None,
    )

    assert [issue for issue in result.issues if issue.code == "E309"] == []


#: Every way the owning reader (`puml_alias_declarations`) lets a body declare an alias, stated over what
#: PlantUML permits after it rather than over what a renderer emits today: a junction's coloured circle,
#: the compound colour a reading lens writes, a stereotype, a block opener, a label holding the word "as",
#: a sprite before the name, a hyphen in the alias, and the macro form that puts the alias first.
_DECLARATION_FORMS = {
    "junction": 'circle " " as {alias} #252327',
    "compound colour": 'rectangle "Drawn" <<function>> as {alias} #back:E6F3FF;line:000000;text:000000',
    "stereotype after the alias": 'rectangle "Drawn" as {alias} <<Note>>',
    "block opener": 'rectangle "Drawn" as {alias} #E6F3FF {{\n}}',
    "label holding the word as": 'rectangle "Drawn as Drawn" as {alias}',
    "sprite before the name": 'rectangle "<$archimate_goal{{scale=1.2}}> Drawn" as {alias}',
    "macro": 'Container({alias}, "Drawn", "Python")',
}


@pytest.mark.parametrize("form", sorted(_DECLARATION_FORMS))
@pytest.mark.parametrize("alias", ["APP_AaaAaa", "APP_Aaa-Aa"])
def test_a_recorded_entity_declared_in_any_permitted_form_is_drawn(form: str, alias: str) -> None:
    """The round trip: the alias the record states, declared in a body as the syntax permits, is seen
    as drawn. A reading that anchored the alias to the line's end lost every decorated form here."""
    path = Path("repo/diagram-catalog/diagrams/CC@1000000009.DdDdDd.containers.puml")
    declaration = _DECLARATION_FORMS[form].format(alias=alias)
    content = f"""---
artifact-id: CC@1000000009.DdDdDd.containers
artifact-type: diagram
name: Containers
diagram-type: archimate-application
entity-ids-used:
- {DRAWN}
---
@startuml
title Containers
{declaration}
@enduml
"""
    from src.domain.repository.frontmatter import parse_frontmatter  # noqa: PLC0415

    result = VerificationResult(path=path, file_type="diagram")
    check_puml_structure(
        content, parse_frontmatter(content), result, str(path), diagram_type_catalog=_diagram_types(),
        display_alias_of={DRAWN: alias}.get,
    )

    assert [issue.message for issue in result.issues if issue.code == "E309"] == []
