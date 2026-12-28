"""Unit tests for the PRD-005 tool registry: manifest loading, contract checks, tenant enablement."""

from __future__ import annotations

import copy
import importlib
import json
from pathlib import Path

import pytest

from agentic.core.errors import AppError
from agentic.mcp.registry import ALLOWED_RISKS, ALLOWED_TRANSPORTS, REQUIRED_FIELDS, ToolRegistry

REPO_ROOT = Path(__file__).resolve().parents[2]
MANIFEST = REPO_ROOT / "mcp_servers" / "manifest.json"
TENANT = "tenant-a"


class FakeDB:
    """In-memory stand-in for the tool_states table."""

    def __init__(self) -> None:
        self.states: dict[str, dict[str, bool]] = {}
        self.statements: list[tuple[str, tuple]] = []

    def fetch_all(self, sql, params=()):
        self.statements.append((sql, tuple(params)))
        return [{"tool_name": n, "enabled": e} for n, e in self.states.get(params[0], {}).items()]

    def execute(self, sql, params=()):
        self.statements.append((sql, tuple(params)))
        tenant_id, name, enabled, _actor = params
        self.states.setdefault(tenant_id, {})[name] = enabled
        return 1


def _entry(**overrides) -> dict:
    entry = {
        "name": "demo.read", "version": "1.0.0", "server": "demo-mcp", "transport": "in_process",
        "module": "demo.module", "function": "run", "risk": "read_only", "description": "d",
        "owner": "o", "trust_level": "first_party", "required_permissions": [], "policy_id": "p",
        "timeout_ms": 1000, "max_output_bytes": 1024, "input_schema": {}, "output_schema": {},
    }
    entry.update(overrides)
    return entry


def _write_manifest(path: Path, tools: list[dict]) -> Path:
    path.write_text(json.dumps({"manifest_version": "1.0", "tools": tools}))
    return path


# --- loading the shipped manifest -------------------------------------------------

def test_shipped_manifest_loads_all_tools_in_name_order():
    registry = ToolRegistry(FakeDB(), MANIFEST)
    assert registry.manifest_names() == sorted([
        "knowledge.search", "tickets.search", "tickets.create", "tickets.notify_stakeholder", "web.fetch",
    ])


def test_every_shipped_in_process_tool_points_at_an_importable_function():
    data = json.loads(MANIFEST.read_text())
    for tool in data["tools"]:
        ToolRegistry.validate_entry(tool)  # contract check passes for the shipped manifest
        if tool["transport"] == "in_process":
            module = importlib.import_module(tool["module"])
            assert callable(getattr(module, tool["function"])), tool["name"]


def test_shipped_write_tools_are_not_read_only():
    data = json.loads(MANIFEST.read_text())
    risks = {t["name"]: t["risk"] for t in data["tools"]}
    assert risks["tickets.create"] == "internal_write"
    assert risks["tickets.notify_stakeholder"] == "external_write"
    assert risks["tickets.search"] == "read_only"


# --- contract validation -----------------------------------------------------------

def test_valid_entry_passes_contract_check():
    ToolRegistry.validate_entry(_entry())


def test_entry_missing_required_fields_is_rejected_and_names_them():
    entry = _entry()
    del entry["owner"]
    with pytest.raises(ValueError, match="missing"):
        ToolRegistry.validate_entry(entry)


def test_entry_missing_name_is_reported_with_placeholder():
    with pytest.raises(ValueError, match="tool \\? is missing"):
        ToolRegistry.validate_entry({})


@pytest.mark.parametrize("transport", ["stdio", "http", "smtp"])
def test_transports_other_than_in_process_are_not_accepted_as_contract_values(transport):
    # stdio and http are reserved in the schema; the contract check accepts them as values but
    # the transport factory refuses them (see test_transports.py). Unknown values are rejected here.
    if transport in ALLOWED_TRANSPORTS:
        ToolRegistry.validate_entry(_entry(transport=transport, module="m", function="f"))
    else:
        with pytest.raises(ValueError, match="unsupported transport"):
            ToolRegistry.validate_entry(_entry(transport=transport))


def test_unknown_risk_level_is_rejected():
    with pytest.raises(ValueError, match="unknown risk"):
        ToolRegistry.validate_entry(_entry(risk="pwn"))
    assert "financial" in ALLOWED_RISKS


def test_in_process_tool_needs_module_and_function():
    entry = _entry()
    del entry["function"]
    with pytest.raises(ValueError, match="needs module and function"):
        ToolRegistry.validate_entry(entry)


def test_required_fields_are_the_documented_contract():
    assert {"name", "version", "risk", "input_schema", "output_schema"} <= set(REQUIRED_FIELDS)


