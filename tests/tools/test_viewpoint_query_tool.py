"""Functional tests for MCP read tool ``artifact_query_viewpoint``: ``list``/
``execute`` actions, limit default/explicit/clamp, and MCP/REST parity (one shared fixture,
both transports).
"""

from __future__ import annotations

import dataclasses
import json
from collections import defaultdict
from pathlib import Path

import pytest

import src.infrastructure.mcp.artifact_mcp.query_viewpoint_tools as qvt
from src.application.artifacts.visibility import UNRESTRICTED
from src.application.viewpoints.pins import save_pinned_slugs
from src.domain.purpose_lines import Prose
from src.domain.viewpoints.viewpoints import ExecutableViewpointQuery, ViewpointCatalog, ViewpointDefinition
from src.infrastructure.mcp import mcp_artifact_server as mcp
from src.infrastructure.viewpoint_declarations import load_module_viewpoint_catalog
from tests.support.api_app import build_api_app


@pytest.fixture()
def repo(tmp_path: Path) -> Path:
    root = tmp_path / "engagements" / "ENG-T" / "architecture-repository"
    (root / "model").mkdir(parents=True)
    (root / "diagram-catalog" / "diagrams").mkdir(parents=True)
    return root


def _make(repo: Path, artifact_type: str, name: str) -> str:
    r = mcp.artifact_create_entity(artifact_type=artifact_type, name=name, dry_run=False, repo_root=str(repo))
    assert r["wrote"], r
    return str(r["artifact_id"])


def _fn():
    return mcp.mcp_read._tool_manager._tools["artifact_query_viewpoint"].fn


def _catalog_with(*definitions: ViewpointDefinition) -> ViewpointCatalog:
    return ViewpointCatalog(entries=definitions)


@pytest.fixture()
def catalogs():
    from src.infrastructure.app_bootstrap import build_runtime_catalogs, get_module_registry

    return build_runtime_catalogs(get_module_registry())


def _install_catalog(monkeypatch: pytest.MonkeyPatch, catalogs, catalog: ViewpointCatalog) -> None:
    # merged_catalog comes from load_effective_viewpoint_catalog(roots), scoped to the
    # request's own repo_root rather than the workspace-singleton catalogs — patch that
    # instead of runtime_catalogs, which still supplies ontology/registries only.
    monkeypatch.setattr(qvt, "load_effective_viewpoint_catalog", lambda roots: catalog)
    monkeypatch.setattr(qvt, "process_runtime_catalogs", lambda: catalogs)


class TestListAction:
    def test_returns_entries_sorted_by_slug_naming_each(self, monkeypatch, catalogs) -> None:
        """A row names a viewpoint; its summaries are the definition's, read with action='read'.
        Listed whole, the catalogue was ~80 KB as sent."""
        definition_b = ViewpointDefinition(
            slug="b-viewpoint", version=1, name="B", query=ExecutableViewpointQuery()
        )
        definition_a = ViewpointDefinition(slug="a-viewpoint", version=2, name="A")
        _install_catalog(monkeypatch, catalogs, _catalog_with(definition_b, definition_a))

        result = _fn()(action="list")
        slugs = [entry["slug"] for entry in result["viewpoints"]]
        assert slugs == ["a-viewpoint", "b-viewpoint"]

        b_entry = next(e for e in result["viewpoints"] if e["slug"] == "b-viewpoint")
        assert (b_entry["version"], b_entry["name"]) == (1, "B")
        assert not {"query_summary", "scope_summary", "description"} & set(b_entry)

    def test_read_answers_one_viewpoint_with_its_summaries(self, monkeypatch, catalogs) -> None:
        definition_b = ViewpointDefinition(
            slug="b-viewpoint", version=1, name="B", query=ExecutableViewpointQuery()
        )
        definition_a = ViewpointDefinition(slug="a-viewpoint", version=2, name="A")
        _install_catalog(monkeypatch, catalogs, _catalog_with(definition_b, definition_a))

        b_entry = _fn()(action="read", slug="b-viewpoint")["viewpoint"]
        assert b_entry["scope_summary"] == {"unrestricted": True}
        assert b_entry["query_summary"] is not None

        # A query-less definition describes its ACTIVE selection — the scope-derived query —
        # never a blank.
        a_entry = _fn()(action="read", slug="a-viewpoint")["viewpoint"]
        assert a_entry["query_summary"] is not None
        assert "any entity" in a_entry["query_summary"]

    def test_read_of_a_slug_not_in_the_catalog_is_refused(self, monkeypatch, catalogs) -> None:
        _install_catalog(monkeypatch, catalogs, _catalog_with(ViewpointDefinition(slug="a", version=1, name="A")))

        with pytest.raises(ValueError, match="slug"):
            _fn()(action="read", slug="missing")

    def test_pinned_flag_reflects_the_engagement_repo_local_pins_file(self, monkeypatch, catalogs, repo: Path) -> None:
        definition_a = ViewpointDefinition(slug="a-viewpoint", version=1, name="A")
        definition_b = ViewpointDefinition(slug="b-viewpoint", version=1, name="B")
        _install_catalog(monkeypatch, catalogs, _catalog_with(definition_a, definition_b))
        save_pinned_slugs(repo, ("a-viewpoint",))

        result = _fn()(action="list", repo_root=str(repo), repo_scope="engagement")
        pinned = {entry["slug"]: entry["pinned"] for entry in result["viewpoints"]}
        assert pinned == {"a-viewpoint": True, "b-viewpoint": False}


