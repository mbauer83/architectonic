"""A role in a space opens the operations whose answers are selected row by row, and no others. [4.4, 4.7]

A principal whose only role is in a space is refused by the engine for the engagement as a whole, and is
then let through where the operation can be placed in a space. That second step is safe only for
operations whose effect is confined by something else: a read answered from the scoped repository. An
operation on the working tree, the history, a candidate or a scratchpad is not, and one opened by
mistake shows a reader of one space the others.

So this walks the whole operation catalog as a *writer* of one space and holds what is reachable to
exactly three sets: operations on a kind a space holds, reads of the kind every reader of the engagement
shares (icons), and the operations registered below as answered from the index's rows. Of the writes it
holds what is reachable to the register of writes judged where they are published. A new operation
is in none of them until someone decides it, and until then it is refused.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from src.application.access.authorization import Permitted
from src.application.access.default_policies import WRITER
from src.application.access.grants import Grant
from src.application.access.reader_visibility import SHARED_KIND
from src.application.identity.roles import assign_role
from src.application.operations import CATALOG
from src.application.operations.confined_writes import JUDGED_WHERE_PUBLISHED
from src.domain.identity.grant_scope import GrantScope
from src.domain.identity.principal import Principal, SessionCredential
from src.domain.operation_resource import RepositoryResource, ResourceReference
from src.domain.repository.groups import SPACE_KINDS
from tests.support.access_fixtures import ENGAGEMENT, ServedAccounts, serving_accounts
from tests.support.identity_fixtures import NOW, account

#: Reads of no one kind that are answered from the repository as its reader sees it (`r.rows`). Each is
#: here because its handler reads through the scoped repository and through nothing else; the walk in
#: tests/infrastructure/access/test_no_read_names_what_is_outside_the_readers_space.py holds that for
#: the ones served over HTTP.
ANSWERED_FROM_ROWS = frozenset({
    "entities_search_artifacts",
    "entities_search_display_artifacts",
    "documents_search_reference_artifacts",
    "taxonomy_read_repository_stats",
    "viewpoints_execute_viewpoint",
    "viewpoints_execute_viewpoint_diagram",
    "viewpoints_execute_viewpoint_projection",
    "viewpoints_export_viewpoint_csv",
    "viewpoints_export_viewpoint_render",
    "viewpoints_summarize_viewpoint",
    "artifact_query_list_artifacts",
    "artifact_query_viewpoint",
})

#: Every name an operation's resolver may ask its arguments for, so each resolves to its usual resource.
_ARGUMENTS = {
    key: "REQ@1000000201.OpenA.widget-alpha"
    for key in (
        "artifact_id", "entity_id", "diagram_id", "document_id", "connection_id", "short_id", "id",
        "candidate_id", "scratchpad_id", "icon_id", "note_id", "source_entity", "target_entity",
    )
} | {"connection_type": "archimate-association", "filename": "DIA@1000000207.OpenView.widget-view.png",
     "action": "execute"}


@pytest.fixture(scope="module")
def in_one_space(tmp_path_factory: pytest.TempPathFactory) -> tuple[ServedAccounts, Principal]:
    directory: Path = tmp_path_factory.mktemp("catalog")
    served = serving_accounts(directory, spaces=lambda: {"front": {}, "back": {}})
    ada = account(served.identity, "ada", role=None)
    front = GrantScope(ENGAGEMENT, "front")
    assign_role(served.identity, Grant("account", ada.id, WRITER, front), actor="t", now=NOW)
    return served, Principal(ada.id, SessionCredential("ses_1"))


def _resource(operation_id: str) -> ResourceReference | None:
    try:
        return CATALOG.by_id[operation_id].resolve(_ARGUMENTS)
    except ValueError:
        return None


def _reached(in_one_space: tuple[ServedAccounts, Principal]) -> dict[str, ResourceReference | None]:
    served, ada = in_one_space
    reached = {}
    for operation_id, operation in CATALOG.by_id.items():
        if operation.self_service:
            continue
        resource = _resource(operation_id)
        if resource is not None and not (isinstance(resource, RepositoryResource) and resource.scope != "enterprise"):
            continue  # not about the engagement repository: the deployment, a configuration, assurance
        decision = served.access.would_permit(ada, operation, lambda operation=operation: operation.resolve(_ARGUMENTS))
        if isinstance(decision, Permitted):
            reached[operation_id] = resource
    return reached


def test_what_a_role_in_a_space_reaches_is_of_a_kind_a_space_holds_or_registered(
    in_one_space: tuple[ServedAccounts, Principal],
) -> None:
    reached = _reached(in_one_space)

    stray = {
        operation_id: resource for operation_id, resource in reached.items()
        if not (isinstance(resource, RepositoryResource) and resource.kind in (*SPACE_KINDS, SHARED_KIND))
        and operation_id not in ANSWERED_FROM_ROWS
    }
    assert stray == {}


def test_the_writes_it_reaches_are_the_ones_judged_where_they_are_published(
    in_one_space: tuple[ServedAccounts, Principal],
) -> None:
    """A role in a space writes through the operations every change of which is published through a judged
    transaction, and through no other: not a group operation, not an import, not a repair, not a
    candidate or a scratchpad, and no administration."""
    reached = _reached(in_one_space)

    written = {operation_id for operation_id in reached if CATALOG.by_id[operation_id].action != "read"}
    assert written == JUDGED_WHERE_PUBLISHED


def test_every_confined_write_is_a_write_of_a_kind_a_space_holds() -> None:
    for operation_id in sorted(JUDGED_WHERE_PUBLISHED):
        operation = CATALOG.by_id[operation_id]
        resource = _resource(operation_id)
        assert operation.action == "write", operation_id
        assert isinstance(resource, RepositoryResource) and resource.kind in SPACE_KINDS, operation_id
        assert resource.scope != "enterprise", operation_id


def test_the_whole_engagement_writes_stay_out_of_the_register() -> None:
    """Named, so that adding one of them to the register is a decision someone reads twice."""
    assert not JUDGED_WHERE_PUBLISHED & {
        "entities_import_model", "connections_cleanup_broken_references", "diagrams_sync_diagram_to_model",
        "documents_start_stress_analysis", "icons_create_icon", "groups_create_group",
        "candidates_create_candidate", "scratchpads_create_scratchpad", "sync_save_engagement",
        "changes_discard_change",
    }


def test_the_register_is_exactly_the_operations_declared_as_answered_from_rows() -> None:
    declared = {
        operation_id for operation_id in CATALOG.by_id
        if isinstance(resource := _resource(operation_id), RepositoryResource) and resource.across_rows
    }

    assert declared == ANSWERED_FROM_ROWS


def test_the_walk_reaches_the_reads_it_should(in_one_space: tuple[ServedAccounts, Principal]) -> None:
    reached = _reached(in_one_space)

    assert ANSWERED_FROM_ROWS <= set(reached)
    assert {"entities_list_entities", "entities_read_entity", "diagrams_list_diagrams"} <= set(reached)
    assert not {"changes_list_changes", "sync_read_sync_changes", "sync_read_sync_status",
                "candidates_list_candidates", "scratchpads_list_scratchpads"} & set(reached)
    assert len(reached) > 30
