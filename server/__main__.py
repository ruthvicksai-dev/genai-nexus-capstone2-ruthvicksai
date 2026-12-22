"""Entrypoint for `python -m server` (runs the MCP server over stdio)."""

from server.app import mcp


def main() -> None:
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