def test_shipped_viewpoints_use_one_spelling_per_stakeholder() -> None:
    package_dir = Path(__file__).resolve().parents[2] / "src" / "ontologies" / "archimate_4"
    spellings: dict[str, set[str]] = defaultdict(set)
    for definition in load_module_viewpoint_catalog(package_dir).entries:
        for stakeholder in definition.stakeholders:
            if isinstance(stakeholder, Prose):
                key = " ".join(stakeholder.text.casefold().replace("-", " ").split())
                spellings[key].add(stakeholder.text)
    assert spellings
    assert {key: values for key, values in spellings.items() if len(values) > 1} == {}


class TestExecuteAction:
    def test_execute_by_slug(self, monkeypatch, catalogs, repo: Path) -> None:
        entity_id = _make(repo, "application-component", "Exec Entity")
        definition = ViewpointDefinition(slug="exec-test", version=1, name="Exec", query=ExecutableViewpointQuery())
        _install_catalog(monkeypatch, catalogs, _catalog_with(definition))

        result = _fn()(action="execute", slug="exec-test", repo_root=str(repo), repo_scope="engagement")
        assert result["slug"] == "exec-test"
        assert entity_id in [entity["id"] for entity in result["entities"]]
        assert result["query_summary"]

    def test_execute_ad_hoc_query(self, monkeypatch, catalogs, repo: Path) -> None:
        entity_id = _make(repo, "application-component", "Ad Hoc Entity")
        _install_catalog(monkeypatch, catalogs, ViewpointCatalog.empty())

        result = _fn()(action="execute", query={}, repo_root=str(repo), repo_scope="engagement")
        assert result["slug"] is None
        assert entity_id in [entity["id"] for entity in result["entities"]]

    def test_unknown_slug_raises(self, monkeypatch, catalogs, repo: Path) -> None:
        _install_catalog(monkeypatch, catalogs, ViewpointCatalog.empty())
        with pytest.raises(ValueError):
            _fn()(action="execute", slug="does-not-exist", repo_root=str(repo), repo_scope="engagement")

    def test_both_slug_and_query_raises(self, monkeypatch, catalogs, repo: Path) -> None:
        _install_catalog(monkeypatch, catalogs, ViewpointCatalog.empty())
        with pytest.raises(ValueError):
            _fn()(action="execute", slug="x", query={}, repo_root=str(repo), repo_scope="engagement")


class TestLimit:
    def test_default_limit_is_mcp_default(self, monkeypatch, catalogs, repo: Path) -> None:
        for i in range(3):
            _make(repo, "application-component", f"Entity {i}")
        _install_catalog(monkeypatch, catalogs, ViewpointCatalog.empty())
        monkeypatch.setattr(
            "src.config.settings.load_settings",
            lambda: {"viewpoints": {"execution_max_entities": 500, "execution_default_entity_limit_mcp": 2}},
        )
        result = _fn()(action="execute", query={}, repo_root=str(repo), repo_scope="engagement")
        assert result["entity_limit"] == 2
        assert result["returned_entity_count"] == 2
        assert result["truncated"] is True

    def test_explicit_limit_overrides_default(self, monkeypatch, catalogs, repo: Path) -> None:
        for i in range(3):
            _make(repo, "application-component", f"Entity {i}")
        _install_catalog(monkeypatch, catalogs, ViewpointCatalog.empty())
        result = _fn()(action="execute", query={}, limit=1, repo_root=str(repo), repo_scope="engagement")
        assert result["entity_limit"] == 1

    def test_limit_clamped_to_hard_cap(self, monkeypatch, catalogs, repo: Path) -> None:
        _make(repo, "application-component", "Solo Entity")
        _install_catalog(monkeypatch, catalogs, ViewpointCatalog.empty())
        monkeypatch.setattr(
            "src.config.settings.load_settings",
            lambda: {"viewpoints": {"execution_max_entities": 1, "execution_default_entity_limit_mcp": 200}},
        )
        result = _fn()(action="execute", query={}, limit=1000, repo_root=str(repo), repo_scope="engagement")
        assert result["entity_limit"] == 1


