"""The question viewpoints the catalogue ships, each executed on a fixture it owns: what comes back is the
answer to its question, in the shape the question wants — a gap list as table rows, a group or a
deployment as a picture of modelled connections, the data access of one element as its neighbours by
access."""

from __future__ import annotations

import pytest

from src.application.viewpoints.evaluate_viewpoint import ViewpointExecutionRequest, evaluate_viewpoint
from src.application.viewpoints.execution_result import ViewpointExecutionResult
from src.application.viewpoints.parameter_binding import ViewpointParameterError
from src.application.viewpoints.registry_snapshot import build_registry_snapshot
from src.infrastructure.app_bootstrap import build_runtime_catalogs, get_module_registry
from tests.application.viewpoints._fixtures import Store, connection, entity

_CATALOGS = build_runtime_catalogs(get_module_registry())
_REGISTRIES = build_registry_snapshot(_CATALOGS, [])


def _element(artifact_id: str, artifact_type: str, domain: str, group: str, status: str = "active"):
    return entity(
        artifact_id=artifact_id, artifact_type=artifact_type, domain=domain, group=group, status=status,
        name=artifact_id.removeprefix("ENT@"),
    )


def _store() -> Store:
    elements = [
        _element("ENT@realized", "requirement", "motivation", "g1"),
        _element("ENT@drafted", "requirement", "motivation", "g1", status="draft"),
        _element("ENT@unrealized", "requirement", "motivation", "g2"),
        _element("ENT@associated", "requirement", "motivation", "g2"),
        _element("ENT@goal", "goal", "motivation", "g1"),
        _element("ENT@traced", "application-component", "application", "g1"),
        _element("ENT@goal-traced", "application-component", "application", "g1"),
        _element("ENT@service-only", "application-component", "application", "g1"),
        _element("ENT@untraced", "application-component", "application", "g2"),
        _element("ENT@service", "service", "common", "g1"),
        _element("ENT@data", "data-object", "application", "g2"),
        _element("ENT@reader", "function", "common", "g2"),
        _element("ENT@node", "technology-node", "technology", "g1"),
        _element("ENT@runtime", "system-software", "technology", "g2"),
        entity(
            artifact_id="ENT@hosting", artifact_type="service", domain="common", group="g1", name="hosting",
            specializations=("technology-service",),
        ),
    ]
    links = [
        ("ENT@traced", "ENT@realized", "archimate-realization"),
        ("ENT@untraced", "ENT@associated", "archimate-association"),
        ("ENT@goal-traced", "ENT@goal", "archimate-realization"),
        ("ENT@service-only", "ENT@service", "archimate-realization"),
        ("ENT@service", "ENT@drafted", "archimate-association"),
        ("ENT@reader", "ENT@data", "archimate-access"),
        ("ENT@service-only", "ENT@data", "archimate-access"),
        ("ENT@untraced", "ENT@service-only", "archimate-serving"),
        ("ENT@node", "ENT@runtime", "archimate-assignment"),
        ("ENT@runtime", "ENT@traced", "archimate-serving"),
        ("ENT@runtime", "ENT@hosting", "archimate-realization"),
    ]
    return Store(
        entities={element.artifact_id: element for element in elements},
        connections=[
            connection(artifact_id=f"CON@{index}", source=source, target=target, conn_type=conn_type)
            for index, (source, target, conn_type) in enumerate(links)
        ],
    )


def _execute(slug: str, **parameters: object) -> ViewpointExecutionResult:
    return evaluate_viewpoint(
        ViewpointExecutionRequest(slug=slug, parameters=parameters or None),
        catalog=_CATALOGS.viewpoints,
        read_access=_store(),
        registries=_REGISTRIES,
        index_generation=None,
        max_entities=500, max_connections=10_000,
        default_limit=500,
        timeout_seconds=10.0,
    )


def _ids(result: ViewpointExecutionResult) -> set[str]:
    return {item.id for item in result.entities}


def _connection_types(result: ViewpointExecutionResult) -> set[str]:
    return {item.type for item in result.connections}


class TestRequirementsWithoutRealization:
    def test_lists_the_requirements_nothing_realizes_and_nothing_else(self) -> None:
        result = _execute("requirements-without-realization")

        assert _ids(result) == {"ENT@drafted", "ENT@unrealized", "ENT@associated"}
        assert result.connections == ()
        assert {row.column_values["name"] for row in result.entities if row.column_values} == {
            "drafted", "unrealized", "associated",
        }

    def test_narrows_by_group_and_by_status(self) -> None:
        assert _ids(_execute("requirements-without-realization", group=["g1"])) == {"ENT@drafted"}
        assert _ids(_execute("requirements-without-realization", status=["active"])) == {
            "ENT@unrealized", "ENT@associated",
        }


class TestComponentsWithoutTrace:
    def test_lists_the_components_that_trace_to_no_requirement_or_goal(self) -> None:
        result = _execute("components-without-trace")

        assert _ids(result) == {"ENT@service-only", "ENT@untraced"}
        assert result.connections == ()

    def test_narrows_by_group(self) -> None:
        assert _ids(_execute("components-without-trace", group=["g2"])) == {"ENT@untraced"}


class TestGroupOverview:
    def test_shows_one_group_with_the_connections_modelled_among_it(self) -> None:
        result = _execute("group-overview", group=["g2"])

        assert _ids(result) == {"ENT@unrealized", "ENT@associated", "ENT@untraced", "ENT@data", "ENT@reader",
                                "ENT@runtime"}
        assert {item.id for item in result.connections} == {"CON@1", "CON@5"}
        assert all(item.via_connection_ids == () for item in result.connections)

    def test_needs_a_group(self) -> None:
        with pytest.raises(ViewpointParameterError):
            _execute("group-overview")


class TestDeployment:
    def test_shows_the_technology_domain_with_its_modelled_connections(self) -> None:
        """A common-domain service specialized as a technology one belongs; an unspecialized one does not."""
        result = _execute("deployment")

        assert _ids(result) == {"ENT@node", "ENT@runtime", "ENT@hosting"}
        assert _connection_types(result) == {"archimate-assignment", "archimate-realization"}

    def test_narrows_by_group(self) -> None:
        assert _ids(_execute("deployment", group=["g1"])) == {"ENT@node", "ENT@hosting"}


class TestDataAccess:
    def test_on_a_data_object_lists_its_readers_and_writers(self) -> None:
        result = _execute("data-access", anchor="ENT@data")

        assert _ids(result) == {"ENT@data", "ENT@reader", "ENT@service-only"}
        assert _connection_types(result) == {"archimate-access"}

    def test_on_a_component_lists_the_data_it_accesses(self) -> None:
        result = _execute("data-access", anchor="ENT@service-only")

        assert _ids(result) == {"ENT@service-only", "ENT@data"}
        assert _connection_types(result) == {"archimate-access"}
