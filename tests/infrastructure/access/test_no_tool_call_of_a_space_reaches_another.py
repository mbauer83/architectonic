"""No write tool a role in a space may call reaches, or tells of, another space. [4.6, I-20]

The tools reach the write operations by a road of their own: the decision is made by the mounts'
middleware, the scopes are bound there, and each tool resolves its repository and its registry itself.
So the walk of the register over REST (`test_no_write_of_a_space_reaches_another`) says nothing of them.

This one asks every tool whose operation is in `operations.confined_writes.JUDGED_WHERE_PUBLISHED`,
through that middleware and the write mount's own call handler, with a token of an account that writes
the space `front`: addressed to each hidden artifact and to one that does not exist, as a preview and for
real; naming a hidden entity among its arguments; and filing into the other space's group. The answer for
what she cannot read is the answer for what is not there, no answer says a hidden name or an id she did
not send, and the other space is byte for byte what it was.

And every *other* tool that writes is refused to her by the decision, before it runs.
"""

from __future__ import annotations

import asyncio
import hashlib
import re
from pathlib import Path
from typing import Any

import pytest
from mcp.server.context import ServerRequestContext
from mcp.shared.exceptions import MCPError
from mcp.types import CallToolRequestParams
from starlette.requests import Request

from src.application.access.default_policies import WRITER
from src.application.access.grants import Grant
from src.application.artifacts.repository import ArtifactRepository
from src.application.artifacts.visibility import UNRESTRICTED
from src.application.identity.roles import assign_role
from src.application.identity.tokens import mint_token, principal_of_token
from src.application.operations import CATALOG
from src.application.operations.confined_writes import JUDGED_WHERE_PUBLISHED
from src.domain.clock import epoch_seconds, frozen_now
from src.domain.identity.grant_scope import GrantScope
from src.domain.identity.token_scope import TokenScope
from src.infrastructure.artifact_index import shared_artifact_index
from src.infrastructure.backend.authentication import PRINCIPAL_KEY
from src.infrastructure.mcp import mcp_artifact_server
from src.infrastructure.mcp.operation_server import enforce_tool_access
from src.infrastructure.rest.routers import state
from tests.support.access_fixtures import ENGAGEMENT, ServedAccounts, out_of_the_way_of_the_limits, serving_accounts
from tests.support.identity_fixtures import NOW, account
from tests.support.scoped_corpus import (
    CLOSED,
    CROSSING_VIEW,
    OPEN_A,
    OPEN_B,
    OPEN_VIEW,
    SHUT_A,
    SHUT_B,
    SHUT_DOC,
    SHUT_VIEW,
    two_group_repository,
)

_KINDS = ("entity", "connection", "diagram", "document")
_SPACES = {
    "front": dict.fromkeys(_KINDS, frozenset({"open"})),
    "back": dict.fromkeys(_KINDS, frozenset({"closed"})),
}
_HIDDEN_WORDS = ("Widget Gamma", "Widget Delta", "Widget Secret", "Widget view 1000000208", "Widget view 1000000209")
_NO_ENTITY = "REQ@1000000299.NoSuch.widget-nowhere"
_NO_VIEW = "DIA@1000000297.NoSuch.widget-no-view"
_NO_DOC = "STD@1000000298.NoSuch.widget-no-standard"
_X = "{it}"
_ASSOCIATION = "archimate-association"
_PICTURE = {"diagram_type": "c4-container", "name": "Widget view", "entity_ids": [], "connection_ids": []}