class TestMcpRestParity:
    def test_trace_counts_agree_for_a_paged_gaps_only_viewpoint(self, monkeypatch, catalogs, repo: Path) -> None:
        from starlette.testclient import TestClient

        from src.application.artifacts.repository import ArtifactRepository
        from src.domain.viewpoints.viewpoint_bindings import QueryParameter
        from src.domain.viewpoints.viewpoint_trace_patterns import (
            InlineBranches,
            NamedBranchEdge,
            NoneLeaf,
            StoredEdge,
            TracePattern,
            TracePatternSet,
        )
        from src.infrastructure.artifact_index import shared_artifact_index
        from src.infrastructure.rest.routers import state as gui_state
        from src.infrastructure.rest.routers.viewpoints.router import fresh_viewpoints_runtime_catalogs_dependency
        from src.infrastructure.rest.routers.viewpoints.router import router as viewpoints_router

        covered = _make(repo, "goal", "Covered Goal")
        _make(repo, "goal", "First Gap")
        _make(repo, "goal", "Second Gap")
        outcome = _make(repo, "outcome", "Realizing Outcome")
        link = mcp.artifact_add_connection(
            source_entity=outcome, target_entity=covered, connection_type="archimate-realization",
            dry_run=False, repo_root=str(repo),
        )
        assert link["wrote"], link
        pattern = TracePattern(
            name="coverage", applies_to=("goal",),
            branches=InlineBranches((
                NamedBranchEdge("g2o", StoredEdge("archimate-realization", "incoming", "outcome")),
            )),
            leaf=NoneLeaf(),
        )
        query = ExecutableViewpointQuery(
            parameters=(QueryParameter("gaps_only", "boolean", required=False, default=False),),
            trace_patterns=TracePatternSet((pattern,)),
        )
        definition = ViewpointDefinition(slug="trace-counts", version=1, name="Trace Counts", query=query)
        merged = _catalog_with(definition)
        catalogs = dataclasses.replace(catalogs, viewpoints=merged)
        _install_catalog(monkeypatch, catalogs, merged)
        request = {"slug": definition.slug, "limit": 1, "parameters": {"gaps_only": True}}
        mcp_result = _fn()(action="execute", repo_root=str(repo), repo_scope="engagement", **request)

        gui_repo = ArtifactRepository(shared_artifact_index([repo]), scope=UNRESTRICTED)
        gui_state.init_state(gui_repo, repo, None)
        app = build_api_app(viewpoints_router)
        app.dependency_overrides[fresh_viewpoints_runtime_catalogs_dependency] = lambda: catalogs
        response = TestClient(app).post("/api/viewpoints/execute", json=request)
        assert response.status_code == 200, response.json()

        rest_trace = response.json()["trace_table"]
        assert json.loads(json.dumps(mcp_result["trace_table"])) == rest_trace
        assert rest_trace["total_rows"] == 3
        assert rest_trace.get("filtered_rows") == 2
        assert rest_trace["returned_rows"] == 1
        assert rest_trace["truncated"] is True

    def test_parameterized_derived_query_has_same_content(self, monkeypatch, catalogs, repo: Path) -> None:
        from starlette.testclient import TestClient

        from src.application.artifacts.repository import ArtifactRepository
        from src.infrastructure.artifact_index import shared_artifact_index
        from src.infrastructure.rest.routers import state as gui_state
        from src.infrastructure.rest.routers.viewpoints.router import fresh_viewpoints_runtime_catalogs_dependency
        from src.infrastructure.rest.routers.viewpoints.router import router as viewpoints_router

        entity_id = _make(repo, "application-component", "Parameterized Entity")
        _install_catalog(monkeypatch, catalogs, ViewpointCatalog.empty())
        query = {
            "query_schema": 1,
            "parameters": [{"name": "entity_type", "type": "string"}],
            "entity_criteria": {
                "kind": "group",
                "conjunction": "and",
                "children": [
                    {
                        "kind": "condition",
                        "attribute": "type",
                        "comparator": "eq",
                        "value": {"from": "parameter", "name": "entity_type"},
                    }
                ],
            },
            "connections": {"enabled": True, "traversal": "derived", "max_hops": 2},
        }
        parameters = {"entity_type": "application-component"}
        mcp_result = _fn()(
            action="execute", query=query, parameters=parameters, limit=500, connection_limit=1000,
            detail="full", repo_root=str(repo), repo_scope="engagement",
        )

        gui_repo = ArtifactRepository(shared_artifact_index([repo]), scope=UNRESTRICTED)
        gui_state.init_state(gui_repo, repo, None)
        app = build_api_app(viewpoints_router)
        app.dependency_overrides[fresh_viewpoints_runtime_catalogs_dependency] = lambda: catalogs
        rest_result = TestClient(app).post(
            "/api/viewpoints/execute", json={"query": query, "parameters": parameters, "limit": 500}
        ).json()

        assert entity_id in [entity["id"] for entity in mcp_result["entities"]]
        mcp_json = json.loads(json.dumps(mcp_result))
        for key in set(mcp_json) - {"executed_at", "duration_ms", "index_generation"}:
            assert mcp_json[key] == rest_result[key], key

    def test_same_query_same_content_both_transports(self, monkeypatch, catalogs, repo: Path) -> None:
        from starlette.testclient import TestClient

        from src.application.artifacts.repository import ArtifactRepository
        from src.infrastructure.artifact_index import shared_artifact_index
        from src.infrastructure.rest.routers import state as gui_state
        from src.infrastructure.rest.routers.viewpoints.router import fresh_viewpoints_runtime_catalogs_dependency
        from src.infrastructure.rest.routers.viewpoints.router import router as viewpoints_router

        entity_id = _make(repo, "application-component", "Parity Entity")
        definition = ViewpointDefinition(slug="parity-test", version=1, name="P", query=ExecutableViewpointQuery())
        merged = _catalog_with(definition)
        patched_catalogs = dataclasses.replace(catalogs, viewpoints=merged)
        monkeypatch.setattr(qvt, "load_effective_viewpoint_catalog", lambda roots: merged)
        monkeypatch.setattr(qvt, "process_runtime_catalogs", lambda: patched_catalogs)

        # Same explicit limits and detail on both transports — MCP and REST intentionally differ in
        # their *default* limits (MCP defaults lower to fit an agent's budget) and MCP's summary
        # leaves out the aggregation, which is not a parity concern: content parity is about the
        # same query asked the same way.
        mcp_result = _fn()(
            action="execute", slug="parity-test", limit=500, connection_limit=1000, detail="full",
            repo_root=str(repo), repo_scope="engagement",
        )

        gui_repo = ArtifactRepository(shared_artifact_index([repo]), scope=UNRESTRICTED)
        gui_state.init_state(gui_repo, repo, None)
        app = build_api_app(viewpoints_router)
        app.dependency_overrides[fresh_viewpoints_runtime_catalogs_dependency] = lambda: patched_catalogs
        client = TestClient(app)
        rest_result = client.post("/api/viewpoints/execute", json={"slug": "parity-test", "limit": 500}).json()

        assert entity_id in [entity["id"] for entity in mcp_result["entities"]]
        # Round-trip the MCP result through JSON so tuple-vs-list is not a false mismatch —
        # both transports serialize to JSON in practice; only the in-process dataclass differs.
        mcp_result_json = json.loads(json.dumps(mcp_result))
        volatile = {"executed_at", "duration_ms", "index_generation"}
        for key in set(mcp_result_json) - volatile:
            assert mcp_result_json[key] == rest_result[key], key


