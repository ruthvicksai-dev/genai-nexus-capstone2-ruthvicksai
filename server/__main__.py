"""Entrypoint for `python -m server` (runs the MCP server over stdio)."""

from server import tools_read as _tools_read  # noqa: F401
from server import tools_write as _tools_write  # noqa: F401
from server.app import mcp


def main() -> None:
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
