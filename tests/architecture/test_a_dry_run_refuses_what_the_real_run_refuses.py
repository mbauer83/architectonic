"""For an input the real run refuses, the dry run of the same operation refuses for the same reason.

`dry_run` is what a person approves before a write. Applying a candidate as a target state answered its
dry run from the plan alone and never asked the write path, so 149 operations read "applies" and the real
run was refused four times over. Nothing said "a dry run refuses what the real run refuses", for that
operation or for any other, so the flag meant what each handler happened to do with it.

Every operation offering the flag, on either surface, is run both ways here over a repository the test
creates, with an input its real run refuses (`tests/support/dry_run_probes.py`). The dry run must refuse
too, and for the reasons the real run gives.
"""

from __future__ import annotations

import asyncio
import inspect
import json
import re
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from src.application.artifacts.repository import ArtifactRepository
from src.application.artifacts.visibility import UNRESTRICTED
from src.application.modeling.artifact_write import generate_entity_id
from src.domain.repository.shipped_defaults import shipped_document_types, shipped_schemata
from src.infrastructure.artifact_index import shared_artifact_index
from src.infrastructure.backend.arch_backend_app import _build_app
from src.infrastructure.mcp import mcp_artifact_server as model
from src.infrastructure.mcp.mcp_artifact_server import mcp_read, mcp_write
from src.infrastructure.mcp.mcp_assurance_server import mcp_assurance_read, mcp_assurance_write
from src.infrastructure.rest.routers import state
from tests.support.dry_run_probes import (
    MCP_PROBES,
    NOT_PROBED_YET_MCP,
    NOT_PROBED_YET_REST,
    REST_PROBES,
    RestCall,
    Scene,
)
from tests.support.rest_state import reset_state_for_test
from tests.support.unwritable_candidates import rewrite_stored_operations

_SERVERS = (mcp_read, mcp_write, mcp_assurance_read, mcp_assurance_write)
_HTTP_METHODS = frozenset({"get", "post", "put", "patch", "delete"})

# ── Which operations offer the flag ───────────────────────────────────────────


def _mcp_tools() -> dict[str, Any]:
    return {
        tool.name: tool for server in _SERVERS for tool in server._tool_manager.list_tools()  # noqa: SLF001
        if "dry_run" in (tool.parameters.get("properties") or {})
    }


def _rest_operations() -> set[str]:
    document = _build_app().openapi()
    schemas = document["components"]["schemas"]

    def offers(schema: Any) -> bool:
        if not isinstance(schema, dict):
            return False
        if "$ref" in schema:
            return offers(schemas[schema["$ref"].rsplit("/", 1)[-1]])
        return "dry_run" in (schema.get("properties") or {})

    return {
        operation["operationId"]
        for operations in document["paths"].values()
        for method, operation in operations.items() if method in _HTTP_METHODS
        if any(parameter.get("name") == "dry_run" for parameter in operation.get("parameters", []))
        or any(offers(body.get("schema")) for body in (operation.get("requestBody") or {}).get("content", {}).values())
    }


def test_every_operation_offering_a_dry_run_is_probed_or_listed() -> None:
    offered = {"mcp": set(_mcp_tools()), "rest": _rest_operations()}
    probed = {"mcp": set(MCP_PROBES), "rest": set(REST_PROBES)}
    listed = {"mcp": set(NOT_PROBED_YET_MCP), "rest": set(NOT_PROBED_YET_REST)}

    assert len(offered["mcp"]) >= 30 and len(offered["rest"]) >= 40, "the scan stopped finding the flag"
    for surface in ("mcp", "rest"):
        unheld = sorted(offered[surface] - probed[surface] - listed[surface])
        assert unheld == [], (
            f"these {surface} operations offer `dry_run` and nothing checks that the dry run refuses what the "
            f"real run refuses. Add a probe to tests/support/dry_run_probes.py: {unheld}"
        )
        stale = sorted((probed[surface] | listed[surface]) - offered[surface])
        assert stale == [], f"these {surface} rows name no operation offering `dry_run`: {stale}"
        both = sorted(probed[surface] & listed[surface])
        assert both == [], f"probed and listed as not probed: {both}"


# ── The scene ─────────────────────────────────────────────────────────────────


