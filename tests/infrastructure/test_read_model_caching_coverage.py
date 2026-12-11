"""Every cacheable path must actually notice every kind of change.

A wrong 304 is the worst failure this mechanism can produce: the client renders what it
already holds and never learns the server moved on, so there is no error, no log line and no
symptom other than data that is quietly out of date. Correctness therefore cannot rest on
the allowlist looking reasonable — each entry has to be demonstrated.

The safety argument has two parts, and this module tests both.

1. **Caching cannot make a response staler than the source it is derived from.** Every
   allowlisted body is built from the artifact index, and the validator is the index's own
   generation tag. If the index were stale the uncached response would be equally stale, so
   caching adds no new failure mode there — it inherits the index's freshness exactly.

2. **The risk unique to caching is a body that reads something the index does not track.**
   That is a real hazard — viewpoint definitions, repo schemata, git state and the assurance
   store all move without the model generation moving — so it is contained by keeping the
   allowlist to exact paths and proving each one responds to a write of its own kind.
"""

from __future__ import annotations

from pathlib import Path
from urllib.parse import quote

import pytest

from src.application.artifacts.query import ArtifactRepository
from src.application.artifacts.visibility import UNRESTRICTED
from src.infrastructure.artifact_index import shared_artifact_index
from src.infrastructure.backend.read_model_caching import _entity_tag, _is_cacheable
from src.infrastructure.mcp import mcp_artifact_server as mcp
from src.infrastructure.rest.route_policy import CONDITIONAL_READ_TEMPLATES
from src.infrastructure.rest.routers import state as gui_state
from tests.support.api_app import build_api_app

httpx = pytest.importorskip("httpx")


class _Url:
    def __init__(self, path: str, query: str = "") -> None:
        self.path, self.query = path, query


class _Request:
    def __init__(self, path: str, query: str = "") -> None:
        self.url = _Url(path, query)


@pytest.fixture()
def repo(tmp_path: Path):  # type: ignore[no-untyped-def]
    root = tmp_path / "engagements" / "ENG-CACHE" / "architecture-repository"
    (root / "model").mkdir(parents=True)
    (root / "diagram-catalog" / "diagrams").mkdir(parents=True)
    (root / "docs").mkdir(parents=True)
    # A document type, so the walk below can address a document. Declared by the repository, not
    # shipped by the product: without one, `POST /api/documents` has no schema to validate against.
    (root / ".arch-repo" / "documents").mkdir(parents=True)
    (root / ".arch-repo" / "documents" / "adr.json").write_text(
        '{"abbreviation": "ADR", "required_sections": ["Context", "Decision", "Consequences"]}',
        encoding="utf-8",
    )
    index = shared_artifact_index([root])
    index.refresh()
    gui_state.init_state(ArtifactRepository(index, scope=UNRESTRICTED), root, None)
    yield root, index


def _tag(index) -> str:  # type: ignore[no-untyped-def]
    """The validator as the middleware would compute it, for a fixed URL."""
    return _entity_tag(str(index.read_model_version().etag), "reader", _Request("/api/entities"))


class TestTheGenerationNoticesEveryArtifactKind:
    """One case per artifact kind an allowlisted body can contain."""

    def test_creating_an_entity_changes_the_validator(self, repo) -> None:  # type: ignore[no-untyped-def]
        root, index = repo
        before = _tag(index)

        mcp.artifact_create_entity(
            artifact_type="requirement", name="Cache Probe", summary="S.",
            dry_run=False, repo_root=str(root),
        )
        index.refresh()

        assert _tag(index) != before

    def test_editing_an_entity_changes_the_validator(self, repo) -> None:  # type: ignore[no-untyped-def]
        root, index = repo
        created = mcp.artifact_create_entity(
            artifact_type="requirement", name="Cache Edit", summary="S.",
            dry_run=False, repo_root=str(root),
        )
        index.refresh()
        before = _tag(index)

        mcp.artifact_edit_entity(
            artifact_id=str(created["artifact_id"]), summary="Changed.",
            dry_run=False, repo_root=str(root),
        )
        index.refresh()

        assert _tag(index) != before

    def test_adding_a_connection_changes_the_validator(self, repo) -> None:  # type: ignore[no-untyped-def]
        root, index = repo
        source = mcp.artifact_create_entity(
            artifact_type="requirement", name="Cache Source", summary="S.",
            dry_run=False, repo_root=str(root))["artifact_id"]
        target = mcp.artifact_create_entity(
            artifact_type="outcome", name="Cache Target", summary="S.",
            dry_run=False, repo_root=str(root))["artifact_id"]
        index.refresh()
        before = _tag(index)

        mcp.artifact_add_connection(
            source_entity=str(source), target_entity=str(target),
            connection_type="archimate-realization", description="Realizes.",
            dry_run=False, repo_root=str(root),
        )
        index.refresh()

        assert _tag(index) != before

    def test_deleting_an_entity_changes_the_validator(self, repo) -> None:  # type: ignore[no-untyped-def]
        root, index = repo
        created = mcp.artifact_create_entity(
            artifact_type="requirement", name="Cache Delete", summary="S.",
            dry_run=False, repo_root=str(root),
        )
        index.refresh()
        before = _tag(index)

        mcp.artifact_delete_entity(
            artifact_id=str(created["artifact_id"]), dry_run=False, repo_root=str(root),
        )
        index.refresh()

        assert _tag(index) != before


