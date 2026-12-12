"""A test set is held out, judged and read back over REST and MCP alike, and residuality follows the verdicts.

The round trip is the pair: verdicts and test stressors written through the document's row-batch
write, which spells the survival table, and read back by the evaluation, which reads it.
"""

import json
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from src.application.artifacts.repository import ArtifactRepository
from src.application.artifacts.visibility import UNRESTRICTED
from src.application.stress_analysis.evaluation import held_out
from src.domain.repository.repo_default_stress_analysis import STRESS_ANALYSIS_SCHEMA
from src.domain.repository.repo_default_stress_perspectives import STRESS_PERSPECTIVES
from src.infrastructure.artifact_index import shared_artifact_index
from src.infrastructure.mcp.artifact_mcp import candidate_tools as mcp
from src.infrastructure.rest.routers import candidates, documents, state, stress_evaluation
from tests.support.api_app import build_api_app
from tests.support.rest_state import reset_state_for_test
from tests.support.typed_table_documents import repository_in


@pytest.fixture
def client(tmp_path: Path) -> Iterator[TestClient]:
    root = repository_in(tmp_path)
    (root / ".arch-repo/documents/stress-analysis.json").write_text(json.dumps(STRESS_ANALYSIS_SCHEMA))
    state.init_state(ArtifactRepository(shared_artifact_index([root]), scope=UNRESTRICTED), root, None)
    try:
        with TestClient(build_api_app(candidates.router, documents.router, stress_evaluation.router)) as served:
            served.root = root  # type: ignore[attr-defined]
            yield served
    finally:
        reset_state_for_test()


def _start(client: TestClient, stressors: int) -> tuple[str, str]:
    started = client.post("/api/stress-analyses", json={"title": "Stress analysis — test set", "naive": {"name": "N"}})
    assert started.status_code == 200, started.text
    document = started.json()["document"]
    rows = [{"op": "add", "cells": {"stressor": f"Stressor {n}", "set": "design"}} for n in range(stressors)]
    if rows:
        _rows(client, document, "stressors", rows)
    return document, started.json()["naive_candidate"]["record"]["id"]


def _rows(client: TestClient, document: str, table: str, rows: list[dict[str, object]]) -> list[str]:
    written = client.patch(f"/api/documents/{document}/tables/{table}", json={"rows": rows, "dry_run": False})
    assert written.status_code == 200, written.text
    return list(written.json()["added_row_ids"])


def test_a_hold_out_moves_a_seeded_third_and_the_design_reads_lose_it(client: TestClient) -> None:
    document, _naive = _start(client, 6)
    path = f"/api/stress-analyses/{document}/test-set"

    planned = client.post(path + "/hold-out", json={"seed": 11})
    assert planned.status_code == 200, planned.text
    assert (planned.json()["dry_run"], planned.json()["wrote"], planned.json()["design_stressors"]) == (True, False, 6)
    assert client.get(path).json()["items"] == []

    held = client.post(path + "/hold-out", json={"seed": 11, "dry_run": False}).json()
    assert (held["seed"], held["held_out"], held["wrote"]) == (11, planned.json()["held_out"], True)
    assert len(held["held_out"]) == 2

    read = client.get(path).json()
    assert [row["id"] for row in read["items"]] == held["held_out"]
    assert read["design_stressors"] == 4
    assert read == mcp.analysis_test_set(document, str(client.root))  # type: ignore[attr-defined]
    design = {row["id"] for row in client.get(f"/api/stress-analyses/{document}/incidence").json()["stressors"]}
    assert design.isdisjoint(held["held_out"]) and len(design) == 4


def test_too_few_design_stressors_are_refused_and_nothing_moves(client: TestClient) -> None:
    document, _naive = _start(client, 2)

    refused = client.post(f"/api/stress-analyses/{document}/test-set/hold-out", json={"dry_run": False})

    assert refused.status_code == 422
    assert "at least three design stressors" in refused.json()["detail"]["message"]
    assert client.get(f"/api/stress-analyses/{document}/test-set").json()["design_stressors"] == 2


