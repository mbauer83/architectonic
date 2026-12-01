"""The operation catalog shared by transport registrations."""

from collections.abc import Iterable, Mapping
from types import MappingProxyType

from src.application.operations import access, assurance, authoring, platform, repository, tool_operations
from src.application.operations.entry import Operation


class OperationCatalog:
    def __init__(self, operations: Iterable[Operation]) -> None:
        by_id: dict[str, Operation] = {}
        by_tool: dict[str, Operation] = {}
        for operation in operations:
            if operation.operation_id in by_id:
                raise ValueError(f"Duplicate operation id {operation.operation_id!r}")
            by_id[operation.operation_id] = operation
            if operation.tool_name is not None:
                if operation.tool_name in by_tool:
                    raise ValueError(f"Duplicate tool binding {operation.tool_name!r}")
                by_tool[operation.tool_name] = operation
        self.by_id: Mapping[str, Operation] = MappingProxyType(by_id)
        self.by_tool: Mapping[str, Operation] = MappingProxyType(by_tool)


CATALOG = OperationCatalog(
    (
        *repository.OPERATIONS,
        *authoring.OPERATIONS,
        *platform.OPERATIONS,
        *access.OPERATIONS,
        *assurance.OPERATIONS,
        *tool_operations.OPERATIONS,
    )
)
