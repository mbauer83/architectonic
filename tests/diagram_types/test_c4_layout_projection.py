"""Layout joins go through the same C4 projection as the body."""

from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from src.application.modeling.diagram_identities import aliases_stated_in
from src.application.modeling.diagram_layout_statement import joined_to_its_picture
from src.domain.artifact_id import stable_id
from src.domain.diagrams.layout.laid_out_diagram import ProjectedGeometry, ProjectionDrawingInput
from src.domain.diagrams.layout.layout_block import Layout
from src.infrastructure.app_bootstrap import process_runtime_catalogs
from tests.application.derivation._fixtures import FakeQuery, _connection, _entity


def test_the_ontology_catalog_delegates_the_geometry_join_to_the_type(tmp_path: Path) -> None:
    catalogs = process_runtime_catalogs()
    module = catalogs.diagram_types.find_diagram_type("c4-system-context")
    assert module is not None
    joined = ProjectedGeometry({"scope": "Scope"}, {"edge": ("Client", "Scope")})
    drawing = ProjectionDrawingInput({}, [])
    with patch.object(module, "projected_geometry", return_value=joined) as geometry:
        assert catalogs.ontology.projected_geometry("c4-system-context", lambda: drawing, tmp_path) is joined
    geometry.assert_called_once_with(drawing, tmp_path)


def test_a_stored_context_uses_the_projected_endpoints_of_a_rolled_up_serving_relation(tmp_path: Path) -> None:
    system = "APP@1000000000.aaaaaa.system"
    internal = "APP@1000000000.bbbbbb.api"
    customer = "APP@1000000000.cccccc.customer"
    composition = f"{stable_id(system)}---{stable_id(internal)}@@archimate-composition"
    serving = f"{stable_id(internal)}---{stable_id(customer)}@@archimate-serving"
    graph = FakeQuery(
        entities=[
            replace(_entity(system), display_alias="CustomSystem"),
            _entity(internal),
            replace(_entity(customer), display_alias="CustomCustomer"),
        ],
        connections=[
            _connection(composition, system, internal, "archimate-composition"),
            _connection(serving, internal, customer, "archimate-serving"),
        ],
    )
    frontmatter = {
        "diagram-type": "c4-system-context",
        "entity-ids-used": [system, customer],
        "connection-ids-used": [serving],
        "diagram-entities": {},
        "bindings": [{
            "id": "scope", "subject": {"kind": "diagram"},
            "correspondence_kind": "scoped-by", "target": {"entity_id": system},
        }],
    }
    with patch("src.infrastructure.artifact_index.shared_artifact_index_as_read", return_value=graph):
        joined = joined_to_its_picture(
            frontmatter, Layout(), process_runtime_catalogs().ontology, aliases_stated_in(), repo_root=tmp_path,
        )
    assert joined.instance_by_alias == {"CustomSystem": stable_id(system), "CustomCustomer": stable_id(customer)}
    assert joined.relations == {serving: ("CustomCustomer", "CustomSystem")}


def test_a_deployment_does_not_assign_a_layout_key_to_its_title_subject(tmp_path: Path) -> None:
    drawing = ProjectionDrawingInput({
        "software-system": [{"id": "system", "label": "System"}],
        "container": [{"id": "store", "label": "Store", "alias": "store"}],
    }, [])
    geometry = process_runtime_catalogs().ontology.projected_geometry("c4-deployment", lambda: drawing, tmp_path)
    assert geometry is not None
    assert geometry.alias_by_instance == {"store": "store"}
