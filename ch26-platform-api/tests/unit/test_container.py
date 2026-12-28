"""Service container wiring (container.py). Heavy constructors that open connections or start threads are replaced."""

from __future__ import annotations

from unittest.mock import MagicMock

from agentic.platform import container as container_module
from agentic.platform.container import Container, build_container
from tests.unit.platform_fakes import FakeDB


def _patch_heavy_constructors(monkeypatch):
    registry = MagicMock(name="ToolRegistry")
    runtime = MagicMock(name="AgentRuntime")
    monkeypatch.setattr(container_module, "ToolRegistry", MagicMock(return_value=registry))
    monkeypatch.setattr(container_module, "AgentRuntime", MagicMock(return_value=runtime))
    return registry, runtime


def test_build_container_wires_every_service_from_injected_dependencies(monkeypatch, settings):
    registry, runtime = _patch_heavy_constructors(monkeypatch)
    db = FakeDB()
    pdp = MagicMock(name="pdp")
    limiter = MagicMock(name="limiter")

    c = build_container(settings, db=db, pdp=pdp, limiter=limiter)

    assert isinstance(c, Container)
    assert c.settings is settings and c.db is db and c.pdp is pdp and c.limiter is limiter
    assert c.registry is registry and c.runtime is runtime
    assert c.deps.gateway is c.gateway and c.deps.knowledge is c.knowledge
    assert c.deps.memory is c.memory and c.deps.approvals is c.approvals and c.deps.llm is c.llm
    assert c.connectors is not None and c.audit is not None and c.events is not None


def test_build_container_passes_settings_to_registry_and_runtime(monkeypatch, settings):
    registry_cls = MagicMock()
    runtime_cls = MagicMock()
    monkeypatch.setattr(container_module, "ToolRegistry", registry_cls)
    monkeypatch.setattr(container_module, "AgentRuntime", runtime_cls)
    build_container(settings, db=FakeDB(), pdp=MagicMock(), limiter=MagicMock())
    args = registry_cls.call_args.args
    assert args[1] == settings.tool_manifest_path
    kwargs = runtime_cls.call_args.kwargs
    assert kwargs["settings"] is settings and kwargs["deps"] is not None


def test_build_container_creates_database_and_limiter_when_not_injected(monkeypatch, settings):
    _patch_heavy_constructors(monkeypatch)
    db_cls = MagicMock(name="Database")
    limiter_cls = MagicMock(name="RateLimiter")
    monkeypatch.setattr(container_module, "Database", db_cls)
    monkeypatch.setattr(container_module, "RateLimiter", limiter_cls)
    monkeypatch.setattr(container_module, "OpaPolicyDecisionPoint", MagicMock(name="Opa"))

    c = build_container(settings)

    db_cls.assert_called_once_with(settings.database_url)
    limiter_cls.assert_called_once_with(settings.redis_url)
    assert c.db is db_cls.return_value and c.limiter is limiter_cls.return_value


def test_build_container_loads_eval_suites_only_when_dataset_dir_exists(monkeypatch, settings, tmp_path):
    _patch_heavy_constructors(monkeypatch)
    sentinel = {"knowledge-assistant-golden": object()}
    load = MagicMock(return_value=sentinel)
    monkeypatch.setattr(container_module, "load_suites", load)

    present = settings.model_copy(update={"eval_dataset_dir": str(tmp_path)})
    c = build_container(present, db=FakeDB(), pdp=MagicMock(), limiter=MagicMock())
    load.assert_called_once_with(str(tmp_path))
    assert c.suites is sentinel

    load.reset_mock()
    absent = settings.model_copy(update={"eval_dataset_dir": str(tmp_path / "missing")})
    c2 = build_container(absent, db=FakeDB(), pdp=MagicMock(), limiter=MagicMock())
    load.assert_not_called()
    assert c2.suites == {}


def test_container_shutdown_stops_runtime_and_closes_database(monkeypatch, settings):
    _patch_heavy_constructors(monkeypatch)
    db = MagicMock(name="db")
    c = build_container(settings, db=db, pdp=MagicMock(), limiter=MagicMock())
    c.shutdown()
    c.runtime.shutdown.assert_called_once()
    db.close.assert_called_once()
