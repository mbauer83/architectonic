"""A derived relationship in the model: refused or stored, and said to be derived wherever it is read.

The ontology states which relationships hold directly between two element types. The rest of what it
permits is derived — a chain of direct relationships with the elements in between left out — and of
those a model may store only the ones the ontology lists. So a write of an unlisted derived
relationship is refused and told what it follows from; a listed one is stored, reads as derived, and
earns advice rather than a finding; and a relationship the ontology derives nowhere is refused as it
always was. Every repository here is one the test writes.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import pytest

from src.application.verification.advice_report import element_advice
from src.application.verification.artifact_verifier import ArtifactVerifier
from src.application.verification.artifact_verifier_registry import ArtifactRegistry
from src.infrastructure.artifact_index import shared_artifact_index
from src.infrastructure.mcp import mcp_artifact_server as mcp
from tests.tools.test_pair_legality_guidance import _ontology_rest_client

_SERVING, _ASSIGNMENT, _REALIZATION = "archimate-serving", "archimate-assignment", "archimate-realization"
_ADVICE = "A127"


@lru_cache(maxsize=1)
def _catalogs():
    from src.infrastructure.app_bootstrap import build_runtime_catalogs, get_module_registry  # noqa: PLC0415

    return build_runtime_catalogs(get_module_registry())


@pytest.fixture()
def repo(tmp_path: Path) -> Path:
    root = tmp_path / "engagements" / "ENG-DERIVED" / "architecture-repository"
    (root / "model").mkdir(parents=True)
    (root / "diagram-catalog" / "diagrams").mkdir(parents=True)
    return root


def _entity(repo: Path, artifact_type: str, name: str, **more: object) -> str:
    result = mcp.artifact_create_entity(
        artifact_type=artifact_type, name=name, summary=f"Summary for {name}",
        dry_run=False, repo_root=str(repo), **more,
    )
    assert result["wrote"], result
    return str(result["artifact_id"])


def _relate(repo: Path, source: str, connection_type: str, target: str, *, dry_run: bool = False) -> dict:
    return mcp.artifact_add_connection(
        source_entity=source, target_entity=target, connection_type=connection_type,
        description="Stated by the test.", dry_run=dry_run, repo_root=str(repo),
    )


def _refusal(repo: Path, source: str, connection_type: str, target: str) -> str:
    with pytest.raises(ValueError) as refused:
        _relate(repo, source, connection_type, target)
    return str(refused.value)


def _verified(repo: Path, source: str):
    registry = ArtifactRegistry(shared_artifact_index(repo))
    outgoing = next(repo.rglob(f"{source}.outgoing.md"))
    return ArtifactVerifier(registry, catalogs=_catalogs()).verify_outgoing_file(outgoing)


# ── a derived relationship the model may not store ────────────────────────────


def test_an_unlisted_derived_relationship_is_refused_with_the_routes_it_follows_from(repo: Path) -> None:
    component = _entity(repo, "business-actor", "Billing Clerk")
    process = _entity(repo, "process", "Settle Invoices")

    refusal = _refusal(repo, component, _SERVING, process)

    assert "is not permitted from 'business-actor' to 'process'" in refusal
    assert "It is a derived relationship, which the model does not store" in refusal
    assert "a diagram may draw the derived one" in refusal
    # Several routes, alternatives and not steps: each ends in a service serving the process.
    assert refusal.count(f"service {_SERVING} process") >= 2 and "; or " in refusal


def test_the_dry_run_refuses_it_in_the_same_words(repo: Path) -> None:
    component = _entity(repo, "business-actor", "Billing Clerk")
    process = _entity(repo, "process", "Settle Invoices")

    with pytest.raises(ValueError) as refused:
        _relate(repo, component, _SERVING, process, dry_run=True)

    assert str(refused.value) == _refusal(repo, component, _SERVING, process)


def test_a_relationship_the_ontology_derives_nowhere_is_refused_as_before(repo: Path) -> None:
    passive = _entity(repo, "business-object", "Invoice")
    process = _entity(repo, "process", "Settle Invoices")

    refusal = _refusal(repo, passive, _SERVING, process)

    assert refusal == (
        f"Relationship '{_SERVING}' is not permitted from 'business-object' to 'process'. "
        "Permitted alternatives: archimate-association."
    )


# ── a derived relationship the ontology lets a model store ────────────────────


def test_a_listed_derived_relationship_is_stored_and_earns_advice_not_a_finding(repo: Path) -> None:
    one = _entity(repo, "application-component", "Billing Engine", status="active")
    other = _entity(repo, "application-component", "Ledger", status="active")

    assert _relate(repo, one, _SERVING, other)["wrote"]
    result = _verified(repo, one)

    assert result.valid and not result.errors and not result.warnings
    (advice,) = result.advice
    assert advice.code == _ADVICE
    said = "serving from 'Billing Engine' to 'Ledger' is a derived relationship: it stands for "
    assert advice.message.startswith(said)
    assert "The model holds none of these between the two elements" in advice.message
    # Said in the ontology's words, as the entity page's lines are: no type is named by its id.
    assert "archimate-" not in advice.message and "application-component" not in advice.message
    assert "application component" in advice.message


def test_a_component_flowing_to_a_component_is_stored_and_earns_advice(repo: Path) -> None:
    one = _entity(repo, "application-component", "Billing Engine", status="active")
    other = _entity(repo, "application-component", "Ledger", status="active")

    assert _relate(repo, one, "archimate-flow", other)["wrote"]
    result = _verified(repo, one)

    assert result.valid and not result.errors and not result.warnings
    (advice,) = result.advice
    assert advice.code == _ADVICE
    assert advice.message.startswith("flow from 'Billing Engine' to 'Ledger' is a derived relationship")


def test_the_advice_says_when_the_route_is_modelled_too(repo: Path) -> None:
    """The component is assigned to a role, the role to a function: the stored component-to-function
    assignment then repeats what the two say."""
    component = _entity(repo, "application-component", "Billing Engine")
    role = _entity(repo, "role", "Biller")
    function = _entity(repo, "function", "Raise Invoice")
    for source, target in ((component, role), (role, function), (component, function)):
        assert _relate(repo, source, _ASSIGNMENT, target)["wrote"]

    (advice,) = _verified(repo, component).advice

    assert "is a derived relationship, and the model also holds what it follows from" in advice.message
    assert "(application component assignment role + role assignment function)" in advice.message


def test_a_direct_relationship_earns_no_advice(repo: Path) -> None:
    role = _entity(repo, "role", "Biller")
    function = _entity(repo, "function", "Raise Invoice")

    assert _relate(repo, role, _ASSIGNMENT, function)["wrote"]

    assert _verified(repo, role).advice == []


def test_a_component_composed_into_a_grouping_earns_no_advice(repo: Path) -> None:
    """A relationship to or from a grouping stands for relationships with its members. It is no chain of
    direct relationships with elements left out, so nothing about it is derived."""
    component = _entity(repo, "application-component", "Billing Engine", status="active")
    grouping = _entity(repo, "grouping", "Invoicing", status="active")
    other = _entity(repo, "application-component", "Ledger", status="active")

    assert _relate(repo, component, "archimate-composition", grouping)["wrote"]
    assert _relate(repo, grouping, _SERVING, other)["wrote"]

    for source in (component, grouping):
        result = _verified(repo, source)
        assert result.valid and not result.errors and not result.warnings
        assert result.advice == [], [issue.message for issue in result.advice]


def test_authoring_guidance_reads_a_relationship_to_a_grouping_as_direct() -> None:
    answer = mcp.artifact_authoring_guidance(filter=["application-component"], target="grouping", detail="full")
    derivation = answer["pair_guidance"]["derivation"]

    assert {"archimate-composition", _SERVING, _ASSIGNMENT} <= set(derivation["direct"])
    assert derivation["derived"] == []


def test_the_element_reads_its_derived_relationships_as_open_advice(repo: Path) -> None:
    one = _entity(repo, "application-component", "Billing Engine")
    other = _entity(repo, "application-component", "Ledger")
    _relate(repo, one, _SERVING, other)
    index = shared_artifact_index(repo)

    advice = element_advice(index.get_entity(one), index, _catalogs())

    assert [issue.code for issue in advice.open] == [_ADVICE]


def test_an_element_that_acknowledged_the_advice_is_not_told_again(repo: Path) -> None:
    one = _entity(
        repo, "application-component", "Billing Engine",
        accepted_advice=[{"code": _ADVICE, "reason": "The interface between the two is not worth modelling."}],
    )
    other = _entity(repo, "application-component", "Ledger")
    _relate(repo, one, _SERVING, other)

    assert _verified(repo, one).advice == []


# ── asking before writing ─────────────────────────────────────────────────────


def _derived(pair: dict, connection_type: str) -> dict:
    return next(entry for entry in pair["derivation"]["derived"] if entry["connection_type"] == connection_type)


def test_authoring_guidance_classifies_the_pair() -> None:
    answer = mcp.artifact_authoring_guidance(filter=["business-actor"], target="process", detail="full")
    pair = answer["pair_guidance"]

    assert "archimate-association" in pair["derivation"]["direct"]
    serving = _derived(pair, _SERVING)
    assert serving["storable"] is False and serving["routes"]
    assert _SERVING not in pair["outgoing"]


def test_authoring_guidance_marks_a_storable_derived_relationship() -> None:
    answer = mcp.artifact_authoring_guidance(filter=["application-component"], target="application-component")
    pair = answer["pair_guidance"]

    assert _derived(pair, _SERVING)["storable"] is True
    assert _SERVING in pair["outgoing"]


def test_the_rest_pair_read_classifies_the_pair_as_the_guidance_does() -> None:
    guided = mcp.artifact_authoring_guidance(filter=["application-component"], target="process", detail="full")

    response = _ontology_rest_client().get(
        "/api/ontology/pairs", params={"source_type": "application-component", "target_type": "process"}
    )

    assert response.status_code == 200
    assert response.json()["derivation"] == guided["pair_guidance"]["derivation"]