#: tool → (arguments with `{it}` where the artifact is named, the hidden artifacts asked with, one that is
#: not there). Every way the tool has of naming something that could be in another space.
_ASKED: dict[str, tuple[tuple[dict[str, Any], tuple[str, ...], str], ...]] = {
    "artifact_edit_entity": (({"artifact_id": _X, "summary": "Defaced."}, (SHUT_A,), _NO_ENTITY),),
    "artifact_delete_entity": (({"artifact_id": _X}, (SHUT_A,), _NO_ENTITY),),
    "artifact_add_connection": (
        ({"source_entity": OPEN_A, "connection_type": "archimate-influence", "target_entity": _X}, (SHUT_A,),
         _NO_ENTITY),
        ({"source_entity": _X, "connection_type": "archimate-influence", "target_entity": OPEN_A}, (SHUT_A,),
         _NO_ENTITY),
    ),
    "artifact_edit_connection_associations": (
        ({"source_entity": _X, "connection_type": _ASSOCIATION, "target_entity": SHUT_B, "add_entities": [OPEN_A]},
         (SHUT_A,), _NO_ENTITY),
        ({"source_entity": OPEN_B, "connection_type": _ASSOCIATION, "target_entity": _X, "add_entities": [OPEN_A]},
         (SHUT_A,), _NO_ENTITY),
        ({"source_entity": OPEN_A, "connection_type": _ASSOCIATION, "target_entity": OPEN_B, "add_entities": [_X]},
         (SHUT_A,), _NO_ENTITY),
    ),
    "artifact_create_diagram": (({**_PICTURE, "group": "open", "entity_ids": [_X]}, (SHUT_A,), _NO_ENTITY),),
    "artifact_replace_diagram": (
        ({"artifact_id": _X, "replacement": _PICTURE}, (SHUT_VIEW, CROSSING_VIEW), _NO_VIEW),
        ({"artifact_id": OPEN_VIEW, "replacement": {**_PICTURE, "entity_ids": [OPEN_A, _X]}}, (SHUT_A,), _NO_ENTITY),
    ),
    "artifact_patch_diagram": (
        ({"artifact_id": _X, "remove_binding_ids": ["b"]}, (SHUT_VIEW, CROSSING_VIEW), _NO_VIEW),
        ({"artifact_id": _X, "add_entity_ids": [OPEN_A]}, (SHUT_VIEW, CROSSING_VIEW), _NO_VIEW),
        ({"artifact_id": OPEN_VIEW, "add_entity_ids": [_X]}, (SHUT_A,), _NO_ENTITY),
        ({"artifact_id": OPEN_VIEW, "remove_entity_ids": [_X]}, (SHUT_A,), _NO_ENTITY),
    ),
    "artifact_delete_diagram": (({"artifact_id": _X}, (SHUT_VIEW, CROSSING_VIEW), _NO_VIEW),),
    "artifact_create_matrix": (
        ({"name": "Widget matrix", "matrix_markdown": "| | a |\n|---|---|\n| b | |\n", "group": "open",
          "from_entity_ids": [OPEN_A], "to_entity_ids": [_X]}, (SHUT_A,), _NO_ENTITY),
        ({"name": "Widget matrix", "matrix_markdown": "| | a |\n|---|---|\n| b | |\n", "artifact_id": _X},
         (SHUT_VIEW, CROSSING_VIEW), _NO_VIEW),
    ),
    "artifact_edit_connection": (
        ({"source_entity": _X, "connection_type": _ASSOCIATION, "target_entity": SHUT_B, "description": "Defaced."},
         (SHUT_A,), _NO_ENTITY),
        ({"source_entity": OPEN_B, "connection_type": _ASSOCIATION, "target_entity": _X, "description": "Defaced."},
         (SHUT_A,), _NO_ENTITY),
        ({"source_entity": OPEN_B, "connection_type": _ASSOCIATION, "target_entity": _X, "operation": "remove"},
         (SHUT_A,), _NO_ENTITY),
    ),
    "artifact_edit_diagram": (
        ({"artifact_id": _X, "name": "Defaced"}, (SHUT_VIEW, CROSSING_VIEW), _NO_VIEW),
        ({"artifact_id": _X, "puml": "auto-sync"}, (SHUT_VIEW, CROSSING_VIEW), _NO_VIEW),
        ({"artifact_id": _X, "mode": "refresh-derivation", "derivation_id": "d"}, (SHUT_VIEW, CROSSING_VIEW),
         _NO_VIEW),
        ({"artifact_id": _X, "mode": "apply-diff", "derivation_id": "d", "diff": {}, "base_revision": "r"},
         (SHUT_VIEW, CROSSING_VIEW), _NO_VIEW),
        ({"artifact_id": _X, "mode": "propose-bindings"}, (SHUT_VIEW, CROSSING_VIEW), _NO_VIEW),
        ({"artifact_id": _X, "mode": "detach-binding", "binding_id": "b"}, (SHUT_VIEW, CROSSING_VIEW), _NO_VIEW),
        ({"artifact_id": _X, "entity_ids": [OPEN_A]}, (SHUT_VIEW, CROSSING_VIEW), _NO_VIEW),
        ({"artifact_id": OPEN_VIEW, "entity_ids": [OPEN_A, _X]}, (SHUT_A,), _NO_ENTITY),
    ),
    "artifact_arrange_diagram": (
        ({"artifact_id": _X, "patch": {}}, (SHUT_VIEW, CROSSING_VIEW), _NO_VIEW),
        ({"artifact_id": _X, "intents": []}, (SHUT_VIEW, CROSSING_VIEW), _NO_VIEW),
    ),
    "artifact_edit_document": (({"artifact_id": _X, "title": "Defaced"}, (SHUT_DOC,), _NO_DOC),),
    "artifact_edit_document_table": (({"artifact_id": _X, "table": "t", "rows": []}, (SHUT_DOC,), _NO_DOC),),
    "artifact_delete_document": (({"artifact_id": _X}, (SHUT_DOC,), _NO_DOC),),
}
#: tool → arguments that file something into the other space's group.
_FILED: dict[str, dict[str, Any]] = {
    "artifact_create_entity": {"artifact_type": "requirement", "name": "Widget Intruder", "group": "closed"},
    "artifact_edit_entity": {"artifact_id": OPEN_B, "group": "closed"},
    "artifact_create_diagram": {**_PICTURE, "name": "Widget intrusion view", "entity_ids": [OPEN_A], "group": "closed"},
    "artifact_create_document": {"doc_type": "standard", "title": "Widget Intrusion", "group": "closed"},
    "artifact_create_matrix": {
        "name": "Widget intrusion matrix", "matrix_markdown": "| | a |\n|---|---|\n| b | |\n", "group": "closed",
    },
}
#: The tools that take no `dry_run` of their own: asked once.
_NEVER_PREVIEWED = frozenset({"artifact_replace_diagram"})

