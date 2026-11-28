"""A write refused for reaching outside its writer's scope is answered 403 with its own code. [4.6]

The write path raises it from deep inside a transaction. Over REST it is a refusal a client branches on —
`forbidden` with `reason_code: outside_your_scope` — and not a 500; an MCP caller is given its sentence.
"""

from __future__ import annotations

from fastapi import FastAPI
from mcp.server.mcpserver.exceptions import UnexpectedToolError
from starlette.testclient import TestClient

from src.application.artifacts.write_effects import OutsideYourScope
from src.infrastructure.mcp.call_tool_normalizer import _refusal_in
from src.infrastructure.rest.contracts.error_responses import install_error_contracts


def test_over_rest_it_is_a_403_carrying_the_code_and_naming_nothing() -> None:
    app = FastAPI()
    install_error_contracts(app)

    @app.post("/write")
    def write() -> None:
        raise OutsideYourScope(2)

    answer = TestClient(app, raise_server_exceptions=False).post("/write")

    assert answer.status_code == 403
    detail = answer.json()["detail"]
    assert (detail["code"], detail["details"]["reason_code"]) == ("forbidden", "outside_your_scope")
    assert "2 files" in detail["message"]


def test_an_mcp_caller_is_given_the_sentence_and_not_a_crash() -> None:
    try:
        raise UnexpectedToolError("Error executing tool x") from OutsideYourScope(1)
    except UnexpectedToolError as wrapped:
        said = _refusal_in(wrapped)

    assert said == str(OutsideYourScope(1)) and "outside the spaces you may write" in said
