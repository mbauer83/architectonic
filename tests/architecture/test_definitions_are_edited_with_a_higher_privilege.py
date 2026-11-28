"""Editing what content is *made of* needs more than editing content. [4.8]

A writer creates and edits entities and their attribute values. Type definitions, attribute profiles,
viewpoint definitions and the like decide what every entity of the repository may be, for everyone: a
change there is administration. Every such thing is a `ConfigurationResource` to the operation catalog,
so the rule is one line over the catalog — an operation that changes configuration is `administer` —
with the exceptions named, each with why a writer may.
"""

from __future__ import annotations

from src.application.access.policy_schema import current_schema
from src.application.operations import CATALOG
from src.domain.operation_resource import ConfigurationResource

#: Configuration a writer may change, and why it is not a definition.
_A_WRITERS_TO_CHANGE: dict[str, str] = {
    "viewpoints_replace_viewpoint_pins": "which viewpoints one pins is a reader's own arrangement, not a definition",
    # [I-17] A group created where spaces are in use joins the space of its slug, declaring it if it is
    # new. That gives the writer nothing — a new space is one nobody but engagement-level roles reaches —
    # but it is a writer adding to the structure access is given on; the owner decides whether it stays.
    "groups_create_group": "a group is where content is filed, not what content is made of",
}

_SAMPLE = {"artifact_id": "X@1.a.b", "viewpoint_id": "vp", "name": "n", "slug": "s", "family": "f"}


def _changes_configuration() -> dict[str, str]:
    found = {}
    for operation in CATALOG.by_id.values():
        if operation.action == "read":
            continue
        try:
            resource = operation.resolve(_SAMPLE)
        except (ValueError, KeyError):
            continue
        if isinstance(resource, ConfigurationResource):
            found[operation.operation_id] = operation.action
    return found


def test_an_operation_that_changes_configuration_is_administration() -> None:
    writable = {
        operation_id for operation_id, action in _changes_configuration().items()
        if action != "administer" and operation_id not in _A_WRITERS_TO_CHANGE
    }

    assert writable == set()


def test_the_exceptions_are_still_operations_that_change_configuration() -> None:
    assert set(_A_WRITERS_TO_CHANGE) <= set(_changes_configuration())


def test_the_catalog_has_operations_this_rule_is_about() -> None:
    """Otherwise the first test passes over nothing."""
    assert any(action == "administer" for action in _changes_configuration().values())


def test_an_attribute_profile_is_a_resource_a_policy_can_name() -> None:
    """Enforcement on profiles is deferred; the schema names them now, so adding it later changes no schema."""
    schema = current_schema()

    assert "entity AttributeProfile in [Repository] { name: String };" in schema
    assert "AttributeProfile" in schema.split("appliesTo", 1)[1].split("}", 1)[0]
