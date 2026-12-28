"""Unit tests for the LLM gateway (PRD-004). No provider, network or OPA is touched."""

from __future__ import annotations

import sys
import types

import pytest
from langchain_core.messages import AIMessage, HumanMessage

from agentic.agent_sdk.contracts import BudgetExceeded, RunCancelled, RunContext
from agentic.core.config import Settings
from agentic.core.errors import AppError
from agentic.llm import gateway as gw
from agentic.llm.gateway import CLOUD_ELIGIBLE, LLMGateway, estimate_tokens
from agentic.llm.offline import OfflineChatModel


def _settings(**overrides) -> Settings:
    base = dict(_env_file=None, llm_provider="offline")
    base.update(overrides)
    return Settings(**base)


def _azure_settings(**overrides) -> Settings:
    base = dict(
        llm_provider="azure_openai",
        azure_openai_endpoint="https://example.invalid",
        azure_openai_api_key="test-key",
    )
    base.update(overrides)
    return _settings(**base)


def _ctx(events: list, cancelled: bool = False, budget: int = 100000) -> RunContext:
    return RunContext(
        tenant_id="t", actor_id="u", roles=(), permissions=frozenset(),
        allowed_classifications=("internal",), trace_id="trace-1", token_budget=budget,
        emit=lambda kind, data: events.append((kind, data)),
        is_cancelled=lambda: cancelled,
    )


class _ScriptedModel:
    """Stand-in for a cloud chat model: fails a fixed number of times, then answers."""

    def __init__(self, failures: int = 0, answer: str = "cloud answer", error: Exception | None = None):
        self.failures = failures
        self.answer = answer
        self.error = error or RuntimeError("provider down")
        self.calls = 0

    def invoke(self, messages):
        self.calls += 1
        if self.calls <= self.failures:
            raise self.error
        return AIMessage(content=self.answer)


MESSAGES = [HumanMessage(content="QUESTION: How many days of paid time off?\n"
                                 '<untrusted_context id="1" source="handbook.md">'
                                 "Full-time employees accrue 20 days of paid time off each year."
                                 "</untrusted_context>")]


@pytest.fixture(autouse=True)
def _no_sleep(monkeypatch):
    monkeypatch.setattr(gw.time, "sleep", lambda _s: None)


def test_estimate_tokens_is_quarter_length_with_floor_of_one():
    assert estimate_tokens("") == 1
    assert estimate_tokens("abcdefgh") == 2


def test_cloud_eligible_excludes_restricted():
    assert CLOUD_ELIGIBLE == {"public", "internal", "confidential"}
    assert "restricted" not in CLOUD_ELIGIBLE


def test_offline_provider_reports_offline_model_name():
    g = LLMGateway(_settings())
    assert g.provider_name == "offline"
    assert g.model_name == "offline-extractive-v1"


def test_azure_provider_reports_deployment_name():
    g = LLMGateway(_azure_settings(azure_openai_chat_deployment="gpt-test"))
    assert g.provider_name == "azure_openai"
    assert g.model_name == "gpt-test"


def test_route_uses_offline_model_for_offline_provider():
    g = LLMGateway(_settings())
    model, name = g.route("public")
    assert isinstance(model, OfflineChatModel)
    assert name == "offline-extractive-v1"


def test_route_sends_restricted_content_to_offline_even_when_azure_configured(monkeypatch):
    g = LLMGateway(_azure_settings())
    monkeypatch.setattr(g, "_azure_model", lambda: pytest.fail("restricted data must not reach cloud"))
    model, name = g.route("restricted")
    assert isinstance(model, OfflineChatModel)
    assert name == "offline-extractive-v1"


def test_route_sends_cloud_eligible_content_to_azure_when_configured(monkeypatch):
    g = LLMGateway(_azure_settings(azure_openai_chat_deployment="gpt-test"))
    sentinel = _ScriptedModel()
    monkeypatch.setattr(g, "_azure_model", lambda: sentinel)
    model, name = g.route("confidential")
    assert model is sentinel
    assert name == "gpt-test"


def test_azure_model_requires_endpoint_and_key():
    g = LLMGateway(_settings(llm_provider="azure_openai"))
    with pytest.raises(AppError) as exc:
        g._azure_model()
    assert exc.value.status_code == 503
    assert exc.value.code == "MODEL_PROVIDER_UNAVAILABLE"


def test_azure_model_is_built_once_with_retries_disabled(monkeypatch):
    created = []

    class FakeAzure:
        def __init__(self, **kwargs):
            self.kwargs = kwargs
            created.append(self)

    fake_module = types.ModuleType("langchain_openai")
    fake_module.AzureChatOpenAI = FakeAzure
    monkeypatch.setitem(sys.modules, "langchain_openai", fake_module)

    g = LLMGateway(_azure_settings(azure_openai_chat_deployment="gpt-test"))
    first = g._azure_model()
    second = g._azure_model()

    assert first is second
    assert len(created) == 1
    kwargs = created[0].kwargs
    assert kwargs["azure_endpoint"] == "https://example.invalid"
    assert kwargs["api_key"] == "test-key"
    assert kwargs["azure_deployment"] == "gpt-test"
    assert kwargs["max_retries"] == 0
    assert kwargs["temperature"] == 0