def test_an_unseeded_dry_run_previews_the_draw_the_write_then_makes(client: TestClient) -> None:
    """Regression: an unseeded dry run drew one third and the unseeded write another."""
    document, _naive = _start(client, 6)
    path = f"/api/stress-analyses/{document}/test-set/hold-out"

    previews = [client.post(path, json={}).json() for _ in range(2)]
    written = client.post(path, json={"dry_run": False}).json()

    assert previews[0]["held_out"] == previews[1]["held_out"] == written["held_out"]
    assert previews[0]["seed"] == written["seed"]
    assert written["wrote"] is True


def test_a_retried_hold_out_answers_the_same_draw_and_holds_out_nothing_more(client: TestClient) -> None:
    """Regression: a retried write held out a third of what the first one left."""
    document, _naive = _start(client, 6)
    path = f"/api/stress-analyses/{document}/test-set"
    first = client.post(path + "/hold-out", json={"dry_run": False}).json()

    again = client.post(path + "/hold-out", json={"dry_run": False})
    seeded_again = client.post(path + "/hold-out", json={"seed": first["seed"], "dry_run": False})

    assert again.status_code == 200, again.text
    assert (again.json()["held_out"], again.json()["wrote"]) == (first["held_out"], False)
    assert seeded_again.json()["held_out"] == first["held_out"]
    assert [row["id"] for row in client.get(path).json()["items"]] == first["held_out"]


def test_a_different_draw_over_a_held_test_set_is_refused(client: TestClient) -> None:
    document, _naive = _start(client, 6)
    path = f"/api/stress-analyses/{document}/test-set/hold-out"
    first = client.post(path, json={"seed": 11, "dry_run": False}).json()
    stressors = [f"S{n}" for n in range(1, 7)]
    other = next(seed for seed in range(100) if list(held_out(stressors, seed)) != first["held_out"])

    refused = client.post(path, json={"seed": other, "dry_run": False})

    assert refused.status_code == 409, refused.text
    assert "already holds a test set" in refused.json()["detail"]["message"]


@pytest.mark.verifies("REQ@1795548363.8FZbiLJ")
def test_verdicts_written_as_rows_read_back_as_residuality_on_every_surface(client: TestClient) -> None:
    document, naive = _start(client, 0)
    candidate = client.post("/api/candidates", json={"record": {"name": "Adapted", "parent": naive}}).json()
    adapted = candidate["record"]["id"]
    tests = _rows(client, document, "stressors",
                  [{"op": "add", "cells": {"stressor": f"Held {n}", "set": "test"}} for n in range(3)])
    verdicts = [("naive", "fails"), ("naive", "survives"), ("naive", "fails"),
                (adapted, "survives"), (adapted, "survives"), (adapted, "degrades")]
    _rows(client, document, "survival", [
        {"op": "add", "cells": {"stressor": tests[n % 3], "architecture": who, "verdict": verdict, "usable": True,
                                "reasoning": "walked on the composed view"}}
        for n, (who, verdict) in enumerate(verdicts)
    ])

    read = client.get(f"/api/stress-analyses/{document}/test-set").json()
    standing = next(one for one in read["architectures"] if one["architecture"] == adapted)
    assert standing["residuality"] == pytest.approx((2.5 - 1) / 3)
    assert standing["strict"] == pytest.approx(1 / 3)
    assert read["stage"] == {"naive_judged": True, "adapted": True, "integrated": False,
                             "integration_judged": False}
    assert {(row["id"], one["architecture"]): one["verdict"] for row in read["items"] for one in row["verdicts"]} == {
        (tests[n % 3], who): verdict for n, (who, verdict) in enumerate(verdicts)
    }

    by_candidate = client.get(f"/api/candidates/{adapted}/residuality").json()
    assert [one["document"] for one in by_candidate["analyses"]] == [document]
    assert by_candidate["analyses"][0]["residuality"] == standing["residuality"]
    assert by_candidate == mcp.analysis_residuality(adapted, repo_root=str(client.root))  # type: ignore[attr-defined]


def test_the_perspectives_are_served_as_declared(client: TestClient) -> None:
    served = client.get("/api/stress-perspectives").json()

    assert served == mcp.analysis_perspectives()
    assert [one["name"] for one in served["frameworks"]] == [one.name for one in STRESS_PERSPECTIVES]
    counts = {one["id"]: len(one["perspectives"]) for one in served["frameworks"]}
    assert (counts["pestle"], counts["five-forces"], counts["business-model-canvas"]) == (6, 5, 9)
    ids = [one["id"] for framework in served["frameworks"] for one in framework["perspectives"]]
    assert len(ids) == len(set(ids))
    assert all(one["question"].endswith("?") for framework in served["frameworks"] for one in framework["perspectives"])


