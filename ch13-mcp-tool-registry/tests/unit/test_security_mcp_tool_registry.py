import pytest

from agentic.core.config import Settings
from agentic.mcp.registry import ToolRegistry
from agentic.mcp.servers.web_research_server import EgressDenied, check_url


SETTINGS = Settings(jwt_secret="test-secret-that-is-long-enough-0123456789")


class _Unreachable:
    pass


def test_egress_allows_only_allowlisted_https_host():
    assert check_url("https://docs.intranet.example/policies/travel") == "docs.intranet.example"
    for bad in ["http://docs.intranet.example/x", "https://evil.example/x",
                "https://127.0.0.1/x", "https://169.254.169.254/latest"]:
        with pytest.raises(EgressDenied):
            check_url(bad)


def test_tool_manifest_loads_and_rejects_malformed_entries():
    entry = {"name": "x.y", "version": "1", "server": "s", "transport": "in_process", "module": "m",
             "function": "f", "risk": "read_only", "description": "d", "owner": "o", "trust_level": "first_party",
             "required_permissions": [], "policy_id": "p", "timeout_ms": 1, "max_output_bytes": 1,
             "input_schema": {}, "output_schema": {}}
    ToolRegistry.validate_entry(entry)
    bad = dict(entry, risk="pwn")
    with pytest.raises(ValueError):
        ToolRegistry.validate_entry(bad)
    with pytest.raises(ValueError):
        ToolRegistry.validate_entry({"name": "incomplete"})

