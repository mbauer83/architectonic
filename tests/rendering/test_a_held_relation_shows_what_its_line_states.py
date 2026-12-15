"""A relation a diagram holds itself shows what its line states, on the diagram page and in a portable file alike.

The page shows a selected relation from the row its context read serves (`picture_context.drawn_relations`). A
relation the diagram holds states more on its line than a model connection's row carried: a data-type
association's multiplicity and role at each end and its label, a decision arm's condition, a standalone C4
relation's label. The row carries them, and the file carries the row's fields under the same names, so the
two surfaces read one thing.

A standalone C4 view's relations state no type — they are written `{id, source, target, label?}` — and were
extracted as nothing: its page had no row for any of them and its file carried none.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from src.application.artifacts.repository import ArtifactRepository
from src.application.artifacts.visibility import UNRESTRICTED
from src.infrastructure.artifact_index import shared_artifact_index
from src.infrastructure.mcp import mcp_artifact_server as mcp
from src.infrastructure.picture_reading.portable_file import ReaderBundle
from src.infrastructure.rest.routers import state as s
from src.infrastructure.rest.routers.diagrams import _portable
from src.infrastructure.rest.routers.diagrams.router import router as diagrams_router
from tests.support.api_app import build_api_app
from tests.support.rendered_pictures import plantuml_available
from tests.support.rest_state import reset_state_for_test

pytestmark = pytest.mark.skipif(not plantuml_available(), reason="plantuml.jar not found")

_DATA = re.compile(r'<script type="application/json" id="pr-data">(.*?)</script>', re.DOTALL)

#: What a held relation's line states, by the names the page's row serves them under.
_LINE_WORDS = ("label", "src_multiplicity", "tgt_multiplicity", "src_role", "tgt_role")


@pytest.fixture(autouse=True)
def _a_built_reader(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(_portable, "reader_bundle", lambda: ReaderBundle(script="/* r */", style="/* s */"))


def _diagram(repo: Path, diagram_type: str, name: str, **statements: object) -> str:
    created = mcp.artifact_create_diagram(
        diagram_type=diagram_type, name=name, dry_run=False, repo_root=str(repo), **statements,
    )
    assert created["wrote"], created
    return str(created["artifact_id"])


def _link(kind: str, source: str, target: str, local: str, **stated: str) -> dict[str, str]:
    return {"id": local, "conn_type": kind, "source": source, "target": target, **stated}


@pytest.fixture(scope="module")
def diagrams(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, dict[str, str]]:
    """A diagram of each type whose relations it holds, written once for the module: no test writes."""
    repo = tmp_path_factory.mktemp("held-relations") / "engagements" / "ENG-T" / "architecture-repository"
    (repo / "model").mkdir(parents=True)
    (repo / "diagram-catalog" / "diagrams").mkdir(parents=True)
    order, customer = "CLF@1790000000.HldRl1.order", "CLF@1790000000.HldRl2.customer"
    bank, account = "CLF@1790000000.HldRl3.bank", "CLF@1790000000.HldRl4.account"
    classifier = {"classifier_kind": "class", "internal_consistency_criteria": [], "external_consistency_criteria": []}
    datatype = _diagram(repo, "datatype", "Purchases", diagram_entities={"classifier": [
        {"id": order, "label": "Order", **classifier}, {"id": customer, "label": "Customer", **classifier},
        {"id": bank, "label": "Bank", **classifier}, {"id": account, "label": "Account", **classifier},
    ]}, diagram_connections=[_link(
        "dt-association", customer, order, "as1", label="places", src_multiplicity="1", tgt_multiplicity="0..*",
        src_role="buyer", tgt_role="orders",
    ), {**_link("dt-association", bank, account, "as2", note="Held per branch."), "tgt_navigable": True,
        "src_qualifiers": [{"name": "account number", "type": "String"}]}])
    activity = _diagram(repo, "activity", "Fulfilment", diagram_entities={
        "swimlane": [{"id": "desk", "label": "Desk"}],
        "action": [{"id": "pick", "label": "Pick"}, {"id": "pack", "label": "Pack"}, {"id": "ship", "label": "Ship"}],
        "decision": [{"id": "d1", "condition": "In stock?", "then_label": "yes", "else_label": "no"}],
    }, diagram_connections=[
        _link("step-flow", "pick", "d1", "f1"), _link("step-then", "d1", "pack", "t1"),
        _link("step-else", "d1", "ship", "e1"),
        *(_link("step-in-lane", step, "desk", f"l-{step}") for step in ("pick", "pack", "ship", "d1")),
    ])
    c4 = _diagram(repo, "c4-container", "Shop", diagram_entities={
        "software-system": [{"id": "sys", "label": "Shop", "scope": True}],
        "container": [{"id": "web", "label": "Web"}, {"id": "db", "label": "Store"}],
    }, diagram_connections=[{"id": "r1", "source": "web", "target": "db", "label": "reads and writes"}])
    return repo, {"datatype": datatype, "activity": activity, "c4": c4}


@pytest.fixture
def client(diagrams: tuple[Path, dict[str, str]]) -> Iterator[TestClient]:
    repo, _ = diagrams
    s.init_state(ArtifactRepository(shared_artifact_index([repo]), scope=UNRESTRICTED), repo, None)
    try:
        with TestClient(build_api_app(diagrams_router)) as test_client:
            yield test_client
    finally:
        reset_state_for_test()


def _page_rows(client: TestClient, diagram_id: str) -> dict[str, dict[str, object]]:
    answer = client.get(f"/api/diagrams/{diagram_id}/context")
    assert answer.status_code == 200, answer.text
    return {str(row["edge_key"]): row for row in answer.json()["connections"]}


def _file_relations(client: TestClient, diagram_id: str) -> dict[str, dict[str, object]]:
    answer = client.get(f"/api/diagrams/{diagram_id}/portable")
    assert answer.status_code == 200, answer.text
    found = _DATA.search(answer.text)
    assert found is not None
    return {str(row["artifact_id"]): row for row in json.loads(found.group(1))["relations"]}


def test_a_data_type_association_states_its_label_and_each_end(
    client: TestClient, diagrams: tuple[Path, dict[str, str]],
) -> None:
    row = _page_rows(client, diagrams[1]["datatype"])["as1"]

    assert (row["source_name"], row["target_name"]) == ("Customer", "Order")
    assert {name: row.get(name) for name in _LINE_WORDS} == {
        "label": "places", "src_multiplicity": "1", "tgt_multiplicity": "0..*", "src_role": "buyer",
        "tgt_role": "orders",
    }


def test_a_decision_s_arms_state_their_conditions(client: TestClient, diagrams: tuple[Path, dict[str, str]]) -> None:
    rows = _page_rows(client, diagrams[1]["activity"])

    assert (rows["t1"].get("label"), rows["e1"].get("label")) == ("yes", "no")
    assert "label" not in rows["f1"], "a flow writes nothing on its line"


def test_a_standalone_c4_relation_is_a_use_with_its_label(
    client: TestClient, diagrams: tuple[Path, dict[str, str]],
) -> None:
    row = _page_rows(client, diagrams[1]["c4"])["r1"]

    assert (row["conn_type"], row["source_name"], row["target_name"]) == ("c4-uses", "Web", "Store")
    assert row["label"] == "reads and writes"


@pytest.mark.parametrize("kind", ["datatype", "activity", "c4"])
def test_the_file_carries_what_the_row_states(
    client: TestClient, diagrams: tuple[Path, dict[str, str]], kind: str,
) -> None:
    diagram_id = diagrams[1][kind]
    rows = {str(row["artifact_id"]): row for row in _page_rows(client, diagram_id).values()}

    carried = _file_relations(client, diagram_id)

    assert carried, "the picture draws relations, and the file carries them"
    for relation_id, relation in carried.items():
        assert {name: relation[name] for name in _LINE_WORDS} == {
            name: rows[relation_id].get(name) or "" for name in _LINE_WORDS
        }


def test_a_data_type_relation_states_its_note_its_one_way_navigability_and_its_qualifiers(
    client: TestClient, diagrams: tuple[Path, dict[str, str]],
) -> None:
    diagram_id = diagrams[1]["datatype"]
    row = _page_rows(client, diagram_id)["as2"]

    assert row["note"] == "Held per branch."
    assert (row.get("src_navigable"), row.get("tgt_navigable")) == (None, True), "stated only where it is navigable"
    assert row["src_qualifiers"] == [{"name": "account number", "type": "String"}]
    assert "tgt_qualifiers" not in row
    assert "note" not in _page_rows(client, diagram_id)["as1"], "a relation with no note states none"

    carried = _file_relations(client, diagram_id)[str(row["artifact_id"])]
    assert (carried["note"], carried["src_navigable"], carried["tgt_navigable"]) == ("Held per branch.", False, True)
    assert carried["src_qualifiers"] == [{"name": "account number", "type": "String"}]
    assert carried["tgt_qualifiers"] == []