_CONFINED = {
    tool: operation for tool, operation in CATALOG.by_tool.items() if operation.operation_id in JUDGED_WHERE_PUBLISHED
}


@pytest.fixture(scope="module")
def served(tmp_path_factory: pytest.TempPathFactory) -> tuple[ServedAccounts, Path, Any]:
    tmp_path = tmp_path_factory.mktemp("spaces")
    root = two_group_repository(tmp_path, ENGAGEMENT)
    accounts = out_of_the_way_of_the_limits(serving_accounts(tmp_path / "accounts", spaces=lambda: _SPACES))
    _serve(root)
    wanda = account(accounts.identity, "wanda", role=None)
    assign_role(accounts.identity, Grant("account", wanda.id, WRITER, GrantScope(ENGAGEMENT, "front")), actor="t",
                now=NOW)
    scope = TokenScope(engagements=frozenset({ENGAGEMENT}), write=True)
    minted = mint_token(accounts.identity, wanda.id, name="agent", scope=scope, now=NOW)
    return accounts, root, principal_of_token(accounts.identity, minted.text, source=None, now=NOW)


def _serve(root: Path) -> None:
    state.init_state(ArtifactRepository(shared_artifact_index(root), scope=UNRESTRICTED), root, None)


def _content(root: Path) -> dict[str, str]:
    return {
        str(path.relative_to(root)): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(root.rglob("*")) if path.is_file() and ".arch-repo" not in path.parts
        and ".git" not in path.parts
    }


def _of_the_other_space(content: dict[str, str]) -> dict[str, str]:
    return {path: digest for path, digest in content.items() if "/closed/" in f"/{path}"}