class TestHelpTopic:
    def test_write_help_carries_viewpoints_topic(self) -> None:
        result = mcp.artifact_help()
        assert "viewpoints" in result
        topic = result["viewpoints"]
        assert "comparators" in topic
        assert "reserved_entity_paths" in topic
        assert "canonical_form_example" in topic
        assert topic["parameters"]["types"]
        assert topic["bindings"]["quantifiers"] == ["any", "all"]
        assert topic["derived_attributes"]["traversal"] == ["direct", "derived"]


class TestTheWitnessChainRead:
    """An execution's derived connection names its witnesses; this is where an agent reads the chain."""

    def _chain(self):
        return mcp.mcp_read._tool_manager._tools["artifact_query_witness_chain"].fn

    def test_it_orders_the_witnesses_from_source_to_target(self, repo: Path) -> None:
        a, b, c = (_make(repo, "application-component", name) for name in ("Wa", "Wb", "Wc"))
        made = [
            mcp.artifact_add_connection(
                source_entity=src, target_entity=tgt, connection_type="archimate-serving",
                dry_run=False, repo_root=str(repo),
            )
            for src, tgt in ((b, c), (a, b))
        ]
        ids = [str(answer["artifact_id"]) for answer in made]

        answer = self._chain()(source=a, target=c, via_connection_ids=ids, repo_root=str(repo), repo_scope="engagement")

        assert answer["complete"] is True
        assert [(step["source"], step["target"]) for step in answer["steps"]] == [(a, b), (b, c)]

    def test_a_missing_witness_is_an_incomplete_chain(self, repo: Path) -> None:
        a = _make(repo, "application-component", "Lone")

        answer = self._chain()(source=a, target=a, via_connection_ids=["X@1---Y@2@@gone"], repo_root=str(repo),
                               repo_scope="engagement")

        assert answer == {"complete": False, "steps": []}


