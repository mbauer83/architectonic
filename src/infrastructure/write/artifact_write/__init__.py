"""ERP model writer operations package.

This package is the tool/infrastructure side of deterministic writing.
The MCP server should depend on these modules, not embed the logic.
"""

from ._diagram_edge_labels import set_diagram_edge_label
from .connection import add_connection
from .connection_delete import ConnectionRemovalResult, RedrawnDiagram, delete_connection_from_the_model
from .connection_edit import edit_connection, edit_connection_associations, remove_connection
from .diagram import create_diagram
from .diagram_delete import delete_diagram
from .diagram_edit import edit_diagram
from .diagram_membership import drawn_for_edit, rendered_membership, rendering_options_redraw_the_body
from .diagram_sync import refresh_diagram, sync_diagram_to_model
from .document import create_document, delete_document, edit_document
from .entity import create_entity
from .entity_delete import delete_entity
from .entity_edit import edit_entity, promote_entity
from .help import write_help
from .icon import IconInUseError, IconUpload, create_icon, delete_icon, edit_icon, upload_from_base64
from .icon_replace import replace_icon
from .icon_share import share_icon
from .matrix import create_matrix
from .type_guidance import get_type_guidance
from .types import SyncDiagramToModelResult, WriteResult

__all__ = [
    "IconUpload",
    "create_icon",
    "delete_icon",
    "edit_icon",
    "replace_icon",
    "share_icon",
    "IconInUseError",
    "upload_from_base64",
    "SyncDiagramToModelResult",
    "WriteResult",
    "write_help",
    "create_entity",
    "edit_entity",
    "delete_entity",
    "promote_entity",
    "add_connection",
    "edit_connection",
    "edit_connection_associations",
    "remove_connection",
    "delete_connection_from_the_model",
    "ConnectionRemovalResult",
    "RedrawnDiagram",
    "create_diagram",
    "edit_diagram",
    "set_diagram_edge_label",
    "drawn_for_edit",
    "rendered_membership",
    "rendering_options_redraw_the_body",
    "refresh_diagram",
    "sync_diagram_to_model",
    "delete_diagram",
    "create_matrix",
    "get_type_guidance",
    "create_document",
    "edit_document",
    "delete_document",
]
