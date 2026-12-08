"""Read the actual shapes, boundaries and relations emitted by C4-PlantUML."""

from pathlib import Path

import pytest

from src.application.verification.artifact_verifier_syntax import find_plantuml_jar
from src.domain.diagrams.layout.rendered_picture import RenderedPicture
from src.infrastructure.rendering.layout.diagram_picture import plantuml_svg
from src.infrastructure.rendering.layout.plantuml_svg_reader import RelationText, read_rendered_picture
from src.infrastructure.rendering.layout.relation_identities import relation_keys_by_index

pytestmark = pytest.mark.skipif(find_plantuml_jar() is None, reason="PlantUML is not installed")


@pytest.mark.parametrize(
    ("diagram_type", "stdlib", "content", "elements", "boxes"),
    [
        (
            "c4-system-context", "C4_Context",
            'System(app, "Application")\nSystem_Ext(other, "External system")',
            {"app": None, "other": None}, {},
        ),
        (
            "c4-container", "C4_Container",
            'System_Boundary(system, "System") {\n'
            '  ContainerDb(app, "Application", "SQLite")\n'
            '  ContainerQueue_Ext(other, "Events", "AMQP")\n}',
            {"app": "system", "other": "system"}, {"system": None},
        ),
        (
            "c4-component", "C4_Component",
            'Enterprise_Boundary(org, "Enterprise") {\n'
            '  System_Boundary(system, "System") {\n'
            '    Container_Boundary(container, "Container") {\n'
            '      ComponentDb(app, "Application", "SQL")\n'
            '      ComponentQueue_Ext(other, "Jobs", "AMQP")\n'
            '    }\n  }\n}',
            {"app": "container", "other": "container"},
            {"org": None, "system": "org", "container": "system"},
        ),
        (
            "c4-deployment", "C4_Deployment",
            'Deployment_Node(host, "Host", "Linux") {\n'
            '  Deployment_Node(runtime, "Runtime", "Podman") {\n'
            '    Container(app, "Application", "Python")\n'
            '  }\n}\nDeployment_Node(other, "Empty host", "Linux")',
            {"app": "runtime", "other": None}, {"host": None, "runtime": "host"},
        ),
        (
            "c4-system-landscape", "C4_Context",
            'Enterprise_Boundary(org, "Enterprise") {\n'
            '  System(app, "Application")\n'
            '  SystemDb_Ext(other, "Registry")\n}',
            {"app": "org", "other": "org"}, {"org": None},
        ),
    ],
)
def test_c4_picture_reads_shapes_and_relations(
    tmp_path: Path, diagram_type: str, stdlib: str, content: str,
    elements: dict[str, str | None], boxes: dict[str, str | None],
) -> None:
    (tmp_path / "diagram-catalog" / "diagrams").mkdir(parents=True)
    body = (
        f'@startuml\n!include <C4/{stdlib}>\ntitle C4 picture\n'
        'Person(p, "Architect")\nPerson_Ext(ext, "Visitor")\n'
        f'{content}\n'
        'Rel(p, app, "Reads", "HTTPS", $tags="example")\n'
        'Rel(p, app, "Writes", "SQL")\n'
        'ext --> other : Uses\n'
        '@enduml\n'
    )
    svg = plantuml_svg(body, tmp_path, diagram_type)
    picture = read_rendered_picture(svg, relation_text=RelationText.LABEL_ONLY)
    assert isinstance(picture, RenderedPicture), picture
    assert {alias: element.inside for alias, element in picture.elements.items()} == {
        **elements, "p": None, "ext": None,
    }
    assert {alias: box.inside for alias, box in picture.boxes.items()} == boxes
    for alias, parent in (elements | boxes).items():
        if parent:
            extent = picture.extent_of(alias)
            assert extent is not None and picture.boxes[parent].extent.encloses(extent)

    by_index = relation_keys_by_index(picture, {"read": ("p", "app"), "write": ("p", "app"), "use": ("ext", "other")})
    assert {identity.key: picture.relations[index].label for index, identity in by_index.items()} == {
        "read": "Reads [HTTPS]", "write": "Writes [SQL]", "use": "Uses",
    }
    assert all(not any(relation.end_words) for relation in picture.relations)
    assert all(relation.first_marks or relation.second_marks for relation in picture.relations)
