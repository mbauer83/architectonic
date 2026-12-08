"""No read operation of the application tells a reader of one space anything of another. [4.4, 4.5]

A walk over the route policy, so an operation added later is walked too. Every `GET` that is not a
stream is asked by an account whose only role is in the space `front`, against a repository whose other
space holds entities, a relation, a document and diagrams with names of their own — and which holds, in
no space at all, a scratchpad, a candidate architecture, a commit and an uncommitted change that speak of
that other space. Each operation is
asked once per hidden artifact, with that artifact's id in every place of its address, and once with ids
of the reader's own content — so both an item read and what a visible item's answer says of its
neighbours are covered.

An answer may refuse, may not find, may hold the reader's content. It may not contain a hidden
artifact's name, may not contain a hidden id the request did not itself supply, and may not be a failure
of the server: a 500 is an answer nobody decided to give.
"""

from __future__ import annotations

import re
import subprocess
from collections.abc import Iterator
from pathlib import Path

import pytest

from src.application.access.default_policies import READER
from src.application.access.grants import Grant
from src.application.artifacts.repository import ArtifactRepository
from src.application.artifacts.visibility import UNRESTRICTED
from src.application.identity.roles import assign_role
from src.domain.identity.grant_scope import GrantScope
from src.infrastructure.artifact_index import shared_artifact_index
from src.infrastructure.picture_reading.portable_file import ReaderBundle
from src.infrastructure.rest.route_policy import ROUTE_POLICY, STREAM
from src.infrastructure.rest.routers import state
from src.infrastructure.rest.routers.diagrams import _portable
from tests.support.access_fixtures import ENGAGEMENT, ServedAccounts, out_of_the_way_of_the_limits, serving_accounts
from tests.support.identity_fixtures import NOW, account
from tests.support.scoped_corpus import (
    CLOSED,
    CROSSING,
    CROSSING_VIEW,
    INSIDE,
    OPEN_A,
    OPEN_B,
    OPEN_DOC,
    OPEN_VIEW,
    SHUT_A,
    SHUT_DOC,
    SHUT_PAD,
    SHUT_VIEW,
    two_group_repository,
    with_what_no_space_holds,
)

_KINDS = ("entity", "connection", "diagram", "document")
_SPACES = {
    "front": dict.fromkeys(_KINDS, frozenset({"open"})),
    "back": dict.fromkeys(_KINDS, frozenset({"closed"})),
}
#: What only the hidden content says: names and prose no id carries.
_HIDDEN_WORDS = ("Widget Gamma", "Widget Delta", "Widget Secret", "Widget view 1000000208", "Widget view 1000000209")
_ASKED_WITH = (
    SHUT_A, SHUT_VIEW, SHUT_DOC, SHUT_PAD, CROSSING, CROSSING_VIEW, OPEN_A, OPEN_B, OPEN_VIEW, OPEN_DOC, INSIDE,
)
_READS = [row for row in ROUTE_POLICY if row.method == "GET" and row.response_kind != STREAM]


@pytest.fixture(scope="module", autouse=True)
def _a_built_reader() -> Iterator[None]:
    """The portable export answers with a file only where the GUI is built; the walk reads that file.

    Without a reader the export refuses with a 503 before it draws anything, so the walk would see neither
    a leak nor its absence in the one read whose answer leaves the product.
    """
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(_portable, "reader_bundle", lambda: ReaderBundle(script="/* reader */", style="/* style */"))
        yield


@pytest.fixture(scope="module")
def reader(tmp_path_factory: pytest.TempPathFactory) -> object:
    tmp_path = tmp_path_factory.mktemp("spaces")
    root = with_what_no_space_holds(two_group_repository(tmp_path, ENGAGEMENT))
    served = out_of_the_way_of_the_limits(serving_accounts(tmp_path / "accounts", spaces=lambda: _SPACES))
    _serve(root)
    account(served.identity, "wendy")
    writer = served.client()
    served.log_in(writer, "wendy")
    proposed = {"record": {"name": "Rework Widget Gamma", "rationale": "It is too large."}}
    assert writer.post("/api/candidates", json=proposed, headers=served.page_headers).status_code == 200
    # Committed, so the working tree's changes are the one uncommitted edit the corpus made.
    for command in (["add", "candidate-architectures"], ["commit", "-q", "-m", "Propose a rework"]):
        subprocess.run(["git", *command], cwd=root, check=True)
    ada = account(served.identity, "ada", role=None)
    front = GrantScope(ENGAGEMENT, "front")
    assign_role(served.identity, Grant("account", ada.id, READER, front), actor="t", now=NOW)
    account(served.identity, "grace", role=READER)
    return served, root


def _serve(root: Path) -> None:
    state.init_state(ArtifactRepository(shared_artifact_index(root), scope=UNRESTRICTED), root, None)


def _leaks(served: ServedAccounts, login: str, template: str) -> list[str]:
    browser = served.client()
    assert served.log_in(browser, login).status_code == 200
    declared = served.app.openapi()["paths"][template]["get"].get("parameters", [])
    query_names = {parameter["name"] for parameter in declared if parameter["in"] == "query"}
    params = {name: value for name, value in {"q": "widget", "limit": 50}.items() if name in query_names}
    found = []
    for asked in _ASKED_WITH:
        address = re.sub(r"\{[^}]+\}", asked, template)
        answer = browser.get(address, params=params)
        assert answer.status_code < 500, (address, answer.text[:300])
        text = answer.text
        found += [f"{address}: {word}" for word in _HIDDEN_WORDS if word in text]
        found += [f"{address}: {hidden}" for hidden in CLOSED if hidden in text and hidden not in address]
        if "{" not in template:
            break
    return found


@pytest.mark.parametrize("row", _READS, ids=lambda row: row.operation_id)
@pytest.mark.verifies("REQ@1796315253.GvnkDiA")
def test_a_read_names_nothing_of_another_space(reader: tuple[ServedAccounts, Path], row: object) -> None:
    served, root = reader
    _serve(root)

    assert _leaks(served, "ada", row.template) == []  # type: ignore[attr-defined]


def test_the_walk_would_see_a_leak(reader: tuple[ServedAccounts, Path]) -> None:
    """The same walk as a reader of the engagement finds the hidden content, in lists and by id."""
    served, root = reader
    _serve(root)

    seen = [leak for row in _READS for leak in _leaks(served, "grace", row.template)]

    assert any("Widget Gamma" in leak for leak in seen) and any(SHUT_VIEW in leak for leak in seen)
    assert len({leak.split(": ")[0] for leak in seen}) > 10, "the hidden content is reachable by many reads"
    # What no space holds a part of speaks of the closed group too: these are reads a role in a space
    # must not reach at all, because nothing selects their answers row by row.
    for unfiltered in ("/api/candidates", "/api/scratchpads", "/api/sync/changes"):
        assert any(leak.startswith(f"{unfiltered}: ") for leak in seen), unfiltered


def test_the_walk_covers_the_reads() -> None:
    assert len(_READS) > 80
    assert {"entities_list_entities", "entities_search_artifacts"} <= {row.operation_id for row in _READS}
