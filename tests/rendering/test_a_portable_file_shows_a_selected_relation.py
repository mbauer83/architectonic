"""A relation selected in a portable file shows what the diagram page shows for it, from the page's own reading.

The page shows a selected relation from the row its context read serves (`picture_context.drawn_relations`):
its type, both ends by name, its description and the label the diagram states for it. The file carries those
fields of that row, under the names the page reads them by, so the file's reader shows the same — and a test
comparing the file with the context read is the check that there is no second spelling of them.

Over the product's own path for each exported kind of line: an ArchiMate view and a C4 view of a described
model relation, a sequence message, an activity flow and a decision's arms, and a data-type association.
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

#: What the page shows of a selected relation, by the names its row serves them under.
_SHOWN = ("conn_type", "source_name", "target_name", "content_text", "edge_label_override")

DESCRIBED = "Hands over <script>orders</script> & invoices nightly"
LABEL = "nightly"


@pytest.fixture(autouse=True)
def _a_built_reader(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(_portable, "reader_bundle", lambda: ReaderBundle(script="/* r */", style="/* s */"))


def _entity(repo: Path, name: str) -> str:
    made = mcp.artifact_create_entity(
        artifact_type="application-component", name=name, summary=f"Summary for {name}", dry_run=False,
        repo_root=str(repo),
    )
    assert made["wrote"], made
    return str(made["artifact_id"])


def _connect(repo: Path, source: str, kind: str, target: str, description: str | None = None) -> str:
    added = mcp.artifact_add_connection(
        source_entity=source, connection_type=kind, target_entity=target, description=description,
        dry_run=False, repo_root=str(repo),
    )
    assert added["wrote"], added
    return str(added["artifact_id"])


def _diagram(repo: Path, diagram_type: str, name: str, **statements: object) -> str:
    created = mcp.artifact_create_diagram(
        diagram_type=diagram_type, name=name, dry_run=False, repo_root=str(repo), **statements,
    )
    assert created["wrote"], created
    return str(created["artifact_id"])


@pytest.fixture(scope="module")
def diagrams(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, dict[str, str]]:
    """One diagram of each exported kind, written once for the module: no test writes."""
    repo = tmp_path_factory.mktemp("portable-relations") / "engagements" / "ENG-T" / "architecture-repository"
    (repo / "model").mkdir(parents=True)
    (repo / "diagram-catalog" / "diagrams").mkdir(parents=True)
    intake, ledger = _entity(repo, "Intake"), _entity(repo, "Ledger")
    serving = _connect(repo, intake, "archimate-serving", ledger, DESCRIBED)
    view = _diagram(repo, "archimate-application", "Orders", entity_ids=[intake, ledger])
    labelled = mcp.artifact_edit_diagram(
        artifact_id=view, edge_labels={serving: LABEL}, dry_run=False, repo_root=str(repo),
    )
    assert labelled["wrote"], labelled
    backend = _entity(repo, "Backend")
    for part in (intake, ledger):
        _connect(repo, backend, "archimate-composition", part)
    c4 = _diagram(repo, "c4-component", "Backend parts", diagram_entities={"_scope_entity_id": backend})

    def link(kind: str, source: str, target: str, local: str) -> dict[str, str]:
        return {"id": local, "conn_type": kind, "source": source, "target": target}

    sequence = _diagram(repo, "sequence", "Ordering", diagram_entities={
        "lifeline": [{"id": "shop", "label": "Shop"}, {"id": "stock", "label": "Stock"}],
        "message": [{"id": "m1", "label": "reserve"}],
    }, diagram_connections=[link("seq-from", "m1", "shop", "c1"), link("seq-to", "m1", "stock", "c2")])
    activity = _diagram(repo, "activity", "Fulfilment", diagram_entities={
        "swimlane": [{"id": "desk", "label": "Desk"}],
        "action": [{"id": "pick", "label": "Pick"}, {"id": "pack", "label": "Pack"}, {"id": "ship", "label": "Ship"}],
        "decision": [{"id": "d1", "condition": "In stock?", "then_label": "yes", "else_label": "no"}],
    }, diagram_connections=[
        link("step-flow", "pick", "d1", "f1"), link("step-then", "d1", "pack", "t1"),
        link("step-else", "d1", "ship", "e1"),
        *(link("step-in-lane", step, "desk", f"l-{step}") for step in ("pick", "pack", "ship", "d1")),
    ])
    order, customer = "CLF@1790000000.PrtRl1.order", "CLF@1790000000.PrtRl2.customer"
    datatype = _diagram(repo, "datatype", "Persistence", diagram_entities={"classifier": [
        {"id": order, "label": "Order", "classifier_kind": "class",
         "internal_consistency_criteria": [], "external_consistency_criteria": []},
        {"id": customer, "label": "Customer", "classifier_kind": "class",
         "internal_consistency_criteria": [], "external_consistency_criteria": []},
    ]}, diagram_connections=[link("dt-association", customer, order, "as1")])
    return repo, {
        "archimate": view, "c4": c4, "sequence": sequence, "activity": activity, "datatype": datatype,
        "serving": serving,
    }


@pytest.fixture
def client(diagrams: tuple[Path, dict[str, str]]) -> Iterator[TestClient]:
    repo, _ = diagrams
    s.init_state(ArtifactRepository(shared_artifact_index([repo]), scope=UNRESTRICTED), repo, None)
    try:
        with TestClient(build_api_app(diagrams_router)) as test_client:
            yield test_client
    finally:
        reset_state_for_test()


def _file_relations(client: TestClient, diagram_id: str) -> tuple[str, dict[str, dict[str, object]]]:
    answer = client.get(f"/api/diagrams/{diagram_id}/portable")
    assert answer.status_code == 200, answer.text
    found = _DATA.search(answer.text)
    assert found is not None
    return answer.text, {str(row["artifact_id"]): row for row in json.loads(found.group(1))["relations"]}


def _page_rows(client: TestClient, diagram_id: str) -> dict[str, dict[str, object]]:
    answer = client.get(f"/api/diagrams/{diagram_id}/context")
    assert answer.status_code == 200, answer.text
    return {str(row["artifact_id"]): row for row in answer.json()["connections"]}


@pytest.mark.verifies("REQ@1796731524.nf1tXf0")
@pytest.mark.parametrize("kind", ["archimate", "c4", "activity", "datatype"])
def test_each_drawn_relation_carries_what_the_page_shows_of_it(
    client: TestClient, diagrams: tuple[Path, dict[str, str]], kind: str,
) -> None:
    diagram_id = diagrams[1][kind]

    _, carried = _file_relations(client, diagram_id)
    rows = _page_rows(client, diagram_id)

    assert carried, "the picture draws relations, and the file carries them"
    for relation_id, relation in carried.items():
        assert relation_id in rows, f"{relation_id} is one of the rows the page reads"
        assert {name: relation[name] for name in _SHOWN} == {name: rows[relation_id].get(name) for name in _SHOWN}


def test_a_described_and_labelled_view_relation_reads_as_on_the_page(
    client: TestClient, diagrams: tuple[Path, dict[str, str]],
) -> None:
    ids = diagrams[1]

    text, carried = _file_relations(client, ids["archimate"])

    relation = next(row for row in carried.values() if row["conn_type"] == "archimate-serving")
    assert (relation["source_name"], relation["target_name"]) == ("Intake", "Ledger")
    assert relation["content_text"] == DESCRIBED
    assert relation["edge_label_override"] == LABEL
    assert "<script>orders" not in text, "a relation's text cannot end the element it is written into"


def test_a_decision_s_arms_are_each_a_relation_with_its_ends(
    client: TestClient, diagrams: tuple[Path, dict[str, str]],
) -> None:
    _, carried = _file_relations(client, diagrams[1]["activity"])

    arms = {row["conn_type"]: (row["source_name"], row["target_name"]) for row in carried.values()}
    assert arms["step-then"][1] == "Pack" and arms["step-else"][1] == "Ship"
    assert arms["step-flow"][0] == "Pick"


def test_a_sequence_message_carries_its_sender_and_receiver_by_name(
    client: TestClient, diagrams: tuple[Path, dict[str, str]],
) -> None:
    _, carried = _file_relations(client, diagrams[1]["sequence"])

    message = next(row for relation_id, row in carried.items() if "#message/" in relation_id)
    assert (message["source_name"], message["target_name"]) == ("Shop", "Stock")
    assert message["content_text"] == "" and message["edge_label_override"] is None
