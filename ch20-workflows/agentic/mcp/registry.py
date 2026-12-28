"""MCP and tool registry (PRD-005).

Tool metadata is loaded from mcp_servers/manifest.json, which follows
contracts/mcp/tool-contract.md. Per-tenant enablement lives in tool_states; an absent
row means the manifest default. Only enabled tools are discoverable by an agent.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

from agentic.core.db import Database
from agentic.core.errors import AppError

REQUIRED_FIELDS = (
    "name", "version", "server", "transport", "risk", "description", "owner", "trust_level",
    "required_permissions", "policy_id", "timeout_ms", "max_output_bytes", "input_schema", "output_schema",
)
ALLOWED_TRANSPORTS = frozenset({"in_process", "stdio", "http"})
ALLOWED_RISKS = frozenset({"read_only", "internal_write", "external_write", "destructive", "financial"})


class ToolRegistry:
    def __init__(self, db: Database, manifest_path: str | Path) -> None:
        self._db = db
        self._tools: dict[str, dict[str, Any]] = {}
        self._load(Path(manifest_path))

    def _load(self, path: Path) -> None:
        data = json.loads(path.read_text())
        for entry in data.get("tools", []):
            self.validate_entry(entry)
            if entry["name"] in self._tools:
                raise ValueError(f"duplicate tool name {entry['name']}")
            self._tools[entry["name"]] = entry

    @staticmethod
    def validate_entry(entry: dict[str, Any]) -> None:
        """Contract check run at load time: a malformed tool never becomes discoverable."""
        missing = [f for f in REQUIRED_FIELDS if f not in entry]
        if missing:
            raise ValueError(f"tool {entry.get('name', '?')} is missing {missing}")
        if entry["transport"] not in ALLOWED_TRANSPORTS:
            raise ValueError(f"tool {entry['name']} uses an unsupported transport")
        if entry["risk"] not in ALLOWED_RISKS:
            raise ValueError(f"tool {entry['name']} declares an unknown risk")
        if entry["transport"] == "in_process" and not {"module", "function"} <= set(entry):
            raise ValueError(f"in-process tool {entry['name']} needs module and function")

    def manifest_names(self) -> list[str]:
        return sorted(self._tools)

    def effective(self, tenant_id: str) -> list[dict[str, Any]]:
        states = {
            r["tool_name"]: r["enabled"]
            for r in self._db.fetch_all("SELECT tool_name, enabled FROM tool_states WHERE tenant_id = %s", (tenant_id,))
        }
        out = []
        for name in sorted(self._tools):
            tool = copy.deepcopy(self._tools[name])
            tool["enabled"] = states.get(name, tool.get("enabled", True))
            tool["tenant_id"] = tenant_id
            out.append(tool)
        return out

    def get(self, tenant_id: str, name: str) -> dict[str, Any]:
        for tool in self.effective(tenant_id):
            if tool["name"] == name:
                return tool
        raise AppError(404, "TOOL_NOT_FOUND", f"Tool '{name}' is not registered")

    def set_enabled(self, tenant_id: str, name: str, enabled: bool, actor_id: str) -> dict[str, Any]:
        self.get(tenant_id, name)  # 404 if unknown
        self._db.execute(
            """
            INSERT INTO tool_states (tenant_id, tool_name, enabled, updated_by)
            VALUES (%s, %s, %s, %s)
            ON CONFLICT (tenant_id, tool_name) DO UPDATE
              SET enabled = EXCLUDED.enabled, updated_by = EXCLUDED.updated_by, updated_at = now()
            """,
            (tenant_id, name, enabled, actor_id),
        )
        return self.get(tenant_id, name)
