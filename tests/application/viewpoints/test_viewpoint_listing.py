"""The order every surface lists the viewpoint catalogue in: questions first, then diagram scopes."""

from __future__ import annotations

from src.application.viewpoints.listing import list_viewpoints
from src.domain.viewpoints.viewpoints import Role, ViewpointCatalog, ViewpointDefinition


def _definition(slug: str, role: Role) -> ViewpointDefinition:
    return ViewpointDefinition(slug=slug, version=1, name=slug, role=role)


def test_questions_are_listed_before_diagram_scopes_each_by_slug() -> None:
    catalog = ViewpointCatalog((
        _definition("application-structure", "diagram-scope"),
        _definition("requirements-without-realization", "question"),
        _definition("layered", "diagram-scope"),
        _definition("data-access", "question"),
    ))

    listed = [definition.slug for definition in list_viewpoints(catalog, stakeholder=None)]

    assert listed == ["data-access", "requirements-without-realization", "application-structure", "layered"]