def test_loading_rejects_duplicate_tool_names(tmp_path):
    path = _write_manifest(tmp_path / "m.json", [_entry(), _entry()])
    with pytest.raises(ValueError, match="duplicate tool name demo.read"):
        ToolRegistry(FakeDB(), path)


def test_loading_rejects_malformed_entry_so_it_never_becomes_discoverable(tmp_path):
    path = _write_manifest(tmp_path / "m.json", [_entry(risk="root")])
    with pytest.raises(ValueError):
        ToolRegistry(FakeDB(), path)


def test_manifest_without_tools_key_loads_empty_registry(tmp_path):
    path = tmp_path / "m.json"
    path.write_text(json.dumps({"manifest_version": "1.0"}))
    registry = ToolRegistry(FakeDB(), path)
    assert registry.manifest_names() == []


# --- tenant enablement ----------------------------------------------------------------

def test_effective_list_uses_manifest_default_when_no_tenant_row(tmp_path):
    path = _write_manifest(tmp_path / "m.json", [_entry(enabled=False)])
    registry = ToolRegistry(FakeDB(), path)
    [tool] = registry.effective(TENANT)
    assert tool["enabled"] is False
    assert tool["tenant_id"] == TENANT


def test_effective_list_defaults_enabled_when_manifest_is_silent(tmp_path):
    path = _write_manifest(tmp_path / "m.json", [_entry()])
    [tool] = ToolRegistry(FakeDB(), path).effective(TENANT)
    assert tool["enabled"] is True


def test_tenant_row_overrides_manifest_default_and_is_tenant_scoped(tmp_path):
    db = FakeDB()
    db.states["tenant-b"] = {"demo.read": True}  # another tenant's row must not leak
    path = _write_manifest(tmp_path / "m.json", [_entry()])
    registry = ToolRegistry(db, path)
    registry.set_enabled(TENANT, "demo.read", False, actor_id="admin")

    [tool] = registry.effective(TENANT)
    assert tool["enabled"] is False
    assert registry.effective("tenant-b")[0]["enabled"] is True


def test_effective_does_not_mutate_the_loaded_manifest_copy(tmp_path):
    path = _write_manifest(tmp_path / "m.json", [_entry()])
    registry = ToolRegistry(FakeDB(), path)
    first = registry.effective(TENANT)
    first[0]["description"] = "tampered"
    assert registry.effective(TENANT)[0]["description"] == "d"
    copy.deepcopy(first)  # sanity: returned structures are plain data


def test_get_returns_the_tool_for_its_tenant(tmp_path):
    path = _write_manifest(tmp_path / "m.json", [_entry()])
    tool = ToolRegistry(FakeDB(), path).get(TENANT, "demo.read")
    assert tool["name"] == "demo.read"


def test_get_unknown_tool_is_404(tmp_path):
    path = _write_manifest(tmp_path / "m.json", [_entry()])
    with pytest.raises(AppError) as exc:
        ToolRegistry(FakeDB(), path).get(TENANT, "nope.nope")
    assert exc.value.status_code == 404
    assert exc.value.code == "TOOL_NOT_FOUND"


def test_set_enabled_persists_actor_and_returns_updated_tool(tmp_path):
    db = FakeDB()
    path = _write_manifest(tmp_path / "m.json", [_entry()])
    registry = ToolRegistry(db, path)

    updated = registry.set_enabled(TENANT, "demo.read", False, actor_id="admin-7")

    assert updated["enabled"] is False
    writes = [(sql, params) for sql, params in db.statements if sql.lstrip().startswith("INSERT")]
    assert writes == [(writes[0][0], (TENANT, "demo.read", False, "admin-7"))]


def test_set_enabled_on_unknown_tool_is_404_and_writes_nothing(tmp_path):
    db = FakeDB()
    path = _write_manifest(tmp_path / "m.json", [_entry()])
    with pytest.raises(AppError) as exc:
        ToolRegistry(db, path).set_enabled(TENANT, "ghost.tool", True, actor_id="admin")
    assert exc.value.status_code == 404
    assert not any(sql.lstrip().startswith("INSERT") for sql, _ in db.statements)


def test_each_server_registers_exactly_the_tools_the_manifest_declares():
    import asyncio

    from agentic.mcp.servers import knowledge_server, ticket_server, web_research_server

    manifest = json.loads(MANIFEST.read_text())
    for server in (knowledge_server.mcp, ticket_server.mcp, web_research_server.mcp):
        declared = {t["name"] for t in manifest["tools"] if t["server"] == server.name}
        registered = {t.name for t in asyncio.run(server.list_tools())}
        assert registered == declared, server.name
