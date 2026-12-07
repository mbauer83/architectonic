"""Who may read or write entities of a type is part of the mask, and a type restriction hides its
entities. [4.8, I-11]

The grid is drawn per entity type present, beside the kind: a policy that keeps one type from readers
leaves the kind's cell admitted and that type's cell not. Entities of the type are then absent — from
lists, search and the counts, and at their own address as an unknown id is — while the rest of the kind
reads as before; and a writer held to such a mask cannot publish an entity of the type.

"A writer cannot edit a type definition" is held by
`tests/architecture/test_definitions_are_edited_with_a_higher_privilege.py`: every change of
configuration is `administer`.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from starlette.testclient import TestClient

from src.application.access.default_policies import READER
from src.application.access.reader_visibility import NO_SPACES, visibility_of
from src.application.access.scope_mask import Cell, MaskKey, ScopeMask
from src.application.artifacts.repository import ArtifactRepository
from src.application.artifacts.visibility import UNRESTRICTED, Readable, VisibilityScope
from src.application.artifacts.write_effects import outside
from src.domain.identity.principal import PrincipalId
from src.infrastructure.artifact_index import shared_artifact_index
from src.infrastructure.rest.routers import state
from tests.support.access_fixtures import ENGAGEMENT, ServedAccounts, serving_accounts
from tests.support.identity_fixtures import account
from tests.support.scoped_corpus import OPEN_A, OPEN_DOC, two_group_repository
from tests.support.search_visibility_fixtures import entity_md, write_file

GOAL = "GOL@1000000301.Goal.widget-goal"

_NO_REQUIREMENTS = '''
@id("requirements-are-read-by-nobody")
forbid(principal, action in Action::"read", resource)
when { resource is Collection && resource.type == "requirement" };
'''


@pytest.fixture
def served(tmp_path: Path) -> ServedAccounts:
    root = two_group_repository(tmp_path, ENGAGEMENT)
    goal = root / "projects" / "open" / "model" / "motivation" / "goal" / f"{GOAL}.md"
    write_file(goal, entity_md(GOAL, "goal", "Widget Goal", body="About the widget goal."))
    repo = ArtifactRepository(shared_artifact_index(root), scope=UNRESTRICTED)
    served = serving_accounts(
        tmp_path / "accounts", deployment_policies=_NO_REQUIREMENTS,
        entity_types=lambda _engagement: {record.artifact_type for record in repo.list_entities()},
    )
    state.init_state(repo, root, None)
    account(served.identity, "grace", role=READER)
    return served


def _grace(served: ServedAccounts) -> TestClient:
    browser = served.client()
    assert served.log_in(browser, "grace").status_code == 200
    return browser


def test_the_mask_has_a_cell_per_type_present(served: ServedAccounts) -> None:
    cells = _grace(served).get("/api/access/me").json()["mask"]["cells"]

    by_type = {(cell["space"], cell["type"]): cell["read"] for cell in cells
               if cell["repository"] == ENGAGEMENT and cell["kind"] == "entity"}
    assert (by_type[(None, "")], by_type[(None, "goal")]) == (True, True)
    assert by_type.get((None, "requirement"), False) is False, "the type's cell is not read"


def test_entities_of_the_withheld_type_are_absent_and_the_rest_are_read(served: ServedAccounts) -> None:
    grace = _grace(served)

    listed = {item["artifact_id"] for item in grace.get("/api/entities").json()["items"]}
    found = grace.get("/api/search", params={"q": "widget", "limit": 50}).text

    assert GOAL in listed and OPEN_A not in listed
    assert GOAL in found and OPEN_A not in found
    assert grace.get(f"/api/entities/{OPEN_A}").status_code == 404, "absent, as an unknown id is"
    assert grace.get("/api/stats").json()["entities"] == 1


def test_a_type_restriction_hides_nothing_of_another_kind(served: ServedAccounts) -> None:
    """Types are entity types. Withheld from every kind, they once hid every diagram, document and relation
    from a reader held from one type of entity: none of those rows has an entity type to be admitted by."""
    grace = _grace(served)

    listed = {item["artifact_id"] for item in grace.get("/api/documents", params={"limit": 200}).json()["items"]}

    assert OPEN_DOC in listed
    assert grace.get(f"/api/documents/{OPEN_DOC}").status_code == 200


def test_only_the_entity_kind_has_types_withheld() -> None:
    kinds = ("entity", "connection", "diagram", "document")
    readable = {Cell(ENGAGEMENT, None, kind) for kind in kinds} | {Cell(ENGAGEMENT, None, "entity", "goal")}

    scope = visibility_of(
        _mask(readable=readable, types=frozenset({"goal", "requirement"})),
        engagement=ENGAGEMENT, kinds=kinds, content=NO_SPACES,
    )

    assert scope.readable is not None
    assert {entry.kind: entry.types_withheld for entry in scope.readable if entry.kind in kinds} == {
        "entity": {"requirement"}, "connection": frozenset(), "diagram": frozenset(), "document": frozenset(),
    }


def _mask(*, readable: set[Cell], types: frozenset[str]) -> ScopeMask:
    key = MaskKey(ENGAGEMENT, PrincipalId("usr_1"), "session", "a", "e", 1, frozenset(), types)
    return ScopeMask(key, frozenset(readable), frozenset(readable))


def test_a_type_withheld_where_the_kind_is_admitted_is_named_per_place() -> None:
    whole = Cell(ENGAGEMENT, None, "entity")
    mask = _mask(readable={whole, Cell(ENGAGEMENT, None, "entity", "goal")}, types=frozenset({"goal", "requirement"}))

    assert mask.types_withheld("read", ENGAGEMENT, None) == {"requirement"}
    assert mask.types_withheld("read", ENGAGEMENT, "front") == frozenset(), "nothing to withhold where none is read"


def test_a_writer_held_from_a_type_cannot_publish_an_entity_of_it(tmp_path: Path) -> None:
    folder = tmp_path / "model" / "motivation"
    write_file(folder / "requirement" / "REQ@1.a.one.md", entity_md("REQ@1.a.one", "requirement", "One"))
    write_file(folder / "goal" / "GOL@1.b.two.md", entity_md("GOL@1.b.two", "goal", "Two"))
    scope = VisibilityScope.of([Readable("engagement", "entity", types_withheld=frozenset({"requirement"}))])

    refused = outside(scope, "engagement", tmp_path, [
        "model/motivation/requirement/REQ@1.a.one.md", "model/motivation/goal/GOL@1.b.two.md",
        "model/motivation/requirement/REQ@1.c.gone.md",
    ])

    assert refused == ["model/motivation/requirement/REQ@1.a.one.md", "model/motivation/requirement/REQ@1.c.gone.md"]