def _with(arguments: Any, it: str) -> Any:
    if isinstance(arguments, dict):
        return {key: _with(value, it) for key, value in arguments.items()}
    if isinstance(arguments, list):
        return [_with(value, it) for value in arguments]
    return it if arguments == _X else arguments


def _called(served: tuple[ServedAccounts, Path, Any], tool: str, arguments: dict[str, Any]) -> tuple[bool, str]:
    """A call as the mount takes it: decided and bound by the middleware, run by the write mount's own
    handler. Whether it was refused or failed, and everything it said."""
    accounts, root, wanda = served
    request = Request({"type": "http", "app": accounts.app, "state": {PRINCIPAL_KEY: wanda}, "headers": []})
    params = {"name": tool, "arguments": {**arguments, "repo_root": str(root)}}
    context = ServerRequestContext(
        session=None, lifespan_context=None, protocol_version=None,  # type: ignore[arg-type]
        method="tools/call", params=params, request_id=1, request=request,
    )
    entry = mcp_artifact_server.mcp_write._lowlevel_server.get_request_handler("tools/call")  # noqa: SLF001

    async def the_tool(ctx: Any) -> Any:
        return await entry.handler(ctx, CallToolRequestParams(name=tool, arguments=params["arguments"]))

    try:
        answer = asyncio.run(enforce_tool_access(context, the_tool))
    except MCPError as refusal:
        return True, f"{refusal} {refusal.data}"
    wire = answer.model_dump(by_alias=True, mode="json") if hasattr(answer, "model_dump") else dict(answer)
    return bool(wire.get("isError")), str(wire)