class TestTheAllowlistStaysHonest:
    def test_a_template_does_not_adopt_its_own_sub_routes(self) -> None:
        """The eligibility set is templates now, matched whole. A prefix match would adopt every
        route added beneath a listed one without anyone deciding it qualified — and identity in the
        path means those sub-routes exist. `/api/entities/{id}/display-item` is the witness: it sits
        under two eligible templates and is not eligible itself. It replaced `/neighbors`, which was
        the witness until 0.2.0 established that the neighbourhood *is* model-derived — an example
        that has since become eligible proves nothing about prefix matching."""
        assert _is_cacheable("/api/entities")
        assert not _is_cacheable("/api/entities/APP@1.ab.thing/display-item")
        assert not _is_cacheable("/api/entities/")

    @pytest.mark.parametrize("path", [
        "/api/viewpoints", "/api/entity-schemata/goal", "/api/entity-taxonomy",
        "/api/sync/status", "/api/assurance/stats",
    ])
    def test_sources_outside_the_index_are_not_cached(self, path: str) -> None:
        """Each of these moves without the model generation moving."""
        assert not _is_cacheable(path)

    def test_the_allowlist_has_not_silently_grown(self) -> None:
        """A change here must come with a demonstration above, so pin the set.

        Read from the manifest, which is where eligibility is decided; pinning a literal copy here
        would be the second copy this migration removed."""
        from src.infrastructure.rest.route_policy import CONDITIONAL_READ_TEMPLATES

        assert CONDITIONAL_READ_TEMPLATES == frozenset({
            "/api/entities",
            "/api/entities/{artifact_id}",
            "/api/entities/{artifact_id}/context",
            # 0.2.0: the neighbourhood is a function of the index like the reads beside it, and its
            # derived arm is the most expensive read this surface serves.
            "/api/entities/{artifact_id}/neighbors",
            "/api/connections",
            "/api/diagrams",
            # 0.2.0: the two detail reads the entity one was already eligible for. Same producer.
            "/api/diagrams/{artifact_id}",
            "/api/diagrams/{artifact_id}/entities",
            "/api/documents",
            "/api/documents/{artifact_id}",
            # Scoring is a function of the index, the query and the two kinds of file the index counts
            # beside the model — scratchpads and candidates. `/api/artifact-search` is deliberately
            # absent — it merges assurance-store hits, which the index cannot see.
            "/api/search",
            "/api/reference-search",
            "/api/stats",
        })


class TestEndToEndThroughHttp:
    """The chain that actually matters: middleware + write path + index invalidation.

    The tests above prove the index notices a write. This proves the served validator does —
    including the middleware, the route, and whatever the write path does to the index. A
    green result here is the statement "a client holding the previous answer is told to fetch
    again", which is the only property the cache has to guarantee.
    """

    def _client(self, root: Path):  # type: ignore[no-untyped-def]
        from starlette.testclient import TestClient

        from src.infrastructure.rest.routers.entities.router import router

        return TestClient(build_api_app(router))

    def test_a_write_makes_the_previous_validator_stale(self, repo) -> None:  # type: ignore[no-untyped-def]
        root, index = repo
        client = self._client(root)

        first = client.get("/api/entities")
        assert first.status_code == 200
        tag = first.headers["ETag"]
        # Unchanged model: the client is told it already has the answer.
        assert client.get("/api/entities", headers={"If-None-Match": tag}).status_code == 304

        client.post("/api/entities", json={
            "artifact_type": "requirement", "name": "Http Cache Probe",
            "summary": "S.", "dry_run": False,
        })

        after = client.get("/api/entities", headers={"If-None-Match": tag})
        assert after.status_code == 200, "a client holding the pre-write answer was told it was current"
        assert after.headers["ETag"] != tag
        assert "Http Cache Probe" in after.text

    def test_a_different_query_never_reuses_another_answer(self, repo) -> None:  # type: ignore[no-untyped-def]
        root, index = repo
        client = self._client(root)

        tag = client.get("/api/entities?domain=application").headers["ETag"]

        other = client.get("/api/entities?domain=motivation", headers={"If-None-Match": tag})

        assert other.status_code == 200

