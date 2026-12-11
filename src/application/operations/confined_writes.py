"""The write operations a role in a space may perform.

A write is held to the spaces its writer may write on what it *changes*, judged where its transaction is
published (`artifacts.write_effects`). A role in a space is therefore let through to a write only where
every change that operation makes is published through a judged transaction — and the kind of thing an
operation is about does not say that. Repairing broken references is about relations and rewrites the
engagement in place; importing a model is about entities and writes each of them without one.

So the operations are named, here, and an operation that is not named is refused to a role in a space by
the decision — which is every operation added from now on, until someone reads what it writes and adds
it. Each group below says what the operation's writes are made of.

Two nets lie under this register, so that a mistake in it refuses instead of publishing: the write
package changes repository files through `repository_files`, which refuses a confined writer's change
outside a transaction's stage; and a transaction refuses, whole, what reaches outside its writer's
spaces.
"""

from __future__ import annotations

#: One artifact written by one operation function of the write package, each of them published as a
#: transaction of its own (`artifact_write.single_write`).
_ONE_ARTIFACT = frozenset({
    "entities_create_entity", "entities_update_entity", "entities_delete_entity",
    "connections_create_connection", "connections_update_connection", "connections_delete_connection",
    "connections_update_connection_associations",
    "documents_create_document", "documents_update_document", "documents_update_document_table",
    "documents_delete_document",
    "diagrams_create_diagram", "diagrams_delete_diagram",
    "matrices_create_matrix", "matrices_replace_matrix",
})
#: Edits of one diagram, all of which end in the diagram edit: a patch of its parts, members and bindings —
#: with a layout change, the save of a canvas session, which carries no model changes — its layout, its
#: arrangement, a label on one of its edges, the metadata of what it holds.
_ONE_DIAGRAM_EDITED = frozenset({
    "diagrams_patch_diagram", "diagrams_patch_diagram_layout", "diagrams_arrange_diagram_layout",
    "diagrams_set_diagram_edge_label",
    "diagrams_update_diagram_classifier_metadata", "diagrams_update_diagram_attribute_metadata",
})
#: A diagram saved from the canvas with the model changes drawn on it: staged together and published as
#: one transaction, or — without model changes — the diagram edit.
_A_SAVE_FROM_THE_CANVAS = frozenset({"diagrams_replace_diagram"})

#: Tools that are operations of their own and make the writes above by the same operation functions:
#: a relation edited or removed, a diagram edited — its bindings applied or detached, its body
#: re-synchronised, each ending in the diagram edit — and a diagram's layout patched or arranged. Without
#: them an agent could not do with a role in a space what its holder does in the browser.
_THE_SAME_WRITES_AS_TOOLS = frozenset({
    "artifact_edit_connection", "artifact_edit_diagram", "artifact_arrange_diagram",
})

JUDGED_WHERE_PUBLISHED: frozenset[str] = (
    _ONE_ARTIFACT | _ONE_DIAGRAM_EDITED | _A_SAVE_FROM_THE_CANVAS | _THE_SAME_WRITES_AS_TOOLS
)