def _apart_from(said: str, asked_with: str) -> str:
    """What an answer says apart from the id it was asked with, an id the call allotted, a preview's own
    directory and the time."""
    plain = said.replace(asked_with, "<id>").replace(asked_with.rsplit(".", 1)[-1], "<slug>")
    plain = re.sub(r"[A-Z]{2,4}@1[7-9]\d{8}\.[A-Za-z0-9_-]+", "<allotted>", plain)  # the corpus's ids are older
    plain = re.sub(r"-diagram-\w+/", "-diagram-<temporary>/", plain)
    return re.sub(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", "<now>", plain)


def _told(said: str, supplied: str) -> list[str]:
    return [word for word in _HIDDEN_WORDS if word in said] + [
        hidden for hidden in sorted(CLOSED) if hidden in said and hidden not in supplied
    ]


@pytest.mark.parametrize("dry_run", [True, False], ids=["previewed", "made"])
@pytest.mark.parametrize("tool", sorted(_ASKED))
def test_a_call_naming_what_is_in_another_space_is_answered_as_one_naming_nothing(
    served: tuple[ServedAccounts, Path, Any], tool: str, dry_run: bool,
) -> None:
    if tool in _NEVER_PREVIEWED and dry_run:
        pytest.skip("the tool has no preview")
    _accounts, root, _wanda = served
    _serve(root)
    before = _content(root)
    stated = {} if tool in _NEVER_PREVIEWED else {"dry_run": dry_run}

    for arguments, hidden, nothing in _ASKED[tool]:
        # Asked at one instant. An answer that previews a diagram carries a diff, and a diff says the
        # modification stamp moved only when it did: asked either side of a second's end, about a diagram
        # last written in the earlier second, the two answers differ by a line and by nothing she was told.
        with frozen_now(epoch_seconds()):
            of_nothing = _called(served, tool, {**_with(arguments, nothing), **stated})
            answers = [(one, _called(served, tool, {**_with(arguments, one), **stated})) for one in hidden]
        for one, of_the_hidden in answers:
            assert _told(of_the_hidden[1], one) == [], of_the_hidden[1][:600]
            assert of_the_hidden[0] == of_nothing[0], (one, of_the_hidden[1][:400], of_nothing[1][:400])
            assert _apart_from(of_the_hidden[1], one) == _apart_from(of_nothing[1], nothing)
    after = _content(root)
    assert _of_the_other_space(after) == _of_the_other_space(before)
    changed = [path for path in after if after[path] != before.get(path)]
    assert not [path for path in changed if any(one.encode() in (root / path).read_bytes() for one in CLOSED)]


@pytest.mark.parametrize("dry_run", [True, False], ids=["previewed", "made"])
@pytest.mark.parametrize("tool", sorted(_FILED))
def test_a_call_that_files_into_another_space_is_refused(
    served: tuple[ServedAccounts, Path, Any], tool: str, dry_run: bool,
) -> None:
    _accounts, root, _wanda = served
    _serve(root)
    before = _content(root)

    refused, said = _called(served, tool, {**_FILED[tool], "dry_run": dry_run})

    assert refused, said[:600]
    assert _told(said, "") == []
    assert _content(root) == before


def test_a_call_about_her_own_space_is_made(served: tuple[ServedAccounts, Path, Any]) -> None:
    """So that the refusals above are refusals of what was asked, and not of every call."""
    _accounts, root, _wanda = served
    _serve(root)

    refused, said = _called(served, "artifact_edit_entity", {"artifact_id": OPEN_A, "summary": "By her agent."})
    assert not refused, said[:600]
    previewed = "By her agent." in said
    refused, said = _called(
        served, "artifact_edit_entity", {"artifact_id": OPEN_A, "summary": "By her agent.", "dry_run": False},
    )

    assert not refused and previewed, said[:600]
    [stored] = list((root / "projects" / "open").rglob(f"{OPEN_A}.md"))
    assert "By her agent." in stored.read_text()


def test_the_tools_that_are_operations_of_their_own_reach_her_space(
    served: tuple[ServedAccounts, Path, Any],
) -> None:
    """A relation edited, a diagram edited and a diagram arranged are tools with no address of their own
    in the browser's API; she is let through to each, about what is hers."""
    _accounts, root, _wanda = served
    _serve(root)

    related = _called(served, "artifact_edit_connection", {
        "source_entity": OPEN_A, "connection_type": _ASSOCIATION, "target_entity": OPEN_B,
        "description": "Described by her agent.", "dry_run": False,
    })
    drawn = _called(served, "artifact_edit_diagram", {"artifact_id": OPEN_VIEW, "keywords": ["hers"], "dry_run": False})
    arranged = _called(served, "artifact_arrange_diagram", {
        "artifact_id": OPEN_VIEW, "intents": [{"intent": "return_to_automatic", "keys": []}],
    })

    assert not related[0], related[1][:600]
    [relations] = list((root / "projects" / "open").rglob(f"{OPEN_A}.outgoing.md"))
    assert "Described by her agent." in relations.read_text()
    assert not drawn[0], drawn[1][:600]
    assert not arranged[0], arranged[1][:600]


def test_every_other_tool_that_writes_is_refused_to_her_before_it_runs(
    served: tuple[ServedAccounts, Path, Any],
) -> None:
    accounts, _root, wanda = served
    others = sorted(
        tool for tool, operation in CATALOG.by_tool.items()
        if operation.action != "read" and tool not in _CONFINED and tool.startswith(("artifact_", "candidate_"))
    )
    assert len(others) > 20

    async def the_tool(_ctx: Any) -> None:
        raise AssertionError("reached the tool")

    for tool in others:
        request = Request({"type": "http", "app": accounts.app, "state": {PRINCIPAL_KEY: wanda}, "headers": []})
        context = ServerRequestContext(
            session=None, lifespan_context=None, protocol_version=None,  # type: ignore[arg-type]
            method="tools/call", params={"name": tool, "arguments": {}}, request_id=1, request=request,
        )
        with pytest.raises(MCPError):
            asyncio.run(enforce_tool_access(context, the_tool))


def test_the_walk_asks_every_tool_a_role_in_a_space_may_call() -> None:
    assert len(_CONFINED) >= 16
    assert set(_ASKED) | set(_FILED) == set(_CONFINED)
