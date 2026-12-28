import contextvars
import json
import logging

import pytest
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from agentic.core.config import Settings
from agentic.core.observability import context, logging as obs_logging, tracing
from agentic.core.observability.context import (
    current_actor,
    current_tenant,
    current_trace_id,
    new_trace_id,
    set_actor,
    set_tenant,
    set_trace_id,
)


def _fresh(fn):
    """Run fn in an empty context so values set by other tests do not leak in."""
    return contextvars.Context().run(fn)


# ---- context ---------------------------------------------------------------

def test_context_defaults_are_empty_strings():
    assert _fresh(current_trace_id) == ""
    assert _fresh(current_tenant) == ""
    assert _fresh(current_actor) == ""


def test_context_setters_round_trip_in_same_context():
    def run():
        set_trace_id("t-1")
        set_tenant("tenant-a")
        set_actor("user-7")
        return current_trace_id(), current_tenant(), current_actor()

    assert _fresh(run) == ("t-1", "tenant-a", "user-7")


def test_context_values_are_isolated_between_contexts():
    def writer():
        set_tenant("only-here")
        return current_tenant()

    assert _fresh(writer) == "only-here"
    assert _fresh(current_tenant) == ""


def test_new_trace_id_without_header_is_random_32_hex():
    a, b = new_trace_id(), new_trace_id()
    assert len(a) == 32 and int(a, 16) >= 0
    assert a != b


def test_new_trace_id_takes_w3c_trace_id():
    header = "00-0af7651916cd43dd8448eb211c80319c-b7ad6b7169203331-01"
    assert new_trace_id(header) == "0af7651916cd43dd8448eb211c80319c"


# ---- logging ---------------------------------------------------------------

def _record(msg="hello %s", args=("world",), exc_info=None):
    return logging.LogRecord("svc.name", logging.WARNING, __file__, 10, msg, args, exc_info)


def test_json_formatter_emits_structured_fields():
    out = _fresh(lambda: (set_trace_id("tr"), set_tenant("tn"), set_actor("ac"), obs_logging.JsonFormatter().format(_record()))[-1])
    payload = json.loads(out)
    assert payload["level"] == "WARNING"
    assert payload["logger"] == "svc.name"
    assert payload["msg"] == "hello world"
    assert payload["trace_id"] == "tr"
    assert payload["tenant_id"] == "tn"
    assert payload["actor_id"] == "ac"
    assert "ts" in payload
    assert "exc_type" not in payload


def test_json_formatter_nulls_missing_context():
    payload = json.loads(_fresh(lambda: obs_logging.JsonFormatter().format(_record(msg="plain", args=()))))
    assert payload["msg"] == "plain"
    assert payload["trace_id"] is None
    assert payload["tenant_id"] is None
    assert payload["actor_id"] is None


def test_json_formatter_records_exception_type():
    try:
        raise ValueError("bad")
    except ValueError:
        import sys

        exc_info = sys.exc_info()
    payload = json.loads(_fresh(lambda: obs_logging.JsonFormatter().format(_record(exc_info=exc_info))))
    assert payload["exc_type"] == "ValueError"


def test_configure_logging_installs_json_handler_and_silences_uvicorn_access():
    root = logging.getLogger()
    saved_handlers, saved_level = root.handlers[:], root.level
    access = logging.getLogger("uvicorn.access")
    saved_disabled = access.disabled
    try:
        obs_logging.configure_logging("DEBUG")
        assert root.level == logging.DEBUG
        assert len(root.handlers) == 1
        assert isinstance(root.handlers[0].formatter, obs_logging.JsonFormatter)
        assert access.disabled is True
    finally:
        root.handlers[:] = saved_handlers
        root.setLevel(saved_level)
        access.disabled = saved_disabled


def test_get_logger_returns_named_logger():
    assert obs_logging.get_logger("agentic.x") is logging.getLogger("agentic.x")


# ---- tracing ---------------------------------------------------------------

@pytest.fixture
def reset_tracing(monkeypatch):
    monkeypatch.setattr(tracing, "_configured", False)
    return monkeypatch


def test_configure_tracing_without_endpoint_sets_service_name(reset_tracing):
    installed = []
    reset_tracing.setattr(tracing.trace, "set_tracer_provider", lambda p: installed.append(p))
    settings = Settings(_env_file=None, otel_service_name="svc-under-test", otlp_endpoint=None)

    tracing.configure_tracing(settings)
    tracing.configure_tracing(settings)  # idempotent

    assert len(installed) == 1
    provider = installed[0]
    assert provider.resource.attributes["service.name"] == "svc-under-test"
    assert tracing._configured is True


def test_configure_tracing_with_endpoint_adds_otlp_exporter(reset_tracing):
    created = {}

    class FakeExporter:
        def __init__(self, endpoint):
            created["endpoint"] = endpoint

        def export(self, spans):
            from opentelemetry.sdk.trace.export import SpanExportResult

            return SpanExportResult.SUCCESS

        def shutdown(self):
            pass

        def force_flush(self, timeout_millis=30000):
            return True

    import opentelemetry.exporter.otlp.proto.http.trace_exporter as otlp_mod

    reset_tracing.setattr(otlp_mod, "OTLPSpanExporter", FakeExporter)
    installed = []
    reset_tracing.setattr(tracing.trace, "set_tracer_provider", lambda p: installed.append(p))

    tracing.configure_tracing(Settings(_env_file=None, otlp_endpoint="http://collector:4318/v1/traces"))

    assert created["endpoint"] == "http://collector:4318/v1/traces"
    assert len(installed) == 1
    processors = installed[0]._active_span_processor._span_processors
    assert any(type(p).__name__ == "BatchSpanProcessor" for p in processors)
    installed[0].shutdown()


def test_tracer_returns_an_opentelemetry_tracer():
    assert isinstance(tracing.tracer(), trace.Tracer)


def test_span_records_attributes_and_skips_none_values(monkeypatch):
    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    monkeypatch.setattr(tracing, "tracer", lambda: provider.get_tracer("test"))

    with tracing.span("policy.decide", tenant="t1", model=None, allowed=True) as s:
        assert s.is_recording()

    finished = exporter.get_finished_spans()
    assert len(finished) == 1
    assert finished[0].name == "policy.decide"
    assert dict(finished[0].attributes) == {"tenant": "t1", "allowed": True}
