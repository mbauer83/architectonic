"""A writer of one space, served by REST and by the MCP mounts, over a repository whose other space holds what
a drawing could be made to name: an entity, an application component serving one of hers, and diagrams of its
own that draw her content beside its own.

For the tests that ask every surface which draws, previews or proposes from the model whether it does so as
its reader reads the model (`test_no_drawing_names_what_is_outside_the_readers_space`).
"""

from __future__ import annotations

import asyncio
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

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
from src.domain.identity.grant_scope import GrantScope
from src.domain.identity.token_scope import TokenScope
from src.infrastructure.artifact_index import shared_artifact_index
from src.infrastructure.backend.authentication import PRINCIPAL_KEY
from src.infrastructure.mcp.operation_server import enforce_tool_access
from src.infrastructure.rest.routers import state
from tests.support.access_fixtures import ENGAGEMENT, ServedAccounts, out_of_the_way_of_the_limits, serving_accounts
from tests.support.identity_fixtures import NOW, account
from tests.support.scoped_corpus import CLOSED, two_group_repository
from tests.support.search_visibility_fixtures import entity_md, write_file

_KINDS = ("entity", "connection", "diagram", "document")
SPACES = {"front": dict.fromkeys(_KINDS, frozenset({"open"})), "back": dict.fromkeys(_KINDS, frozenset({"closed"}))}

OPEN_SYSTEM = "APP@1000000211.OpenSys.widget-front-system"
OPEN_LONE = "REQ@1000000213.OpenLone.widget-lone"
SHUT_SYSTEM = "APP@1000000212.ShutSys.widget-hidden-system"
NO_ENTITY = "REQ@1000000299.NoSuch.widget-nowhere"
NO_SYSTEM = "APP@1000000298.NoSys.widget-no-system"
#: Everything of the other space a reader of `front` must not be told: names, and ids she did not send.
HIDDEN_WORDS = ("Widget Gamma", "Widget Delta", "Widget Hidden System", "Widget Secret")
HIDDEN_IDS = frozenset({*CLOSED, SHUT_SYSTEM})


@dataclass(frozen=True)
class Served:
    accounts: ServedAccounts
    root: Path
    browser: Any
    agent: Any

    def serve(self) -> None:
        state.init_state(ArtifactRepository(shared_artifact_index(self.root), scope=UNRESTRICTED), self.root, None)

    def asked(self, method: str, address: str, body: dict[str, Any] | None = None) -> Any:
        """A request of her browser, as her page makes it."""
        send = getattr(self.browser, method)
        return send(address, headers=self.accounts.page_headers) if body is None else send(
            address, json=body, headers=self.accounts.page_headers,
        )

    def called(self, mount: Any, tool: str, arguments: dict[str, Any]) -> str:
        """A tool call of her agent as the mount takes it, decided and bound by its middleware: what it answered,
        structured where it answered so."""
        request = Request({"type": "http", "app": self.accounts.app, "state": {PRINCIPAL_KEY: self.agent},
                           "headers": []})
        params = {"name": tool, "arguments": {**arguments, "repo_root": str(self.root)}}
        context = ServerRequestContext(
            session=None, lifespan_context=None, protocol_version=None,  # type: ignore[arg-type]
            method="tools/call", params=params, request_id=1, request=request,
        )
        entry = mount._lowlevel_server.get_request_handler("tools/call")  # noqa: SLF001

        async def the_tool(ctx: Any) -> Any:
            return await entry.handler(ctx, CallToolRequestParams(name=tool, arguments=params["arguments"]))

        try:
            answer = asyncio.run(enforce_tool_access(context, the_tool))
        except MCPError as refusal:
            return f"refused: {refusal} {refusal.data}"
        wire = answer if isinstance(answer, dict) else answer.model_dump(by_alias=True, mode="json")
        # The text block restates the structure as YAML, folded at a width: ids of other lengths fold it elsewhere.
        return str(wire.get("structuredContent") or wire.get("content"))