def test_a_verdict_names_the_integration_it_was_judged_on_and_a_second_integration_is_judged_apart(
    client: TestClient,
) -> None:
    document, naive = _start(client, 0)
    one, two = (
        client.post("/api/candidates", json={"record": {"name": name, "parent": naive}}).json()["record"]["id"]
        for name in ("Queue", "Gate")
    )
    integrate = {"candidates": [one, two], "dry_run": False}
    first = client.post("/api/candidate-integrations", json=integrate | {"name": "Integration"}).json()
    first_id = first["integration"]["record"]["id"]
    (held,) = _rows(client, document, "stressors", [{"op": "add", "cells": {"stressor": "Held", "set": "test"}}])
    _rows(client, document, "survival", [
        {"op": "add", "cells": {"stressor": held, "architecture": who, "verdict": verdict, "usable": True,
                                "reasoning": "walked"}}
        for who, verdict in (("naive", "fails"), (first_id, "survives"))
    ])

    second = client.post("/api/candidate-integrations", json=integrate | {"name": "Integration again"}).json()

    read = client.get(f"/api/stress-analyses/{document}/test-set").json()
    judged = next(line for line in read["architectures"] if line["architecture"] == first_id)
    assert (judged["integrates"], judged["judged"], judged["residuality"]) == ([one, two], 1, 1.0)
    # The verdict stays with the integration it was judged on; the one that took its place is the integration
    # now, shown and judged on nothing yet.
    assert second["supersedes"] == [first_id]
    now = next(line for line in read["architectures"] if line["architecture"] == second["integration"]["record"]["id"])
    assert (now["judged"], read["stage"]["integration_judged"]) == (0, False)
    assert read == mcp.analysis_test_set(document, str(client.root))  # type: ignore[attr-defined]


def test_the_word_integration_is_read_as_the_stored_integration_and_its_members_are_found(
    client: TestClient,
) -> None:
    """Verdicts written under the word `integration` are the stored integration's, and a candidate the
    adaptations table marks `integrated` is read as integrated and names the integration that holds it."""
    document, naive = _start(client, 0)
    one, two = (
        client.post("/api/candidates", json={"record": {"name": name, "parent": naive}}).json()["record"]["id"]
        for name in ("Queue", "Gate")
    )
    stored = client.post(
        "/api/candidate-integrations", json={"candidates": [one, two], "dry_run": False, "name": "Integration"},
    ).json()["integration"]["record"]["id"]
    (end_state,) = _rows(client, document, "end-states", [{"op": "add", "cells": {"end_state": "Orders still flow"}}])
    _rows(client, document, "adaptations", [
        {"op": "add", "cells": {"end_states": [end_state], "candidate_architecture": who, "integration": "integrated",
                                "reasoning": "adopted"}}
        for who in (one, two)
    ])
    (held,) = _rows(client, document, "stressors", [{"op": "add", "cells": {"stressor": "Held", "set": "test"}}])
    _rows(client, document, "survival", [
        {"op": "add", "cells": {"stressor": held, "architecture": who, "verdict": verdict, "usable": True,
                                "reasoning": "walked"}}
        for who, verdict in (("naive", "fails"), ("integration", "survives"))
    ])

    read = client.get(f"/api/stress-analyses/{document}/test-set").json()
    lines = {line["architecture"]: line for line in read["architectures"]}
    assert "integration" not in lines
    assert (lines[stored]["judged"], lines[stored]["residuality"], lines[stored]["integrates"]) == (1, 1.0, [one, two])
    assert read["stage"]["integration_judged"] is True
    assert {(lines[who]["integrated"], lines[who]["integrated_in"]) for who in (one, two)} == {(True, stored)}

    by_integration = client.get(f"/api/candidates/{stored}/residuality").json()
    assert [(line["document"], line["residuality"]) for line in by_integration["analyses"]] == [(document, 1.0)]
    by_member = client.get(f"/api/candidates/{one}/residuality").json()
    assert [(line["document"], line["integrated_in"]) for line in by_member["analyses"]] == [(document, stored)]
    assert by_member == mcp.analysis_residuality(one, repo_root=str(client.root))  # type: ignore[attr-defined]