class TestAnExecutionFitsAnAgentsBudget:
    @pytest.fixture()
    def execute(self, monkeypatch, catalogs, repo: Path):
        source, left, right = (_make(repo, "application-component", name) for name in ("Hub", "Left", "Right"))
        for target in (left, right):
            made = mcp.artifact_add_connection(
                source_entity=source, target_entity=target, connection_type="archimate-serving",
                dry_run=False, repo_root=str(repo),
            )
            assert made["wrote"], made
        definition = ViewpointDefinition(slug="small", version=1, name="Small", query=ExecutableViewpointQuery())
        _install_catalog(monkeypatch, catalogs, _catalog_with(definition))

        def execute(**kwargs):
            return _fn()(action="execute", slug="small", repo_root=str(repo), repo_scope="engagement", **kwargs)

        return execute, source

    def test_explicit_fields_project_both_row_lists_and_keep_identity(self, execute) -> None:
        run, source = execute
        result = run(fields=["name", "source"])

        assert {frozenset(row) for row in result["entities"]} == {frozenset({"id", "name"})}
        assert {frozenset(row) for row in result["connections"]} == {frozenset({"id", "source"})}
        assert {row["source"] for row in result["connections"]} == {source}

    def test_default_execute_hoists_shared_fields_per_row_list(self, execute) -> None:
        run, source = execute
        result = run()
        measured = {**result, "executed_at": "", "duration_ms": 0, "index_generation": 0}
        print(f"Default execute answer: {len(json.dumps(measured, separators=(',', ':')).encode())} bytes")

        assert result["every_row"]["entities"]["type"] == "application-component"
        assert result["every_row"]["connections"]["source"] == source
        assert all("type" not in row and "id" in row for row in result["entities"])
        assert all("source" not in row and "id" in row for row in result["connections"])

    def test_small_defaults_are_stated_in_the_answer(self, monkeypatch, catalogs, repo: Path) -> None:
        _make(repo, "application-component", "Budget Entity")
        definition = ViewpointDefinition(slug="small", version=1, name="Small", query=ExecutableViewpointQuery())
        _install_catalog(monkeypatch, catalogs, _catalog_with(definition))

        result = _fn()(action="execute", slug="small", repo_root=str(repo), repo_scope="engagement")

        assert (result["entity_limit"], result["connection_limit"]) == (10, 20)

    def test_the_summary_states_the_aggregation_it_leaves_out(self) -> None:
        overview = {"dimension": "group", "nodes": [], "edges": []}

        assert qvt._at_detail({"aggregation": overview}, "summary") == {"aggregation": qvt.AGGREGATION_OMITTED}
        assert qvt._at_detail({"aggregation": overview}, "full") == {"aggregation": overview}
        assert qvt._at_detail({"aggregation": None}, "summary") == {"aggregation": None}