class TestEveryEligibleTemplateRevalidates:
    """Each cache-eligible address answers 304 while nothing moved, and 200 once something did.

    Driven from ``CONDITIONAL_READ_TEMPLATES`` — the manifest's own decision — rather than from a
    list written here, so a route made eligible is covered by the fact of being made eligible. The
    end-to-end chain used to be exercised for ``/api/entities`` alone, and five more templates
    became eligible in 0.2.0 with nothing observing them through HTTP.

    A wrong 304 is silent by construction: the client renders what it holds and never learns the
    server moved on. That is why every eligible address is walked rather than a representative one.
    """

    def _client(self, root: Path):  # type: ignore[no-untyped-def]
        from starlette.testclient import TestClient

        from src.infrastructure.rest.routers.connections.router import router as connections_router
        from src.infrastructure.rest.routers.diagrams.router import router as diagrams_router
        from src.infrastructure.rest.routers.documents import router as documents_router
        from src.infrastructure.rest.routers.entities.router import router as entities_router
        from src.infrastructure.rest.routers.entities.search import router as entity_search_router

        return TestClient(build_api_app(
            entities_router, entity_search_router, connections_router, diagrams_router, documents_router,
        ))

    def _seed(self, client) -> dict[str, str]:  # type: ignore[no-untyped-def]
        """One artifact of each kind an eligible template addresses, and its id."""
        entity = client.post("/api/entities", json={
            "artifact_type": "requirement", "name": "Cache Walk Requirement",
            "summary": "S.", "dry_run": False,
        }).json()
        diagram = client.post("/api/diagrams", json={
            "diagram_type": "archimate-motivation", "name": "Cache Walk Diagram",
            "entity_ids": [entity["artifact_id"]], "connection_ids": [], "dry_run": False,
        }).json()
        document = client.post("/api/documents", json={
            "doc_type": "adr", "title": "Cache Walk Decision", "dry_run": False,
        }).json()
        return {
            "entity": str(entity["artifact_id"]),
            "diagram": str(diagram["artifact_id"]),
            "document": str(document["artifact_id"]),
        }

    @staticmethod
    def _address(template: str, seeded: dict[str, str]) -> str:
        """A template with its identity filled in, or the collection address unchanged.

        `/api/connections` and the searches take their subject in the query, so they are addressed
        the way a client addresses them rather than skipped — a read with a required parameter is
        still a read whose validator has to move.
        """
        kind = ("diagram" if template.startswith("/api/diagrams")
                else "document" if template.startswith("/api/documents")
                else "entity")
        filled = template.replace("{artifact_id}", quote(seeded[kind], safe=""))
        if filled == "/api/connections":
            return f"/api/connections?entity_id={quote(seeded['entity'], safe='')}"
        if filled in {"/api/search", "/api/reference-search"}:
            return f"{filled}?q=Cache"
        return filled

    def test_the_manifest_names_the_addresses_this_walk_covers(self) -> None:
        # A frozenset that emptied would make the parametrised walk below vacuous.
        assert len(CONDITIONAL_READ_TEMPLATES) > 5

    @pytest.mark.parametrize("template", sorted(CONDITIONAL_READ_TEMPLATES))
    def test_the_address_revalidates_and_a_write_makes_its_validator_stale(
        self, repo, template: str,  # type: ignore[no-untyped-def]
    ) -> None:
        root, _index = repo
        client = self._client(root)
        seeded = self._seed(client)
        address = self._address(template, seeded)

        first = client.get(address)
        assert first.status_code == 200, f"{address}: {first.text}"
        tag = first.headers.get("ETag")
        assert tag, f"{address} is cache-eligible and served no ETag"

        unchanged = client.get(address, headers={"If-None-Match": tag})
        assert unchanged.status_code == 304, f"{address} did not revalidate against its own tag"

        client.post("/api/entities", json={
            "artifact_type": "requirement", "name": "Cache Walk Invalidator",
            "summary": "S.", "dry_run": False,
        })

        after = client.get(address, headers={"If-None-Match": tag})
        assert after.status_code == 200, f"{address} told a client holding the pre-write answer it was current"
        assert after.headers.get("ETag") != tag


