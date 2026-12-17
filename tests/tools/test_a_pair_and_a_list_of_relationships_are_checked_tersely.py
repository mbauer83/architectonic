"""Authoring guidance answers a pair in a few lines, a schema once, and a list of relationships in one call.

Before, a pair's answer carried each permitted connection type's guidance and, under every one of them
and every specialization, the same metadata schema block: thousands of tokens for the three lines that
say what may run between two types, so checking fifteen pairs was not affordable. Held here as a client
is answered, over the shipped ontology:

* a pair is answered alone by default, and whole on `detail='full'`;
* the whole answer states each distinct metadata schema once, and names it where it applies;
* `check` answers each relationship's standing as the write of a connection judges it, by the same
  classifier, with routes for a derived one and what may be stored instead for one that may not.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from src.application.modeling.relationship_refusal import ROUTES_NAMED, unpermitted_relationship
from src.domain.ontology_representation.type_words import TYPE_IDS
from src.domain.yaml_documents import parse_yaml
from src.infrastructure.app_bootstrap import process_runtime_catalogs
from src.infrastructure.mcp.mcp_artifact_server import mcp_write
from src.infrastructure.workspace.engagement_repo_template import ensure_arch_repo_defaults
from tests.support.mcp_client_session import call_as_a_client
from tests.tools.test_pair_legality_guidance import _ontology_rest_client

_COMPONENT = "application-component"

@pytest.fixture()
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    root = tmp_path / "engagements" / "ENG-T" / "architecture-repository"
    enterprise = tmp_path / "enterprise" / "architecture-repository"
    for repository in (root, enterprise):
        for directory in ("model", "docs", "diagram-catalog/diagrams"):
            (repository / directory).mkdir(parents=True)
    # The shipped schemata, as a new engagement repository carries them: the whole answer's per-type
    # entries and the schemata it states once are read from these. Without them a type appears only
    # through imported creation guidance, which lives outside the repository and differs per machine.
    ensure_arch_repo_defaults(root)
    monkeypatch.setenv("ARCH_MCP_MODEL_REPO_ROOT", str(root))
    monkeypatch.setenv("ARCH_ENTERPRISE_ROOT", str(enterprise))
    return root


def _guidance(**arguments: object) -> dict[str, Any]:
    result = call_as_a_client(mcp_write, "artifact_authoring_guidance", **arguments)
    text = "".join(getattr(block, "text", "") for block in result.content)
    assert not result.is_error, text[:600]
    answer = parse_yaml(text)
    assert isinstance(answer, dict), text[:200]
    return answer


def _size(answer: dict[str, Any]) -> int:
    return len(json.dumps(answer))


def test_a_pair_is_answered_alone_by_default_and_whole_on_full(repo: Path) -> None:
    terse = _guidance(filter=[_COMPONENT], target=_COMPONENT)
    whole = _guidance(filter=[_COMPONENT], target=_COMPONENT, detail="full")

    assert set(terse) == {"pair_guidance"}
    pair = terse["pair_guidance"]
    assert {key: pair[key] for key in ("outgoing", "incoming", "symmetric")} == {
        key: whole["pair_guidance"][key] for key in ("outgoing", "incoming", "symmetric")
    }
    assert pair["derivation"]["direct"] == whole["pair_guidance"]["derivation"]["direct"]
    assert [(one["connection_type"], one["storable"]) for one in pair["derivation"]["derived"]] == [
        (one["connection_type"], one["storable"]) for one in whole["pair_guidance"]["derivation"]["derived"]
    ]
    assert all("routes" not in one for one in pair["derivation"]["derived"])
    assert whole["connection_types"], "the whole answer carries each permitted type's guidance"
    assert _size(terse) * 4 < _size(whole), (_size(terse), _size(whole))


def test_a_pair_that_cannot_be_asked_is_still_refused_in_the_same_words(repo: Path) -> None:
    refused = _guidance(filter=["motivation"], target=_COMPONENT)

    assert "exactly one concrete entity type" in refused["error"]


def test_each_distinct_metadata_schema_is_stated_once(repo: Path) -> None:
    whole = _guidance(filter=[_COMPONENT], target=_COMPONENT, detail="full")

    entries = whole["connection_types"]
    named = [entry["metadata_schema_key"] for entry in entries] + [
        one["metadata_schema_key"] for entry in entries for one in entry["specializations"]
    ]
    assert len(named) >= 2 and set(named) == set(whole["metadata_schemata"])
    assert len(whole["metadata_schemata"]) < len(named), "types sharing a schema name one statement of it"
    assert all("metadata_schema" not in entry for entry in entries)
    assert all("quarantined" in block for block in whole["metadata_schemata"].values())


def _checked(*triples: tuple[str, str, str]) -> list[dict[str, Any]]:
    asked = [{"source_type": s, "connection_type": c, "target_type": t} for s, c, t in triples]
    return list(_guidance(check=asked)["relationships"])


def test_a_list_of_relationships_is_checked_in_one_call_as_the_write_judges_each(repo: Path) -> None:
    catalogs = process_runtime_catalogs()
    connection_types = sorted(catalogs.ontology.all_connection_type_names())
    triples = [(_COMPONENT, name, target) for target in (_COMPONENT, "data-object") for name in connection_types]

    checked = _checked(*triples)

    assert [(one["source_type"], one["connection_type"], one["target_type"]) for one in checked] == triples
    standings = {one["standing"] for one in checked}
    assert {"permitted", "refused"} <= standings <= {"permitted", "derived-storable", "derived", "refused"}
    for one in checked:
        refusal = unpermitted_relationship(
            catalogs.connections, one["connection_type"], one["source_type"], one["target_type"],
        )
        assert (refusal is None) == (one["standing"] in {"permitted", "derived-storable"}), one
        judged = catalogs.connections.relationship_standing(
            one["source_type"], one["target_type"], one["connection_type"],
        )
        assert one.get("routes", []) == [route.reads(TYPE_IDS) for route in judged.routes[:ROUTES_NAMED]]
        assert one.get("more_routes", 0) == max(len(judged.routes) - ROUTES_NAMED, 0)
        if refusal is not None:
            assert one["permitted"] == list(
                catalogs.connections.permissible_connection_types(one["source_type"], one["target_type"]),
            )
        else:
            assert "permitted" not in one


def test_a_component_flowing_to_a_component_is_checked_as_derived_and_storable(repo: Path) -> None:
    (checked,) = _checked((_COMPONENT, "archimate-flow", _COMPONENT))

    assert checked["standing"] == "derived-storable" and checked["routes"]


def test_a_name_that_is_no_type_is_said_to_be_unknown(repo: Path) -> None:
    (checked,) = _checked(("aplication-component", "archimate-serving", _COMPONENT))

    assert checked["standing"] == "refused" and checked["unknown"] == ["aplication-component"]


def test_fifteen_relationships_are_checked_inside_one_answers_budget(repo: Path) -> None:
    catalogs = process_runtime_catalogs()
    derived = [
        (source, name, target)
        for source in (_COMPONENT, "business-actor") for target in (_COMPONENT, "data-object", "process")
        for name in sorted(catalogs.ontology.all_connection_type_names())
        if catalogs.connections.relationship_standing(source, target, name).derived
    ][:15]
    assert len(derived) == 15, "the shipped ontology derives at least fifteen relationships over these types"

    checked = _checked(*derived)

    assert len(checked) == 15 and all(one["routes"] for one in checked if one["standing"] == "derived")


_CHECKS = "/api/ontology/relationship-checks"


def test_the_rest_check_answers_each_relationship_as_the_tool_does(repo: Path) -> None:
    connection_types = sorted(process_runtime_catalogs().ontology.all_connection_type_names())
    triples = [(_COMPONENT, name, target) for target in (_COMPONENT, "data-object") for name in connection_types]
    triples.append(("aplication-component", "archimate-serving", _COMPONENT))
    asked = [{"source_type": s, "connection_type": c, "target_type": t} for s, c, t in triples]

    response = _ontology_rest_client().post(_CHECKS, json={"relationships": asked})

    assert response.status_code == 200, response.text
    assert response.json() == {"relationships": _checked(*triples)}
    assert {"permitted", "derived-storable", "refused"} <= {one["standing"] for one in response.json()["relationships"]}


@pytest.mark.parametrize("body", [
    {"relationships": []},
    {"relationships": [{"source_type": _COMPONENT, "target_type": _COMPONENT}]},
    {"relationships": [{"source_type": "", "connection_type": "archimate-serving", "target_type": _COMPONENT}]},
    {"relationships": [{"source": _COMPONENT, "connection_type": "archimate-serving", "target_type": _COMPONENT}]},
    {},
])
def test_the_rest_check_refuses_a_question_it_cannot_read(body: dict[str, Any]) -> None:
    assert _ontology_rest_client().post(_CHECKS, json=body).status_code == 422