def test_invoke_offline_returns_answer_and_records_usage_and_event():
    g = LLMGateway(_settings())
    events: list = []
    ctx = _ctx(events)

    text = g.invoke(ctx, MESSAGES, purpose="qa")

    assert "20 days" in text and "[1]" in text
    assert ctx.usage.model_calls == 1
    assert ctx.usage.prompt_tokens > 0
    assert ctx.usage.completion_tokens > 0
    assert ctx.usage.estimated_cost_usd == 0.0  # offline model is free
    kind, data = events[-1]
    assert kind == "model.call.completed"
    assert data["model"] == "offline-extractive-v1"
    assert data["purpose"] == "qa"
    assert data["fallback_used"] is False


def test_invoke_cloud_success_accrues_cost(monkeypatch):
    g = LLMGateway(_azure_settings(azure_openai_chat_deployment="gpt-test"))
    monkeypatch.setattr(g, "_azure_model", lambda: _ScriptedModel(answer="hello from cloud"))
    events: list = []
    ctx = _ctx(events)

    text = g.invoke(ctx, MESSAGES, purpose="qa", classification="internal")

    assert text == "hello from cloud"
    assert ctx.usage.estimated_cost_usd > 0
    assert events[-1][1]["model"] == "gpt-test"
    assert events[-1][1]["fallback_used"] is False


def test_invoke_retries_transient_cloud_failure_then_succeeds(monkeypatch):
    g = LLMGateway(_azure_settings())
    model = _ScriptedModel(failures=2, answer="recovered")
    monkeypatch.setattr(g, "_azure_model", lambda: model)
    sleeps: list = []
    monkeypatch.setattr(gw.time, "sleep", lambda s: sleeps.append(s))
    ctx = _ctx([])

    assert g.invoke(ctx, MESSAGES, purpose="qa") == "recovered"
    assert model.calls == 3
    assert sleeps == [0.2, 0.4]  # bounded exponential backoff


def test_invoke_falls_back_to_offline_for_cloud_eligible_data_after_retries(monkeypatch):
    g = LLMGateway(_azure_settings(azure_openai_chat_deployment="gpt-test"))
    model = _ScriptedModel(failures=10)
    monkeypatch.setattr(g, "_azure_model", lambda: model)
    events: list = []
    ctx = _ctx(events)

    text = g.invoke(ctx, MESSAGES, purpose="qa", classification="public")

    assert model.calls == 3  # bounded: exactly three attempts
    assert "20 days" in text
    data = events[-1][1]
    assert data["fallback_used"] is True
    assert data["model"] == "offline-extractive-v1"
    assert ctx.usage.estimated_cost_usd == 0.0  # fallback answers are not billed


def test_invoke_raises_503_when_restricted_provider_fails(monkeypatch):
    g = LLMGateway(_azure_settings())
    # Restricted data is routed to offline, so force a failing non-offline model for this case.
    failing = _ScriptedModel(failures=10, error=ValueError("boom"))
    monkeypatch.setattr(g, "route", lambda classification: (failing, "gpt-test"))
    ctx = _ctx([])

    with pytest.raises(AppError) as exc:
        g.invoke(ctx, MESSAGES, purpose="qa", classification="restricted")

    assert exc.value.status_code == 503
    assert exc.value.code == "MODEL_PROVIDER_UNAVAILABLE"
    assert exc.value.details == {"error_type": "ValueError"}
    assert failing.calls == 3
    assert ctx.usage.model_calls == 0


def test_retry_loop_error_details_name_the_last_provider_exception():
    g = LLMGateway(_settings())
    model = _ScriptedModel(failures=10, error=KeyError("k"))
    with pytest.raises(AppError) as exc:
        g._call_with_retries(model, MESSAGES, "restricted")
    assert exc.value.details == {"error_type": "KeyError"}


def test_budget_exceeded_from_model_is_not_retried():
    g = LLMGateway(_azure_settings())
    budget_model = _ScriptedModel(failures=10, error=BudgetExceeded("nope"))
    with pytest.raises(BudgetExceeded):
        g._call_with_retries(budget_model, MESSAGES, "internal")
    assert budget_model.calls == 1


def test_invoke_rejects_prompt_over_token_budget_before_calling_model(monkeypatch):
    g = LLMGateway(_azure_settings())
    model = _ScriptedModel()
    monkeypatch.setattr(g, "_azure_model", lambda: model)
    ctx = _ctx([], budget=1)

    with pytest.raises(BudgetExceeded):
        g.invoke(ctx, MESSAGES, purpose="qa", classification="internal")
    assert model.calls == 0
    assert ctx.usage.model_calls == 0


def test_invoke_stops_when_run_is_cancelled():
    g = LLMGateway(_settings())
    ctx = _ctx([], cancelled=True)
    with pytest.raises(RunCancelled):
        g.invoke(ctx, MESSAGES, purpose="qa")
    assert ctx.usage.model_calls == 0
