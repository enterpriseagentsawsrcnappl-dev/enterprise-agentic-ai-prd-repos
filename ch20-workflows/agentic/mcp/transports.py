"""Tool transports. Only the in-process transport is enabled in this release.

An in-process tool is a FastMCP-decorated function in mcp_servers/. The same module can
also be started as a standalone MCP server over stdio for an external MCP client. The
stdio/http transports are reserved in the manifest schema and are rejected until a server
has been reviewed and approved (PRD-005: stdio is for local development only).
"""

from __future__ import annotations

import importlib
from typing import Any, Protocol


class ToolTransport(Protocol):
    def call(self, tool: dict[str, Any], arguments: dict[str, Any], context: dict[str, Any]) -> Any: ...


class InProcessTransport:
    _cache: dict[tuple[str, str], Any] = {}

    def call(self, tool: dict[str, Any], arguments: dict[str, Any], context: dict[str, Any]) -> Any:
        key = (tool["module"], tool["function"])
        if key not in self._cache:
            module = importlib.import_module(tool["module"])
            self._cache[key] = getattr(module, tool["function"])
        fn = self._cache[key]
        kwargs = dict(arguments)
        if tool.get("inject_context"):
            kwargs["context"] = context  # set by the platform, never supplied by the model
        return fn(**kwargs)


def transport_for(tool: dict[str, Any]) -> ToolTransport:
    if tool["transport"] == "in_process":
        return InProcessTransport()
    raise ValueError(f"transport '{tool['transport']}' is not enabled in this release")