@pytest.fixture
def root(tmp_path: Path) -> Path:
    repo = tmp_path / "engagements" / "ENG-T" / "architecture-repository"
    (repo / "model").mkdir(parents=True)
    (repo / "diagram-catalog" / "diagrams").mkdir(parents=True)
    for shipped in (*shipped_schemata(), *shipped_document_types()):
        (repo / shipped.location).parent.mkdir(parents=True, exist_ok=True)
        (repo / shipped.location).write_text(shipped.text, encoding="utf-8")
    return repo


@pytest.fixture
def client(root: Path) -> Iterator[TestClient]:
    state.init_state(ArtifactRepository(shared_artifact_index([root]), scope=UNRESTRICTED), root, None)
    try:
        yield TestClient(_build_app(), raise_server_exceptions=False, base_url="http://localhost")
    finally:
        reset_state_for_test()


def _made(answer: dict[str, Any]) -> str:
    assert answer["wrote"], answer
    return str(answer["artifact_id"])


def _serving_between_the_functions(operations: list[dict[str, Any]]) -> None:
    for operation in operations:
        if operation["op"] == "add_connection":
            operation["connection_type"] = "archimate-serving"


@pytest.fixture
def scene(root: Path, client: TestClient) -> Scene:
    def entity(artifact_type: str, name: str) -> str:
        return _made(model.artifact_create_entity(
            artifact_type=artifact_type, name=name, dry_run=False, repo_root=str(root),
        ))

    post, close = entity("function", "Post an entry"), entity("function", "Close a period")
    ledger, billing = entity("application-component", "Ledger"), entity("application-component", "Billing")
    _made(model.artifact_add_connection(
        source_entity=billing, connection_type="archimate-serving", target_entity=ledger, dry_run=False,
        repo_root=str(root),
    ))
    diagram = _made(model.artifact_create_diagram(
        diagram_type="archimate-layered", name="Billing and ledger", entity_ids=[billing, ledger], dry_run=False,
        repo_root=str(root),
    ))
    document = _made(model.artifact_create_document(
        doc_type="adr", title="Keep one ledger", dry_run=False, repo_root=str(root),
    ))
    created = client.post("/api/candidates", json={"record": {"name": "Posting serves closing"}}).json()
    recorded = client.post(f"/api/candidates/{created['record']['id']}/operations", json={
        "based_on": created["version"], "operations": [
            {"op": "create_entity", "artifact_id": generate_entity_id("REQ", "Close on time"),
             "fields": {"artifact_type": "requirement", "name": "Close on time", "group": "uncategorized"}},
            {"op": "add_connection", "source_entity": post, "connection_type": "archimate-flow",
             "target_entity": close},
        ],
    })
    assert recorded.status_code == 200, recorded.text
    # Recording refuses a relation the ontology forbids, so it is written as a hand edit of the record is.
    rewrite_stored_operations(root, str(created["record"]["id"]), _serving_between_the_functions)
    version = client.get(f"/api/candidates/{created['record']['id']}").json()["version"]
    return Scene(
        post=post, close=close, ledger=ledger, billing=billing, diagram=diagram, document=document,
        unwritable_candidate=str(created["record"]["id"]), candidate_version=str(version),
    )


# ── Reading an answer for its refusal ─────────────────────────────────────────

#: What differs between two runs of one refusal and is no part of its reason.
_INCIDENTAL = re.compile(r"@\d+\.[A-Za-z0-9_-]+|op_[0-9a-f]{8,}|/tmp/[^\s'\"]+|[0-9a-f]{32}")
#: Where an answer states a reason it was refused for.
_REASON_KEYS = frozenset({"refusal", "error", "errors", "verification_errors"})


def _reasons(answer: Any) -> list[str]:
    """Every reason *answer* states for refusing, wherever in it: an error, a refusal, an error finding."""
    if isinstance(answer, list):
        return [reason for item in answer for reason in _reasons(item)]
    if not isinstance(answer, dict):
        return []
    if answer.get("severity") == "error" and "message" in answer:
        # By its words: a refused real run carries the finding's message, and not always its code.
        return [str(answer["message"])]
    return [
        reason for key, value in answer.items()
        for reason in (_stated(value) if key in _REASON_KEYS else _reasons(value))
    ]