def served_writer_of_front(tmp_path: Path, spaces: dict[str, dict[str, frozenset[str]]] = SPACES) -> Served:
    """Wanda, a writer of the space `front`, served over the two-group repository. `spaces` says which groups
    each space holds, for a test that needs `front` to hold more than one."""
    root = two_group_repository(tmp_path, ENGAGEMENT)
    components = root / "projects" / "{group}" / "model" / "application" / "application-component"
    hers, theirs = (Path(str(components).format(group=group)) for group in ("open", "closed"))
    write_file(hers / f"{OPEN_SYSTEM}.md", entity_md(OPEN_SYSTEM, "application-component", "Widget Front System"))
    lone = root / "projects" / "open" / "model" / "motivation" / "requirement" / f"{OPEN_LONE}.md"
    write_file(lone, entity_md(OPEN_LONE, "requirement", "Widget Lone"))
    write_file(theirs / f"{SHUT_SYSTEM}.md", entity_md(SHUT_SYSTEM, "application-component", "Widget Hidden System"))
    write_file(
        theirs / f"{SHUT_SYSTEM}.outgoing.md",
        f"---\nsource-entity: {SHUT_SYSTEM}\nversion: 0.1.0\nstatus: draft\n---\n\n<!-- §connections -->\n\n"
        f"### archimate-serving → {OPEN_SYSTEM}\n\n",
    )
    accounts = out_of_the_way_of_the_limits(serving_accounts(tmp_path / "accounts", spaces=lambda: spaces))
    wanda = account(accounts.identity, "wanda", role=None)
    assign_role(accounts.identity, Grant("account", wanda.id, WRITER, GrantScope(ENGAGEMENT, "front")), actor="t",
                now=NOW)
    browser = accounts.client()
    assert accounts.log_in(browser, "wanda").status_code == 200
    minted = mint_token(accounts.identity, wanda.id, name="agent",
                        scope=TokenScope(engagements=frozenset({ENGAGEMENT}), write=True), now=NOW)
    agent = principal_of_token(accounts.identity, minted.text, source=None, now=NOW)
    served = Served(accounts, root, browser, agent)
    served.serve()
    return served


def told(said: str, supplied: str = "") -> list[str]:
    """What an answer says that it must not: a hidden name, or a hidden id the request did not supply."""
    return [word for word in HIDDEN_WORDS if word in said] + sorted(
        hidden for hidden in HIDDEN_IDS if hidden in said and hidden not in supplied
    )


def apart_from(said: str, asked_with: str) -> str:
    """What an answer says apart from the id it was asked with, an id the write allotted, a request's own id,
    the time, and a rendered picture (whose width follows the length of the id it heads a lifeline with)."""
    plain = said.replace(asked_with, "<id>").replace(asked_with.rsplit(".", 1)[-1], "<slug>")
    plain = re.sub(r"[A-Z]{2,4}@1[7-9]\d{8}\.[A-Za-z0-9_-]+", "<allotted>", plain)  # the corpus's ids are older
    plain = re.sub(r'"request_id":"\w+"', "", plain)
    plain = re.sub(r"base64,[A-Za-z0-9+/=]+", "<picture>", plain)
    return re.sub(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", "<now>", plain)


def sequence_of(entity_id: str) -> dict[str, Any]:
    """A sequence diagram of one lifeline bound to `entity_id`, as a composition states it."""
    return {
        "diagram_type": "sequence", "name": "Widget exchange", "entity_ids": [], "connection_ids": [],
        "diagram_entities": {"lifeline": [{"id": "caller", "entity_id": entity_id}], "message": []},
    }


def c4_view_of(scope: str) -> dict[str, Any]:
    return {
        "diagram_type": "c4-container", "name": "Widget containers", "entity_ids": [], "connection_ids": [],
        "diagram_entities": {"_scope_entity_id": scope},
    }

