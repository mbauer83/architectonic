"""MCP servers exposing artifact tools.

Two separate servers share the same unified backend:
- mcp_read  → /mcp/read  (query + verify tools; safe for read-only agents)
- mcp_write → /mcp/write (create, edit, delete, promote tools)

Tool logic lives in:
- src/infrastructure/mcp/artifact_mcp/ (MCP tool wrappers)
- src/domain/, src/application/ (domain and application logic)
- src/infrastructure/write/artifact_write/ (writer I/O operations)
"""

import os

from src.infrastructure.mcp.artifact_mcp import (
    register_edit_tools,
    register_query_tools,
    register_verify_tools,
    register_write_tools,
)
from src.infrastructure.mcp.artifact_mcp.caller_access_tools import register_caller_access_tools
from src.infrastructure.mcp.artifact_mcp.candidate_tools import (
    register_candidate_read_tools,
    register_candidate_write_tools,
)
from src.infrastructure.mcp.artifact_mcp.change_tools import (  # noqa: F401
    artifact_discard_change,
    artifact_list_changes,
    register_change_read_tools,
    register_change_write_tools,
)
from src.infrastructure.mcp.artifact_mcp.cleanup_tools import register_cleanup_tools
from src.infrastructure.mcp.artifact_mcp.delete_tools import (  # noqa: F401
    artifact_delete_diagram,
    artifact_delete_entity,
)
from src.infrastructure.mcp.artifact_mcp.edit_tools import (  # noqa: F401
    artifact_edit_connection,
    artifact_edit_connection_associations,
    artifact_edit_diagram,
    artifact_edit_entity,
)
from src.infrastructure.mcp.artifact_mcp.layout_tools import register_layout_read_tools, register_layout_tools
from src.infrastructure.mcp.artifact_mcp.notice_tools import (  # noqa: F401
    artifact_clear_change_notice,
    artifact_list_change_notices,
    artifact_take_back_promotions,
    register_notice_read_tools,
    register_notice_write_tools,
)
from src.infrastructure.mcp.artifact_mcp.patch_tools import register_patch_tools
from src.infrastructure.mcp.artifact_mcp.review_tools import (  # noqa: F401
    artifact_accept_changes,
    artifact_list_reviews,
    artifact_read_review,
    artifact_reject_changes,
    register_review_read_tools,
    register_review_write_tools,
)
from src.infrastructure.mcp.artifact_mcp.scratchpad_tools import (
    register_scratchpad_read_tools,
    register_scratchpad_write_tools,
)
from src.infrastructure.mcp.artifact_mcp.sync_status_tools import register_sync_status_tools
from src.infrastructure.mcp.artifact_mcp.verify_tools import (  # noqa: F401
    artifact_verify,
    artifact_verify_all,
    artifact_verify_file,
)
from src.infrastructure.mcp.artifact_mcp.write import sync_ops as _sync_ops
from src.infrastructure.mcp.artifact_mcp.write.entity import register_guidance

# Re-export tool functions for direct calling in tests.
from src.infrastructure.mcp.artifact_mcp.write_tools import (  # noqa: F401
    artifact_add_connection,
    artifact_authoring_guidance,
    artifact_bulk_delete,
    artifact_create_diagram,
    artifact_create_document,
    artifact_create_entity,
    artifact_create_icon,
    artifact_create_matrix,
    artifact_edit_document,
    artifact_help,
    artifact_promote_to_enterprise,
    artifact_viewpoint,
)
from src.infrastructure.mcp.call_tool_normalizer import install_call_tool_normalizer
from src.infrastructure.mcp.operation_server import OperationServer
from src.infrastructure.mcp.skills_extension import Skills, architecture_skills
from src.infrastructure.mcp.streamable_http_mount import log_level

_READ_SERVER_NAME = os.getenv("ARCH_MCP_READ_SERVER_NAME", "arch_artifacts_read")
_WRITE_SERVER_NAME = os.getenv("ARCH_MCP_WRITE_SERVER_NAME", "arch_artifacts_write")

_READ_INSTRUCTIONS = (
    "Architecture repository read-only tools (explore, query + verify). "
    "Safe for read-only contexts and agents without write permissions."
)
_WRITE_INSTRUCTIONS = (
    "Architecture repository write tools (create, edit, delete, promote). "
    "Requires write access to the engagement repository."
)

mcp_read = OperationServer(
    name=_READ_SERVER_NAME,
    instructions=_READ_INSTRUCTIONS,
    log_level=log_level(),  # type: ignore[arg-type]
    extensions=[Skills(architecture_skills)],
    resource_operation="skills_read",
)

register_query_tools(mcp_read)
register_caller_access_tools(mcp_read)
register_sync_status_tools(mcp_read)
register_verify_tools(mcp_read)
register_scratchpad_read_tools(mcp_read)
register_change_read_tools(mcp_read)
register_review_read_tools(mcp_read)
register_notice_read_tools(mcp_read)
register_candidate_read_tools(mcp_read)
register_layout_read_tools(mcp_read)
register_guidance(mcp_read)
install_call_tool_normalizer(mcp_read)


mcp_write = OperationServer(
    name=_WRITE_SERVER_NAME,
    instructions=_WRITE_INSTRUCTIONS,
    log_level=log_level(),  # type: ignore[arg-type]
)

register_write_tools(mcp_write)
register_edit_tools(mcp_write)
register_layout_tools(mcp_write)
register_patch_tools(mcp_write)
register_scratchpad_write_tools(mcp_write)
register_change_write_tools(mcp_write)
register_review_write_tools(mcp_write)
register_notice_write_tools(mcp_write)
register_cleanup_tools(mcp_write)
register_candidate_write_tools(mcp_write)

_sync_ops.register(mcp_write)
# Same dispatch treatment as the read server: incoming tool-name normalization,
# compact YAML responses, and — critically — rejection of unknown parameters
# (otherwise a mistyped arg is silently dropped and the tool runs with defaults).
install_call_tool_normalizer(mcp_write)
