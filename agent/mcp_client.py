"""Async MCP stdio client with dynamic tool and policy discovery.

This module starts `python -m server` over stdio, reads tool schemas and
annotations directly from the server (zero hardcoded tool schemas in the agent),
loads the policy/runbook resources, and converts MCP tool definitions into
Gemini FunctionDeclarations.
"""

import json
import os
import sys
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, AsyncIterator

from google.genai import types
from mcp import ClientSession, StdioServerParameters, Tool
from mcp.client.stdio import get_default_environment, stdio_client

REPO_ROOT = Path(__file__).resolve().parents[1]


def _server_env() -> dict[str, str]:
    """Build subprocess env keeping MCP defaults plus any VELDRA_* overrides."""
    env = dict(get_default_environment())
    for key, value in os.environ.items():
        if key.startswith("VELDRA_"):
            env[key] = value
    return env


def _clean_json_schema(schema: dict[str, Any]) -> dict[str, Any]:
    """Simplify Pydantic's nullable `anyOf: [T, null]` into clean JSON Schema."""
    cleaned: dict[str, Any] = {}
    for key, value in schema.items():
        if key == "anyOf" and isinstance(value, list):
            non_null = [item for item in value if item.get("type") != "null"]
            if len(non_null) == 1 and isinstance(non_null[0], dict):
                cleaned.update(_clean_json_schema(non_null[0]))
                continue
        if key == "properties" and isinstance(value, dict):
            cleaned[key] = {
                prop: _clean_json_schema(sub) if isinstance(sub, dict) else sub
                for prop, sub in value.items()
            }
        elif key == "items" and isinstance(value, dict):
            cleaned[key] = _clean_json_schema(value)
        elif key == "title":
            continue
        else:
            cleaned[key] = value
    return cleaned


def _parse_tool_result(result: Any) -> Any:
    """Convert an MCP CallToolResult into plain Python data or text.

    In mcp 2.x, list-returning tools emit one TextContent per item (and an
    empty `content` list when the result is `[]`). Parsing each item
    individually preserves real Python lists for log capping and safety checks.
    """
    raw_items = [
        item.text
        for item in (getattr(result, "content", []) or [])
        if getattr(item, "text", None) is not None
    ]
    is_error = bool(getattr(result, "is_error", False))

    if not raw_items:
        return {"error": "Tool returned an error with no details."} if is_error else []

    parsed_items: list[Any] = []
    for text in raw_items:
        try:
            parsed_items.append(json.loads(text))
        except json.JSONDecodeError:
            parsed_items.append(text)

    value: Any = parsed_items[0] if len(parsed_items) == 1 else parsed_items
    if is_error:
        return {"error": value}
    return value


class OpsMCPClient:
    """Wrapper around an active MCP ClientSession connected to `server`."""

    def __init__(self, session: ClientSession) -> None:
        self._session = session
        self.tools: dict[str, Tool] = {}
        self.policy_docs: dict[str, str] = {}

    async def load_capabilities(self) -> None:
        """Discover tools and read all policy/runbook resources from the server."""
        tools_result = await self._session.list_tools()
        self.tools = {tool.name: tool for tool in tools_result.tools}

        resources_result = await self._session.list_resources()
        docs: dict[str, str] = {}
        for resource in resources_result.resources:
            uri = str(resource.uri)
            read_result = await self._session.read_resource(resource.uri)
            text_parts = [
                c.text for c in read_result.contents if getattr(c, "text", None)
            ]
            docs[uri] = "\n".join(text_parts)
        self.policy_docs = docs

    def is_destructive(self, tool_name: str) -> bool:
        """Check the tool's MCP annotation to see if it mutates services."""
        tool = self.tools.get(tool_name)
        return bool(
            tool and tool.annotations and tool.annotations.destructive_hint is True
        )

    def is_read_only(self, tool_name: str) -> bool:
        """Check the tool's MCP annotation to see if it is read-only."""
        tool = self.tools.get(tool_name)
        return bool(
            tool and tool.annotations and tool.annotations.read_only_hint is True
        )

    def gemini_declarations(self) -> list[types.FunctionDeclaration]:
        """Build Gemini FunctionDeclarations dynamically from MCP tool schemas."""
        declarations: list[types.FunctionDeclaration] = []
        for tool in self.tools.values():
            raw_schema = tool.input_schema or {"type": "object", "properties": {}}
            declarations.append(
                types.FunctionDeclaration(
                    name=tool.name,
                    description=tool.description or "",
                    parameters_json_schema=_clean_json_schema(raw_schema),
                )
            )
        return declarations

    async def call_tool(self, name: str, args: dict[str, Any]) -> Any:
        """Invoke a tool on the MCP server and parse its response."""
        result = await self._session.call_tool(name, args)
        return _parse_tool_result(result)


@asynccontextmanager
async def connect_ops_server() -> AsyncIterator[OpsMCPClient]:
    """Start `python -m server` over stdio and yield an initialized OpsMCPClient."""
    params = StdioServerParameters(
        command=sys.executable,
        args=["-m", "server"],
        env=_server_env(),
        cwd=str(REPO_ROOT),
    )
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            client = OpsMCPClient(session)
            await client.load_capabilities()
            yield client
