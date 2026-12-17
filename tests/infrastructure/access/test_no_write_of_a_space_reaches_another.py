"""No write a role in a space may perform reaches, or tells of, another space. [4.6, I-20]

A walk over the register of writes a role in a space is let through to
(`operations.confined_writes.JUDGED_WHERE_PUBLISHED`), so an operation added to it is walked too — and
fails here until someone says what to ask it with. Wanda writes the space `front`; the repository's other
space holds entities, a relation, a document and diagrams.

Each operation is asked in two ways:

- **addressed to what she cannot read** — every hidden artifact of the kind its address names, as a dry
  run and for real — and, the same request, addressed to an artifact that does not exist. The two
  answers are the same refusal;
- **naming what she cannot read** in its body, where it has a body that names artifacts — an endpoint of
  a relation, a member of a diagram, a group to file into — and, the same request, naming what does not
  exist.

No answer says a hidden artifact's name or an id the request did not supply, none is a failure of the
server, and after each the other space is byte for byte what it was — the whole repository, where the
request was addressed to it.

And a name borne by something she cannot read is hers to use: a refusal for it would say it is there.
"""

from __future__ import annotations

import hashlib
import re
from pathlib import Path
from typing import Any

import pytest

from src.application.access.default_policies import WRITER
from src.application.access.grants import Grant
from src.application.artifacts.repository import ArtifactRepository
from src.application.artifacts.visibility import UNRESTRICTED
from src.application.identity.roles import assign_role
from src.application.operations import CATALOG
from src.application.operations.confined_writes import JUDGED_WHERE_PUBLISHED
from src.domain.artifact_id import connection_id, stable_conn_id
from src.domain.identity.grant_scope import GrantScope
from src.infrastructure.artifact_index import shared_artifact_index
from src.infrastructure.rest.route_policy import ROUTE_POLICY
from src.infrastructure.rest.routers import state
from tests.support.access_fixtures import ENGAGEMENT, ServedAccounts, out_of_the_way_of_the_limits, serving_accounts
from tests.support.identity_fixtures import NOW, account
from tests.support.scoped_corpus import (
    CLOSED,
    CROSSING,
    CROSSING_VIEW,
    INSIDE,
    OPEN_A,
    OPEN_B,
    OPEN_VIEW,
    SHUT_A,
    SHUT_DOC,
    SHUT_INSIDE,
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
_NO_RELATION = stable_conn_id(connection_id(_NO_ENTITY, OPEN_A, "archimate-association"))

#: What each kind of address is asked with: the hidden artifacts of that kind, and one that does not exist.
_HIDDEN: dict[str, tuple[tuple[str, ...], str]] = {
    "entities": ((SHUT_A,), _NO_ENTITY),
    "connections": ((SHUT_INSIDE, CROSSING), _NO_RELATION),
    "diagrams": ((SHUT_VIEW, CROSSING_VIEW), "DIA@1000000297.NoSuch.widget-no-view"),
    "matrices": ((SHUT_VIEW, CROSSING_VIEW), "DIA@1000000297.NoSuch.widget-no-view"),
    "documents": ((SHUT_DOC,), "STD@1000000298.NoSuch.widget-no-standard"),
}
#: The other places of an address: something of the right shape, which nothing in the corpus is.
_ELSEWHERE = {
    "classifier_id": "CLS@1000000290.None.nothing", "attribute_id": "nothing", "edge_key": "a--b", "table": "t",
}

_DIAGRAM = {"diagram_type": "c4-container", "name": "Widget view", "entity_ids": [], "connection_ids": []}
_MATRIX = {"name": "Widget matrix", "entity_ids": [OPEN_A], "conn_type_configs": []}

#: operation → the body an operation that addresses an artifact is sent (None: it takes none).
_ADDRESSED: dict[str, dict[str, Any] | None] = {
    "entities_update_entity": {"summary": "Defaced."},
    "entities_delete_entity": None,
    "connections_update_connection": {"description": "Defaced."},
    "connections_delete_connection": None,
    "connections_update_connection_associations": {"add_entities": [OPEN_A]},
    "diagrams_replace_diagram": _DIAGRAM,
    "diagrams_patch_diagram": {"add_entity_ids": [OPEN_A]},
    "diagrams_delete_diagram": None,
    "diagrams_update_diagram_classifier_metadata": {"patch": {"description": "Defaced."}},
    "diagrams_update_diagram_attribute_metadata": {"patch": {"description": "Defaced."}},
    "diagrams_set_diagram_edge_label": {"label": "Defaced"},
    "diagrams_patch_diagram_layout": {"patch": {}},
    "diagrams_arrange_diagram_layout": {"intents": []},
    "matrices_replace_matrix": _MATRIX,
    "documents_update_document": {"title": "Defaced"},
    "documents_update_document_table": {"rows": []},
    "documents_delete_document": None,
}
_X = "{it}"
#: operation → (address, body with `{it}` where it names another artifact). Asked with each hidden entity
#: in that place, and with one that does not exist.
_NAMING: dict[str, tuple[tuple[str, dict[str, Any]], ...]] = {
    "connections_create_connection": (
        ("/api/connections", {"source_entity": OPEN_A, "connection_type": "archimate-influence", "target_entity": _X}),
        ("/api/connections", {"source_entity": _X, "connection_type": "archimate-influence", "target_entity": OPEN_A}),
    ),
    "connections_update_connection_associations": (
        (f"/api/connections/{INSIDE}/associated-entities", {"add_entities": [_X]}),
    ),
    "diagrams_create_diagram": (("/api/diagrams", {**_DIAGRAM, "group": "open", "entity_ids": [_X]}),),
    "diagrams_replace_diagram": (
        (f"/api/diagrams/{OPEN_VIEW}", {**_DIAGRAM, "entity_ids": [OPEN_A, _X]}),
        # The scope a C4 view is derived from: what it draws is read from the model around it.
        (f"/api/diagrams/{OPEN_VIEW}", {**_DIAGRAM, "diagram_entities": {"_scope_entity_id": _X}}),
    ),
    "diagrams_patch_diagram": (
        (f"/api/diagrams/{OPEN_VIEW}", {"add_entity_ids": [_X]}),
        (f"/api/diagrams/{OPEN_VIEW}", {"remove_entity_ids": [_X]}),
    ),
    "matrices_create_matrix": (
        ("/api/matrices", {**_MATRIX, "entity_ids": [OPEN_A, _X]}),
        ("/api/matrices", {**_MATRIX, "from_entity_ids": [OPEN_A], "to_entity_ids": [_X]}),
    ),
}
#: operation → (method, address, body, status) for a write that files something into the other space's
#: group. Refused as outside her scope — but for a document, which the corpus declares no type for: that
#: is refused for its type before anything is judged, and is here so that the walk asks it at all.
_FILING: dict[str, tuple[str, str, dict[str, Any], int]] = {
    "entities_create_entity":
        ("post", "/api/entities", {"artifact_type": "requirement", "name": "Widget Intruder"}, 403),
    "entities_update_entity": ("patch", f"/api/entities/{OPEN_B}", {}, 403),
    "documents_create_document":
        ("post", "/api/documents", {"doc_type": "standard", "title": "Widget Intrusion"}, 400),
    "diagrams_create_diagram":
        ("post", "/api/diagrams", {**_DIAGRAM, "name": "Widget intrusion view", "entity_ids": [OPEN_A]}, 403),
}
#: (address, body) creating something under the name of what she cannot read, and what bears that name.
_NAMESAKES = (
    ("/api/entities", {"artifact_type": "requirement", "name": "Widget Gamma", "group": "open"}, SHUT_A),
    ("/api/diagrams", {**_DIAGRAM, "name": "Widget closed view", "group": "open", "entity_ids": [OPEN_A]},
     SHUT_VIEW),
)

_WRITES = [row for row in ROUTE_POLICY if row.operation_id in JUDGED_WHERE_PUBLISHED]


@pytest.fixture(scope="module")
def served(tmp_path_factory: pytest.TempPathFactory) -> tuple[ServedAccounts, Path, Any]:
    tmp_path = tmp_path_factory.mktemp("spaces")
    root = two_group_repository(tmp_path, ENGAGEMENT)
    accounts = out_of_the_way_of_the_limits(serving_accounts(tmp_path / "accounts", spaces=lambda: _SPACES))
    _serve(root)
    wanda = account(accounts.identity, "wanda", role=None)
    assign_role(accounts.identity, Grant("account", wanda.id, WRITER, GrantScope(ENGAGEMENT, "front")), actor="t",
                now=NOW)
    browser = accounts.client()
    assert accounts.log_in(browser, "wanda").status_code == 200
    return accounts, root, browser


def _serve(root: Path) -> None:
    state.init_state(ArtifactRepository(shared_artifact_index(root), scope=UNRESTRICTED), root, None)


def _content(root: Path) -> dict[str, str]:
    return {
        str(path.relative_to(root)): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(root.rglob("*")) if path.is_file() and ".arch-repo" not in path.parts
        and ".git" not in path.parts
    }


def _said(answer: Any) -> tuple[int, str]:
    """An answer's status and its error code: what a client can tell two refusals apart by."""
    is_json = answer.headers.get("content-type", "").startswith("application/json")
    detail = answer.json().get("detail") if is_json and isinstance(answer.json(), dict) else None
    return answer.status_code, str(detail.get("code")) if isinstance(detail, dict) else ""


def _told(answer: Any, supplied: str) -> list[str]:
    """What an answer says that it must not: a hidden name, or a hidden id the request did not supply."""
    assert answer.status_code < 500, answer.text[:400]
    return [word for word in _HIDDEN_WORDS if word in answer.text] + [
        hidden for hidden in sorted(CLOSED) if hidden in answer.text and hidden not in supplied
    ]


def _plan(answer: Any, asked_with: str) -> str:
    """What an answer that is not a refusal says, apart from the id it was asked with."""
    if answer.status_code >= 400:
        return ""
    slug = asked_with.rsplit(".", 1)[-1]
    plan = answer.text.replace(asked_with, "<id>").replace(slug, "<slug>")
    plan = re.sub(r"-diagram-\w+/", "-diagram-<temporary>/", plan)  # a preview is rendered in a directory of its own
    return re.sub(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", "<now>", plan)


def _of_the_other_space(content: dict[str, str]) -> dict[str, str]:
    return {path: digest for path, digest in content.items() if "/closed/" in f"/{path}"}


def _with(body: Any, it: str) -> Any:
    if isinstance(body, dict):
        return {key: _with(value, it) for key, value in body.items()}
    if isinstance(body, list):
        return [_with(value, it) for value in body]
    return it if body == _X else body


def _asked(served: tuple[ServedAccounts, Path, Any], method: str, address: str, body: dict[str, Any] | None,
           *, dry_run: bool) -> Any:
    accounts, _root, wanda = served
    send = getattr(wanda, method.lower())
    if body is None:
        return send(address, params={"dry_run": str(dry_run).lower()}, headers=accounts.page_headers)
    return send(address, json={**body, "dry_run": dry_run}, headers=accounts.page_headers)


@pytest.mark.parametrize("dry_run", [True, False], ids=["previewed", "made"])
@pytest.mark.parametrize(
    "row", [row for row in _WRITES if "{" in row.template], ids=lambda row: row.operation_id,
)
@pytest.mark.verifies("REQ@1796315253.GvnkDiA")
def test_a_write_addressed_to_another_space_finds_nothing_there(
    served: tuple[ServedAccounts, Path, Any], row: Any, dry_run: bool,
) -> None:
    _accounts, root, _wanda = served
    _serve(root)
    before = _content(root)
    hidden, nothing = _HIDDEN[row.template.split("/")[2]]

    def address(artifact_id: str) -> str:
        placed = row.template.replace("{artifact_id}", artifact_id).replace("{connection_id}", artifact_id)
        return re.sub(r"\{([^}]+)\}", lambda place: _ELSEWHERE[place.group(1)], placed)

    of_nothing = _asked(served, row.method, address(nothing), _ADDRESSED[row.operation_id], dry_run=dry_run)
    for one in hidden:
        of_the_hidden = _asked(served, row.method, address(one), _ADDRESSED[row.operation_id], dry_run=dry_run)

        assert _told(of_the_hidden, one) == []
        assert _said(of_the_hidden) == _said(of_nothing), (one, of_the_hidden.text[:300], of_nothing.text[:300])
        assert _plan(of_the_hidden, one) == _plan(of_nothing, nothing)
    # An operation that would make what it is addressed to where that is not there (a matrix is replaced
    # or made under the id it is sent) would make it in no space, which is not hers: refused, previewed
    # as made.
    assert of_nothing.status_code >= 400, of_nothing.text[:300]
    assert _content(root) == before


@pytest.mark.parametrize("dry_run", [True, False], ids=["previewed", "made"])
@pytest.mark.parametrize("operation", sorted(_NAMING))
def test_a_write_naming_what_is_in_another_space_is_answered_as_one_naming_nothing(
    served: tuple[ServedAccounts, Path, Any], operation: str, dry_run: bool,
) -> None:
    _accounts, root, _wanda = served
    _serve(root)
    before = _content(root)
    [row] = [row for row in _WRITES if row.operation_id == operation]

    for address, body in _NAMING[operation]:
        of_nothing = _asked(served, row.method, address, _with(body, _NO_ENTITY), dry_run=dry_run)
        of_the_hidden = _asked(served, row.method, address, _with(body, SHUT_A), dry_run=dry_run)

        assert _told(of_the_hidden, SHUT_A) == []
        assert _said(of_the_hidden) == _said(of_nothing), (address, of_the_hidden.text[:300], of_nothing.text[:300])
    # A write that drops what it cannot find and goes on has written — her own content, and none of it
    # naming what she cannot read.
    after = _content(root)
    assert _of_the_other_space(after) == _of_the_other_space(before)
    changed = [path for path in after if after[path] != before.get(path)]
    assert not [path for path in changed if SHUT_A.encode() in (root / path).read_bytes()]


@pytest.mark.parametrize("dry_run", [True, False], ids=["previewed", "made"])
@pytest.mark.parametrize("operation", sorted(_FILING))
def test_a_write_that_files_into_another_space_is_refused(
    served: tuple[ServedAccounts, Path, Any], operation: str, dry_run: bool,
) -> None:
    """Previewed as made: a preview that answered with a plan the write then refused said nothing true."""
    _accounts, root, _wanda = served
    _serve(root)
    before = _content(root)
    method, address, body, refused_as = _FILING[operation]

    answer = _asked(served, method, address, {**body, "group": "closed"}, dry_run=dry_run)

    assert _told(answer, "") == []
    assert answer.status_code == refused_as, answer.text[:600]
    assert _content(root) == before


@pytest.mark.parametrize(("address", "body", "borne_by"), _NAMESAKES, ids=["entity", "diagram"])
def test_a_name_borne_by_what_she_cannot_read_is_hers_to_use(
    served: tuple[ServedAccounts, Path, Any], address: str, body: dict[str, Any], borne_by: str,
) -> None:
    _accounts, root, _wanda = served
    _serve(root)
    before = _content(root)

    under_it = _asked(served, "post", address, body, dry_run=True)
    under_another = _asked(served, "post", address, {**body, "name": "Widget Unheard Of"}, dry_run=True)

    assert under_it.status_code == under_another.status_code == 200, (under_it.text[:400], under_another.text[:400])
    assert under_it.json()["verification"]["valid"] == under_another.json()["verification"]["valid"]
    assert borne_by not in under_it.text and "already exists" not in under_it.text
    assert _content(root) == before


def test_the_walk_asks_every_write_a_role_in_a_space_may_perform() -> None:
    walked = {row.operation_id for row in _WRITES}
    only_tools = {
        operation.operation_id for tool, operation in CATALOG.by_tool.items() if tool == operation.operation_id
    }
    assert walked == JUDGED_WHERE_PUBLISHED - only_tools, "each of them that has an address is served"
    assert JUDGED_WHERE_PUBLISHED & only_tools, "and the rest are tools, walked as tools are"
    addressed = {row.operation_id for row in _WRITES if "{" in row.template}
    assert set(_ADDRESSED) == addressed, "every operation that addresses an artifact says what it is sent"
    assert walked - addressed <= set(_NAMING) | set(_FILING), "and every one that creates is asked as well"