def _stated(reason: Any) -> list[str]:
    """A stated reason as text: its words, without the envelope one surface or one mode wraps it in."""
    if isinstance(reason, str):
        return [reason] if reason else []
    if isinstance(reason, list):
        return [text for one in reason for text in _stated(one)]
    if isinstance(reason, dict):
        return _stated(reason.get("message") or reason.get("error") or json.dumps(reason, sort_keys=True))
    return []


def _codes(answer: Any) -> set[str]:
    """The code of every error finding *answer* carries."""
    if isinstance(answer, dict):
        own = {str(answer["code"])} if answer.get("severity") == "error" and answer.get("code") else set()
        return own.union(*(_codes(value) for value in answer.values()))
    return set().union(*(_codes(item) for item in answer)) if isinstance(answer, list) else set()


@dataclass(frozen=True)
class _Refusal:
    """Why a run was refused: its reasons line by line, and the codes of the findings it carried."""

    reasons: list[str]
    codes: set[str]


def _refusal(run: Any) -> _Refusal:
    try:
        answer = run()
    except Exception as refused:  # noqa: BLE001 - a tool refuses by raising, whatever it raises
        return _Refusal([_INCIDENTAL.sub("…", line) for line in str(refused).splitlines() if line], set())
    lines = {_INCIDENTAL.sub("…", line) for reason in _reasons(answer) for line in reason.splitlines() if line}
    return _Refusal(sorted(lines), _codes(answer))


def _assert_the_dry_run_refuses_as_the_real_run_does(operation: str, previewed: _Refusal, refused: _Refusal) -> None:
    assert refused.reasons, (
        f"{operation}: the probe is meant to be an input the real run refuses, and it was accepted"
    )
    assert previewed.reasons, (
        f"{operation}: the dry run answered no refusal for an input the real run refuses with {refused.reasons}"
    )
    assert sorted(previewed.reasons) == sorted(refused.reasons), (
        f"{operation}: the dry run and the real run refuse for different reasons.\n dry run: {previewed.reasons}\n"
        f" real run: {refused.reasons}"
    )
    # A run that refuses by raising carries no findings, so codes are compared where both state them.
    assert not (previewed.codes and refused.codes) or previewed.codes == refused.codes, (
        f"{operation}: refused with {refused.codes}, and the dry run said {previewed.codes}"
    )


# ── Each operation, both ways ─────────────────────────────────────────────────


@pytest.mark.parametrize("tool", sorted(MCP_PROBES))
def test_an_mcp_dry_run_refuses_what_the_real_run_refuses(tool: str, root: Path, scene: Scene) -> None:
    function, arguments = _mcp_tools()[tool].fn, MCP_PROBES[tool](scene)
    accepted = _mcp_tools()[tool].parameters.get("properties") or {}
    placed = {"repo_root": str(root)} if "repo_root" in accepted else {}

    previewed = _refusal(lambda: _awaited(function(**arguments, **placed, dry_run=True)))
    refused = _refusal(lambda: _awaited(function(**arguments, **placed, dry_run=False)))

    _assert_the_dry_run_refuses_as_the_real_run_does(tool, previewed, refused)


def _awaited(answer: Any) -> Any:
    """A tool's answer, whether its function answers at once or is a coroutine."""
    return asyncio.run(answer) if inspect.iscoroutine(answer) else answer


def _asked(client: TestClient, call: RestCall, *, dry_run: bool) -> Any:
    in_query = call.body is None
    answer = client.request(
        call.method, call.path,
        params={**call.query, **({"dry_run": dry_run} if in_query else {})},
        json=None if in_query else {**(call.body or {}), "dry_run": dry_run},
    )
    body = answer.json() if answer.content else {}
    return {"error": body.get("detail", body)} if answer.status_code >= 400 else body


@pytest.mark.parametrize("operation", sorted(REST_PROBES))
def test_a_rest_dry_run_refuses_what_the_real_run_refuses(operation: str, client: TestClient, scene: Scene) -> None:
    call = REST_PROBES[operation](scene)

    previewed = _refusal(lambda: _asked(client, call, dry_run=True))
    refused = _refusal(lambda: _asked(client, call, dry_run=False))

    _assert_the_dry_run_refuses_as_the_real_run_does(operation, previewed, refused)
