"""Unit tests for the PRD-005 tool transports. The target module is a fake injected into sys.modules."""

from __future__ import annotations

import sys
import types

import pytest

from agentic.mcp import transports
from agentic.mcp.transports import InProcessTransport, transport_for

MODULE = "tests_fake_tool_module_prd_005"


@pytest.fixture
def fake_module(monkeypatch):
    module = types.ModuleType(MODULE)
    module.calls = []

    def run(**kwargs):
        module.calls.append(kwargs)
        return {"echo": kwargs}

    module.run = run
    monkeypatch.setitem(sys.modules, MODULE, module)
    InProcessTransport._cache.clear()
    yield module
    InProcessTransport._cache.clear()


def _tool(**overrides):
    tool = {"name": "demo.read", "module": MODULE, "function": "run", "transport": "in_process",
            "inject_context": False}
    tool.update(overrides)
    return tool


def test_in_process_call_passes_arguments_as_keywords(fake_module):
    result = InProcessTransport().call(_tool(), {"query": "vpn", "top_k": 3}, {"tenant_id": "t"})
    assert result == {"echo": {"query": "vpn", "top_k": 3}}
    assert fake_module.calls == [{"query": "vpn", "top_k": 3}]


def test_context_is_injected_only_when_the_tool_asks_for_it(fake_module):
    InProcessTransport().call(_tool(inject_context=True), {"query": "q"}, {"tenant_id": "t-1"})
    assert fake_module.calls[-1] == {"query": "q", "context": {"tenant_id": "t-1"}}


def test_model_supplied_context_argument_is_overwritten_by_platform_context(fake_module):
    InProcessTransport().call(_tool(inject_context=True), {"context": {"tenant_id": "evil"}},
                              {"tenant_id": "real"})
    assert fake_module.calls[-1]["context"] == {"tenant_id": "real"}


def test_model_supplied_context_is_passed_through_when_not_injected(fake_module):
    # inject_context false means the platform adds nothing; the schema layer must reject extra keys.
    InProcessTransport().call(_tool(inject_context=False), {"context": {"x": 1}}, {"tenant_id": "real"})
    assert fake_module.calls[-1] == {"context": {"x": 1}}


def test_resolved_callables_are_cached_per_module_and_function(fake_module, monkeypatch):
    imports = []
    real_import = transports.importlib.import_module

    def counting_import(name, *a, **k):
        imports.append(name)
        return real_import(name, *a, **k)

    monkeypatch.setattr(transports.importlib, "import_module", counting_import)
    transport = InProcessTransport()
    transport.call(_tool(), {}, {})
    transport.call(_tool(), {}, {})
    assert imports.count(MODULE) == 1
    assert (MODULE, "run") in InProcessTransport._cache


def test_unknown_module_raises_import_error(fake_module):
    with pytest.raises(ModuleNotFoundError):
        InProcessTransport().call(_tool(module="no.such.module_prd_005"), {}, {})


def test_transport_factory_returns_in_process_transport_for_in_process_tools():
    assert isinstance(transport_for({"transport": "in_process"}), InProcessTransport)


@pytest.mark.parametrize("transport", ["stdio", "http"])
def test_transport_factory_refuses_reserved_transports(transport):
    with pytest.raises(ValueError, match="is not enabled in this release"):
        transport_for({"transport": transport, "name": "x"})
