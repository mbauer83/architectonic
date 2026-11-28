"""A repository read with a restricted scope answers as if the rest were not there. [4.3, 4.4, 4.5]

The corpus is the test's own: two groups of an engagement repository, `open` and `closed`, each with
entities, a relation inside it, a document and a diagram — and one relation and one diagram that reach
from `open` into `closed`. A reader admitted to `open` alone is asked every kind of question the
repository answers, and no answer may name anything of `closed`: not an entity, not the relation that
crosses into it, not the diagram that draws one of its entities, not a count that includes them.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from src.application.artifacts.repository import ArtifactRepository
from src.application.artifacts.scoped_store import ScopedStore
from src.application.artifacts.visibility import UNRESTRICTED, Readable, VisibilityScope
from src.domain.artifact_id import connection_id, stable_conn_id
from src.infrastructure.artifact_index import shared_artifact_index
from tests.support.search_visibility_fixtures import document_md, entity_md, write_file

_KINDS = ("entity", "connection", "diagram", "document", "scratchpad", "icon")

OPEN_A = "REQ@1000000201.OpenA.widget-alpha"
OPEN_B = "REQ@1000000202.OpenB.widget-beta"
SHUT_A = "REQ@1000000203.ShutA.widget-gamma"
SHUT_B = "REQ@1000000204.ShutB.widget-delta"
INSIDE = stable_conn_id(connection_id(OPEN_A, OPEN_B, "archimate-association"))
CROSSING = stable_conn_id(connection_id(OPEN_B, SHUT_A, "archimate-association"))
SHUT_INSIDE = stable_conn_id(connection_id(SHUT_A, SHUT_B, "archimate-association"))
OPEN_DOC = "STD@1000000205.OpenDoc.widget-standard"
SHUT_DOC = "STD@1000000206.ShutDoc.widget-secret-standard"
OPEN_VIEW = "DIA@1000000207.OpenView.widget-view"
CROSSING_VIEW = "DIA@1000000208.CrossView.widget-crossing-view"
SHUT_VIEW = "DIA@1000000209.ShutView.widget-closed-view"
CLOSED = {SHUT_A, SHUT_B, CROSSING, SHUT_INSIDE, SHUT_DOC, CROSSING_VIEW, SHUT_VIEW}


def _entity(root: Path, group: str, artifact_id: str, name: str, *, to: tuple[str, ...] = ()) -> None:
    folder = root / "projects" / group / "model" / "motivation" / "requirement"
    write_file(folder / f"{artifact_id}.md", entity_md(artifact_id, "requirement", name, body=f"About the {name}."))
    if to:
        write_file(
            folder / f"{artifact_id}.outgoing.md",
            f"---\nsource-entity: {artifact_id}\nversion: 0.1.0\nstatus: draft\n---\n\n"
            + "".join(f"### archimate-association → {target}\n\n" for target in to),
        )


def _diagram(root: Path, group: str, artifact_id: str, entities: list[str], connections: list[str]) -> None:
    write_file(
        root / "diagram-catalog" / "diagrams" / group / f"{artifact_id}.puml",
        f"---\nartifact-id: {artifact_id}\nartifact-type: diagram\ndiagram-type: c4-container\n"
        f"name: Widget view {artifact_id[4:14]}\nversion: 0.1.0\nstatus: draft\nlast-updated: '2026-01-01'\n"
        "entity-ids-used:\n" + "".join(f"  - {one}\n" for one in entities)
        + "connection-ids-used:\n" + "".join(f"  - {one}\n" for one in connections)
        + "---\n@startuml\n@enduml\n",
    )


@pytest.fixture
def root(tmp_path: Path) -> Path:
    root = tmp_path / "engagements" / "ENG-SCOPE" / "architecture-repository"
    _entity(root, "open", OPEN_A, "Widget Alpha", to=(OPEN_B,))
    _entity(root, "open", OPEN_B, "Widget Beta", to=(SHUT_A,))
    _entity(root, "closed", SHUT_A, "Widget Gamma", to=(SHUT_B,))
    _entity(root, "closed", SHUT_B, "Widget Delta")
    write_file(root / "docs" / "standard" / "open" / f"{OPEN_DOC}.md", document_md(OPEN_DOC, "Widget Standard"))
    write_file(root / "docs" / "standard" / "closed" / f"{SHUT_DOC}.md", document_md(SHUT_DOC, "Widget Secret"))
    _diagram(root, "open", OPEN_VIEW, [OPEN_A, OPEN_B], [INSIDE])
    _diagram(root, "open", CROSSING_VIEW, [OPEN_B, SHUT_A], [])
    _diagram(root, "closed", SHUT_VIEW, [SHUT_A, SHUT_B], [SHUT_INSIDE])
    return root


def _admitted_to(*groups: str) -> VisibilityScope:
    return VisibilityScope.of(Readable("engagement", kind, frozenset(groups)) for kind in _KINDS)


@pytest.fixture
def everything(root: Path) -> ArtifactRepository:
    return ArtifactRepository(shared_artifact_index(root), scope=UNRESTRICTED)


@pytest.fixture
def reader(root: Path) -> ArtifactRepository:
    return ArtifactRepository(shared_artifact_index(root), scope=_admitted_to("open"))


def _ids(records: object) -> set[str]:
    return {record.artifact_id for record in records}  # type: ignore[attr-defined]


def test_the_fixture_holds_what_the_reader_must_not_see(everything: ArtifactRepository) -> None:
    assert _ids(everything.list_entities()) >= {OPEN_A, OPEN_B, SHUT_A, SHUT_B}
    assert _ids(everything.list_connections()) == {INSIDE, CROSSING, SHUT_INSIDE}
    assert _ids(everything.list_diagrams()) == {OPEN_VIEW, CROSSING_VIEW, SHUT_VIEW}
    assert _ids(everything.list_documents()) == {OPEN_DOC, SHUT_DOC}
    found = {hit.record.artifact_id for hit in everything.search_artifacts("widget", limit=50).hits}
    assert found >= {SHUT_A, SHUT_DOC, CROSSING_VIEW}


def test_lists_hold_the_readers_own_content_and_nothing_else(reader: ArtifactRepository) -> None:
    assert _ids(reader.list_entities()) == {OPEN_A, OPEN_B}
    assert _ids(reader.list_documents()) == {OPEN_DOC}


def test_a_relation_with_a_hidden_end_is_not_shown_from_the_visible_one(reader: ArtifactRepository) -> None:
    assert _ids(reader.list_connections()) == {INSIDE}
    assert _ids(reader.find_connections_for(OPEN_B)) == {INSIDE}
    assert reader.get_connection(CROSSING) is None


def test_a_diagram_is_shown_only_where_everything_it_draws_is(reader: ArtifactRepository) -> None:
    assert _ids(reader.list_diagrams()) == {OPEN_VIEW}
    assert reader.get_diagram(CROSSING_VIEW) is None
    assert _ids(reader.diagrams_referencing_artifact(OPEN_B)) == {OPEN_VIEW}


@pytest.mark.parametrize("hidden", sorted(CLOSED))
def test_a_lookup_of_hidden_content_answers_as_for_an_id_of_nothing(reader: ArtifactRepository, hidden: str) -> None:
    assert reader.read_artifact(hidden) is None
    assert reader.summarize_artifact(hidden) is None
    assert reader.find_file_by_id(hidden) is None
    assert reader.get_entity(hidden) is None and reader.get_document(hidden) is None


def test_search_finds_nothing_hidden_and_fills_its_window(root: Path, reader: ArtifactRepository) -> None:
    for index in range(12):  # hidden rows that outnumber the window and match the query more strongly
        aid = f"REQ@10000003{index:02d}.Noise{index}.widget-noise-{index}"
        _entity(root, "closed", aid, f"Widget widget widget {index}")
    index = shared_artifact_index(root)
    index.refresh()
    scoped = ScopedStore(index, _admitted_to("open"))

    hits = {hit.record.artifact_id for hit in reader.search_artifacts("widget", limit=50).hits}
    window = scoped.search_fts("widget", limit=2, kinds=frozenset({"entities"}))

    assert hits == {OPEN_A, OPEN_B, INSIDE, OPEN_DOC, OPEN_VIEW}
    assert {row.artifact_id for row in window} == {OPEN_A, OPEN_B}


def test_a_neighbourhood_does_not_reach_through_a_hidden_relation(
    reader: ArtifactRepository, everything: ArtifactRepository,
) -> None:
    assert everything.find_neighbors(OPEN_A, max_hops=3) == {"1": {OPEN_B}, "2": {SHUT_A}, "3": {SHUT_B}}
    assert reader.find_neighbors(OPEN_A, max_hops=3) == {"1": {OPEN_B}}
    assert reader.find_neighbors(SHUT_A, max_hops=3) == {}


def test_counts_include_nothing_hidden(reader: ArtifactRepository, everything: ArtifactRepository) -> None:
    assert sum(everything.connection_counts_for(OPEN_B)) == 2
    assert sum(reader.connection_counts_for(OPEN_B)) == 1
    assert reader.connection_counts_for(OPEN_A) == everything.connection_counts_for(OPEN_A)
    assert reader.connection_counts_for(SHUT_A) == (0, 0, 0)
    assert set(reader.connection_counts()) <= {OPEN_A, OPEN_B}
    stats = reader.stats()
    assert (stats["entities"], stats["connections"], stats["diagrams"], stats["documents"]) == (2, 1, 1, 1)
    assert stats["entities_by_group"] == {"open": 2}


def test_an_entitys_context_lists_only_relations_the_reader_sees(reader: ArtifactRepository) -> None:
    context = reader.read_entity_context(OPEN_B)

    assert context is not None
    listed = [one["artifact_id"] for found in context["connections"].values() for one in found]  # type: ignore[attr-defined]
    assert listed == [INSIDE]
    assert sum(context["counts"].values()) == 1  # type: ignore[attr-defined]
    assert reader.read_entity_context(SHUT_A) is None


def test_id_sets_and_statuses_name_nothing_hidden(root: Path, reader: ArtifactRepository) -> None:
    scoped = ScopedStore(shared_artifact_index(root), _admitted_to("open"))

    assert set(scoped.entity_statuses()) == {OPEN_A, OPEN_B}
    assert reader.entity_ids() == {OPEN_A, OPEN_B}
    assert reader.connection_ids() == {INSIDE}
    assert scoped.entity_status(SHUT_A) is None and scoped.connection_status(CROSSING) is None
    assert scoped.entity_status(OPEN_A) == "draft" and scoped.connection_status(INSIDE) == "draft"


def test_a_reader_admitted_to_nothing_sees_nothing(root: Path) -> None:
    nobody = ArtifactRepository(shared_artifact_index(root), scope=VisibilityScope.of(()))

    assert nobody.list_entities() == [] and nobody.list_diagrams() == [] and nobody.list_documents() == []
    assert nobody.search_artifacts("widget", limit=50).hits == []


def test_an_unrestricted_read_is_not_wrapped(root: Path) -> None:
    index = shared_artifact_index(root)

    assert ArtifactRepository(index, scope=UNRESTRICTED)._store is index