class TestTheIncrementalDoorNoticesEveryKind:
    """`apply_file_changes` is the path a live write and the watcher both take.

    The tests above call `refresh()`, which rebuilds everything and therefore bumps the
    generation whatever happened — they prove the validator is derived from the index, not
    that the index notices. Incremental application is where a kind can be missed: it
    classifies each path and applies a per-kind updater, so a kind nobody classified is the
    realistic way stale content gets served. Two guarantees are pinned here — every kind that
    *is* classified bumps the generation, and anything that is *not* classified falls back to
    a full refresh rather than being ignored.
    """

    def _entity(self, root: Path, artifact_id: str, name: str) -> Path:
        path = root / "model" / "motivation" / "requirement" / f"{artifact_id}.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            f"---\nartifact-id: {artifact_id}\nartifact-type: requirement\nname: \"{name}\"\n"
            f"version: 0.1.0\nstatus: active\nlast-updated: '2026-04-21'\n---\n\n"
            f"<!-- §content -->\n\n## {name}\n\nContent.\n\n"
            "<!-- §display -->\n\n### archimate\n\n"
            f"```yaml\ndomain: Motivation\nelement-type: Requirement\nlabel: \"{name}\"\n```\n",
            encoding="utf-8",
        )
        return path

    def test_an_entity_file_bumps_the_generation(self, repo) -> None:  # type: ignore[no-untyped-def]
        root, index = repo
        before = index.read_model_version().generation

        path = self._entity(root, "REQ@1000000000.CovAA.probe", "Incremental Probe")

        assert index.apply_file_changes([path]).generation > before

    def test_an_outgoing_file_bumps_the_generation(self, repo) -> None:  # type: ignore[no-untyped-def]
        root, index = repo
        source = "REQ@1000000000.CovBB.src"
        target = "REQ@1000000001.CovCC.tgt"
        index.apply_file_changes([
            self._entity(root, source, "Src"), self._entity(root, target, "Tgt"),
        ])
        before = index.read_model_version().generation

        path = root / "model" / "motivation" / "requirement" / f"{source}.outgoing.md"
        path.write_text(
            f"---\nsource: {source}\n---\n\n"
            f"| Target | Type | Description |\n|---|---|---|\n"
            f"| {target} | archimate-realization | Realizes. |\n",
            encoding="utf-8",
        )

        assert index.apply_file_changes([path]).generation > before

    def test_a_diagram_bumps_the_generation(self, repo) -> None:  # type: ignore[no-untyped-def]
        root, index = repo
        before = index.read_model_version().generation

        path = root / "diagram-catalog" / "diagrams" / "MAT@1000000003.CovEE.probe-matrix.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            "---\nartifact-id: MAT@1000000003.CovEE.probe-matrix\nartifact-type: diagram\n"
            "diagram-type: matrix\nname: \"Probe Matrix\"\nversion: 0.1.0\nstatus: active\n"
            "last-updated: '2026-04-21'\n---\n\n| A | B |\n|---|---|\n| 1 | 2 |\n",
            encoding="utf-8",
        )

        assert index.apply_file_changes([path]).generation > before

    def test_a_document_bumps_the_generation(self, repo) -> None:  # type: ignore[no-untyped-def]
        root, index = repo
        before = index.read_model_version().generation

        path = root / "docs" / "adr" / "0001-a-decision.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("# A Decision\n\nBody.\n", encoding="utf-8")

        assert index.apply_file_changes([path]).generation > before

    def test_an_unclassifiable_path_falls_back_to_a_full_refresh(self, repo) -> None:  # type: ignore[no-untyped-def]
        """The defence that makes the list of kinds above non-exhaustive by design."""
        root, index = repo
        before = index.read_model_version().generation

        path = root / "some-future-artifact-kind" / "thing.yaml"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("kind: unknown\n", encoding="utf-8")

        assert index.apply_file_changes([path]).generation > before

    def test_a_rendered_picture_moves_the_generation_without_a_rescan(self, repo, monkeypatch) -> None:  # type: ignore[no-untyped-def]
        """The one path that is neither classified nor a reason to refresh: a scan reads nothing in the
        rendered tree, and a diagram write publishes two pictures beside its source. Each cost a rescan of
        the whole repository, which was most of what a layout save waited for."""
        root, index = repo
        before = index.read_model_version().generation
        rescans: list[None] = []
        monkeypatch.setattr(type(index), "refresh", lambda _self: rescans.append(None))

        rendered = root / "diagram-catalog" / "rendered"
        pictures = [rendered / f"ARC@1000000004.CovFF.probe.{kind}" for kind in ("png", "svg")]
        rendered.mkdir(parents=True, exist_ok=True)
        for picture in pictures:
            picture.write_bytes(b"drawn")

        assert index.apply_file_changes(pictures).generation > before
        assert rescans == []

    def test_a_directory_falls_back_to_a_full_refresh(self, repo) -> None:  # type: ignore[no-untyped-def]
        root, index = repo
        before = index.read_model_version().generation

        assert index.apply_file_changes([root / "model"]).generation > before

    def test_a_deletion_bumps_the_generation(self, repo) -> None:  # type: ignore[no-untyped-def]
        """Removal is the case where "nothing new to parse" could be mistaken for "nothing changed"."""
        root, index = repo
        path = self._entity(root, "REQ@1000000002.CovDD.gone", "Doomed")
        index.apply_file_changes([path])
        before = index.read_model_version().generation

        path.unlink()

        assert index.apply_file_changes([path]).generation > before
