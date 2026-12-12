"""An input each operation offering `dry_run` refuses, for the fitness function that holds the pair.

One row per operation, by surface: the arguments of a call the real run refuses, stated without `dry_run`.
`tests/architecture/test_a_dry_run_refuses_what_the_real_run_refuses.py` runs each row both ways over a
repository the test creates and requires every operation offering the flag to have a row here, or a row
in `NOT_PROBED_YET` saying why it has none.

A probe names what the scene does not hold, or states what the write path refuses: the refusals a person
meets. It is no census of an operation's refusals; it is the standing check that the dry run of an
operation runs the checks of its real run.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

#: An id of each kind that names nothing in any scene.
NO_ENTITY = "APP@1700000000.nosuch1.no-such-component"
NO_DIAGRAM = "ARC@1700000000.nosuch2.no-such-diagram"
NO_DOCUMENT = "ADR@1700000000.nosuch3.no-such-document"
NO_CANDIDATE = "CAND@1700000000.nosuch4.no-such-candidate"
NO_ICON = "ICN@1700000000.nosuch5.no-such-icon"
NO_PAD = "PAD@1700000000.nosuch6.no-such-pad"
_SERVES = "archimate-serving"


@dataclass(frozen=True)
class Scene:
    """What the test's repository holds: two functions (serving between them is forbidden), two components
    with a serving relation, a diagram of the components, a document, and a candidate the write path refuses."""

    post: str
    close: str
    ledger: str
    billing: str
    diagram: str
    document: str
    unwritable_candidate: str
    candidate_version: str

    @property
    def relation(self) -> str:
        return f"{self.billing}---{self.ledger}@@{_SERVES}"

    @property
    def no_relation(self) -> str:
        return f"{self.ledger}---{self.billing}@@{_SERVES}"


@dataclass(frozen=True)
class RestCall:
    method: str
    path: str
    body: dict[str, Any] | None = None
    query: dict[str, Any] = field(default_factory=dict)


type McpProbe = Callable[[Scene], dict[str, Any]]
type RestProbe = Callable[[Scene], RestCall]

_FORBIDDEN = {"connection_type": _SERVES}
_DIAGRAM_OF_NOTHING: dict[str, Any] = {
    "diagram_type": "archimate-layered", "name": "Of nothing", "entity_ids": [NO_ENTITY], "connection_ids": [],
}

MCP_PROBES: dict[str, McpProbe] = {
    "artifact_create_entity": lambda s: {"artifact_type": "not-a-type", "name": "Nothing"},
    "artifact_add_connection": lambda s: {"source_entity": s.post, "target_entity": s.close, **_FORBIDDEN},
    "artifact_create_diagram": lambda s: {
        "diagram_type": "archimate-layered", "name": "Of nothing", "entity_ids": [NO_ENTITY],
    },
    "artifact_create_matrix": lambda s: {
        "name": "Of nothing", "matrix_markdown": "| | A |\n|---|---|\n| B | x |", "from_entity_ids": [NO_ENTITY],
        "to_entity_ids": [NO_ENTITY],
    },
    "artifact_create_document": lambda s: {"doc_type": "not-a-doc-type", "title": "Nothing"},
    "artifact_edit_document": lambda s: {"artifact_id": NO_DOCUMENT, "title": "Renamed"},
    "artifact_edit_document_table": lambda s: {"artifact_id": NO_DOCUMENT, "table": "rows", "rows": []},
    "artifact_delete_document": lambda s: {"artifact_id": NO_DOCUMENT},
    "artifact_create_icon": lambda s: {
        "name": "Broken", "attribution": "none", "content_base64": "bm90IGFuIGljb24=", "source_format": "svg",
    },
    "artifact_delete_icon": lambda s: {"artifact_id": NO_ICON},
    "artifact_edit_icon": lambda s: {"artifact_id": NO_ICON, "name": "Renamed"},
    "artifact_replace_icon": lambda s: {"artifact_id": NO_ICON, "replacement_id": NO_ICON},
    "artifact_share_icon": lambda s: {"diagram_id": NO_DIAGRAM, "icon_key": "none", "attribution": "none"},
    "artifact_group": lambda s: {"kind": "model-project", "action": "rename", "target": "no-such-group",
                                 "name": "Renamed"},
    "artifact_viewpoint": lambda s: {"action": "delete", "slug": "no-such-viewpoint"},
    "artifact_bulk_write": lambda s: {"items": [
        {"op": "add_connection", "source_entity": s.post, "target_entity": s.close, **_FORBIDDEN},
    ], "detail": "full"},
    "artifact_bulk_delete": lambda s: {"items": [{"op": "delete_entity", "artifact_id": NO_ENTITY}]},
    "artifact_edit_entity": lambda s: {"artifact_id": NO_ENTITY, "name": "Renamed"},
    "artifact_edit_connection": lambda s: {
        "source_entity": s.ledger, "target_entity": s.billing, "connection_type": _SERVES, "description": "x",
    },
    "artifact_edit_diagram": lambda s: {"artifact_id": NO_DIAGRAM, "name": "Renamed"},
    "artifact_edit_connection_associations": lambda s: {
        "source_entity": s.ledger, "connection_type": _SERVES, "target_entity": s.billing,
        "add_entities": [s.post],
    },
    "artifact_delete_entity": lambda s: {"artifact_id": s.ledger},
    "artifact_delete_diagram": lambda s: {"artifact_id": NO_DIAGRAM},
    "artifact_arrange_diagram": lambda s: {"artifact_id": NO_DIAGRAM, "patch": {}},
    "artifact_patch_diagram": lambda s: {"artifact_id": s.diagram, "remove_entity_ids": [s.post]},
    "scratchpad_lift": lambda s: {"artifact_id": NO_PAD, "selection": ["n1"], "version": "v0"},
    "candidate_apply": lambda s: {"artifact_id": s.unwritable_candidate},
    "candidate_apply_as_target_state": lambda s: {"artifact_id": s.unwritable_candidate},
    "candidate_move_into_baseline": lambda s: {"artifact_id": s.unwritable_candidate},
    "candidate_withdraw_target_state": lambda s: {"artifact_id": s.unwritable_candidate},
    "candidate_save_diagram": lambda s: {"artifact_id": NO_CANDIDATE, "based_on": "v0"},
    "candidate_integrate": lambda s: {"candidates": [NO_CANDIDATE, s.unwritable_candidate], "name": "Both"},
    "candidate_delete": lambda s: {"artifact_id": NO_CANDIDATE},
    "analysis_hold_out_test_set": lambda s: {"artifact_id": NO_DOCUMENT},
}

REST_PROBES: dict[str, RestProbe] = {
    "entities_create_entity": lambda s: RestCall("POST", "/api/entities", {
        "artifact_type": "not-a-type", "name": "Nothing",
    }),
    "entities_update_entity": lambda s: RestCall("PATCH", f"/api/entities/{NO_ENTITY}", {"name": "Renamed"}),
    "entities_delete_entity": lambda s: RestCall("DELETE", f"/api/entities/{s.ledger}"),
    "connections_create_connection": lambda s: RestCall("POST", "/api/connections", {
        "source_entity": s.post, "target_entity": s.close, **_FORBIDDEN,
    }),
    "connections_update_connection": lambda s: RestCall(
        "PATCH", f"/api/connections/{s.no_relation}", {"description": "x"},
    ),
    "connections_delete_connection": lambda s: RestCall("DELETE", f"/api/connections/{s.no_relation}"),
    "connections_update_connection_associations": lambda s: RestCall(
        "PATCH", f"/api/connections/{s.no_relation}/associated-entities", {"add_entities": [s.post]},
    ),
    "diagrams_create_diagram": lambda s: RestCall("POST", "/api/diagrams", _DIAGRAM_OF_NOTHING),
    "diagrams_replace_diagram": lambda s: RestCall("PUT", f"/api/diagrams/{NO_DIAGRAM}", _DIAGRAM_OF_NOTHING),
    "diagrams_patch_diagram": lambda s: RestCall("PATCH", f"/api/diagrams/{s.diagram}", {
        "remove_entity_ids": [s.post],
    }),
    "diagrams_delete_diagram": lambda s: RestCall("DELETE", f"/api/diagrams/{NO_DIAGRAM}"),
    "diagrams_update_diagram_classifier_metadata": lambda s: RestCall(
        "PATCH", f"/api/diagrams/{NO_DIAGRAM}/entities/none/metadata", {"patch": {}},
    ),
    "diagrams_update_diagram_attribute_metadata": lambda s: RestCall(
        "PATCH", f"/api/diagrams/{NO_DIAGRAM}/entities/none/attributes/none/metadata", {"patch": {}},
    ),
    "diagrams_sync_diagram_to_model": lambda s: RestCall("POST", f"/api/diagrams/{NO_DIAGRAM}/sync", {}),
    "diagrams_set_diagram_edge_label": lambda s: RestCall(
        "PUT", f"/api/diagrams/{NO_DIAGRAM}/edges/none/label", {"label": "x"},
    ),
    "diagrams_patch_diagram_layout": lambda s: RestCall("PATCH", f"/api/diagrams/{NO_DIAGRAM}/layout", {
        "patch": {},
    }),
    "diagrams_arrange_diagram_layout": lambda s: RestCall(
        "POST", f"/api/diagrams/{NO_DIAGRAM}/layout/arrange", {"intents": []},
    ),
    "documents_create_document": lambda s: RestCall("POST", "/api/documents", {
        "doc_type": "not-a-doc-type", "title": "Nothing",
    }),
    "documents_update_document": lambda s: RestCall("PATCH", f"/api/documents/{NO_DOCUMENT}", {"title": "x"}),
    "documents_delete_document": lambda s: RestCall("DELETE", f"/api/documents/{NO_DOCUMENT}"),
    "documents_update_document_table": lambda s: RestCall(
        "PATCH", f"/api/documents/{NO_DOCUMENT}/tables/rows", {"rows": []},
    ),
    "candidates_delete_candidate": lambda s: RestCall("DELETE", f"/api/candidates/{NO_CANDIDATE}"),
    "candidates_apply_candidate": lambda s: RestCall("POST", f"/api/candidates/{s.unwritable_candidate}/apply", {}),
    "candidates_save_candidate_diagram": lambda s: RestCall(
        "POST", f"/api/candidates/{NO_CANDIDATE}/save-as-diagram", {"based_on": "v0"},
    ),
    "candidates_integrate_candidates": lambda s: RestCall("POST", "/api/candidate-integrations", {
        "candidates": [NO_CANDIDATE, s.unwritable_candidate], "name": "Both",
    }),
    "candidates_apply_candidate_as_target_state": lambda s: RestCall(
        "POST", f"/api/candidates/{s.unwritable_candidate}/apply-as-target-state", {},
    ),
    "candidates_move_candidate_into_baseline": lambda s: RestCall(
        "POST", f"/api/candidates/{s.unwritable_candidate}/move-into-baseline", {},
    ),
    "candidates_withdraw_candidate_target_state": lambda s: RestCall(
        "POST", f"/api/candidates/{s.unwritable_candidate}/withdraw-target-state", {},
    ),
    "documents_hold_out_test_set": lambda s: RestCall(
        "POST", f"/api/stress-analyses/{NO_DOCUMENT}/test-set/hold-out", {},
    ),
    "scratchpads_delete_scratchpad": lambda s: RestCall("DELETE", f"/api/scratchpads/{NO_PAD}"),
    "icons_create_icon": lambda s: RestCall("POST", "/api/icons", {
        "name": "Broken", "attribution": "none", "content_base64": "bm90IGFuIGljb24=", "source_format": "svg",
    }),
    "icons_update_icon": lambda s: RestCall("PATCH", f"/api/icons/{NO_ICON}", {"name": "Renamed"}),
    "icons_delete_icon": lambda s: RestCall("DELETE", f"/api/icons/{NO_ICON}"),
    "icons_replace_icon": lambda s: RestCall("POST", f"/api/icons/{NO_ICON}/replace", {"replacement_id": NO_ICON}),
    "icons_share_diagram_icon": lambda s: RestCall(
        "POST", f"/api/diagrams/{NO_DIAGRAM}/icons/none/share", {"attribution": "none"},
    ),
    "viewpoints_create_viewpoint": lambda s: RestCall("POST", "/api/viewpoints", {"definition": {}}),
    "viewpoints_replace_viewpoint": lambda s: RestCall(
        "PUT", "/api/viewpoints/no-such-viewpoint", {"definition": {}},
    ),
    "viewpoints_delete_viewpoint": lambda s: RestCall("DELETE", "/api/viewpoints/no-such-viewpoint"),
}

#: Operations offering `dry_run` that no probe runs yet, and why, by surface. Shrink-only: a new operation
#: gets a probe, not a row here.
_NEEDS_A_REVIEW = "refuses over a review of an enterprise repository with a git remote, which the scene has not"
_NEEDS_THE_STORE = "refuses inside the confidential store, which the suite runs without, as CI does"
_NEEDS_ADMIN_MODE = "answers only in admin mode over an enterprise repository, which the scene is not served in"
_REFUSES_NOTHING_FOUND = (
    "no input found that it refuses: a missing entity, an unknown relation type, a name already taken and, "
    "replacing, an id that names nothing are all written"
)

NOT_PROBED_YET_MCP: dict[str, str] = {
    "artifact_accept_changes": _NEEDS_A_REVIEW,
    "artifact_promote_to_enterprise": _NEEDS_A_REVIEW,
    "artifact_submit_for_review": _NEEDS_A_REVIEW,
    "artifact_take_back_promotions": _NEEDS_A_REVIEW,
    "assurance_retarget_arch_refs": _NEEDS_THE_STORE,
    "artifact_cleanup_broken_references": (
        "refuses only while the enterprise checkout is behind its remote, which the scene's has none of; "
        "both runs are held to it in test_cleanup_reads_what_the_enterprise_holds"
    ),
}
NOT_PROBED_YET_REST: dict[str, str] = {
    "changes_accept_changes": _NEEDS_A_REVIEW,
    "changes_take_back_promotions": _NEEDS_A_REVIEW,
    "promotion_execute_promotion": _NEEDS_A_REVIEW,
    "assurance_retarget_arch_refs": _NEEDS_THE_STORE,
    "assurance_assign_engagement": _NEEDS_THE_STORE,
    "admin_create_entity": _NEEDS_ADMIN_MODE,
    "admin_update_entity": _NEEDS_ADMIN_MODE,
    "admin_delete_entity": _NEEDS_ADMIN_MODE,
    "admin_create_connection": _NEEDS_ADMIN_MODE,
    "admin_delete_connection": _NEEDS_ADMIN_MODE,
    "admin_create_diagram": _NEEDS_ADMIN_MODE,
    "admin_delete_diagram": _NEEDS_ADMIN_MODE,
    "matrices_create_matrix": _REFUSES_NOTHING_FOUND,
    "matrices_replace_matrix": _REFUSES_NOTHING_FOUND,
    "connections_cleanup_broken_references": (
        "refuses only while the enterprise checkout is behind its remote, which the scene's has none of; "
        "both runs are held to it in test_cleanup_reads_what_the_enterprise_holds"
    ),
}
