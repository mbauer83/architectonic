"""Entry point shim for arch-mcp-stdio-write."""

from src.infrastructure.mcp.arch_mcp_stdio import main_for


def main_write(argv: list[str] | None = None) -> None:
    """Bridge that routes to the write MCP server."""
    main_for("write", argv)


if __name__ == "__main__":
    main_write()
