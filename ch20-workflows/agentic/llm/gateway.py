"""LLM Gateway and model router (PRD-004).

Platform services never construct provider clients directly. They call LLMGateway.invoke(),
which applies: routing by data classification, token budgets, bounded retries, fallback
rules, usage accounting and a redacted telemetry event.
"""

from __future__ import annotations

import time
from typing import Sequence

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import BaseMessage

from agentic.agent_sdk.contracts import BudgetExceeded, RunContext
from agentic.core.config import Settings
from agentic.core.errors import AppError
from agentic.llm.offline import OfflineChatModel
from agentic.core.observability.logging import get_logger
from agentic.core.observability.tracing import span

log = get_logger(__name__)

# Classifications that may leave the platform boundary to a cloud model provider.
CLOUD_ELIGIBLE = frozenset({"public", "internal", "confidential"})


def estimate_tokens(text: str) -> int:
    return max(1, len(text) // 4)


class LLMGateway:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._offline = OfflineChatModel()
        self._azure: BaseChatModel | None = None

    @property
    def provider_name(self) -> str:
        return self.settings.llm_provider

    @property
    def model_name(self) -> str:
        if self.settings.llm_provider == "azure_openai":
            return self.settings.azure_openai_chat_deployment
        return self._offline.model_name

    def route(self, classification: str) -> tuple[BaseChatModel, str]:
        """Routing rule: restricted content never goes to a cloud provider."""
        if self.settings.llm_provider == "azure_openai" and classification in CLOUD_ELIGIBLE:
            return self._azure_model(), self.settings.azure_openai_chat_deployment
        return self._offline, self._offline.model_name

    def _azure_model(self) -> BaseChatModel:
        if self._azure is None:
            from langchain_openai import AzureChatOpenAI

            if not self.settings.azure_openai_endpoint or not self.settings.azure_openai_api_key:
                raise AppError(503, "MODEL_PROVIDER_UNAVAILABLE", "Azure OpenAI is not configured")
            self._azure = AzureChatOpenAI(
                azure_endpoint=self.settings.azure_openai_endpoint,
                api_key=self.settings.azure_openai_api_key.get_secret_value(),
                api_version=self.settings.azure_openai_api_version,
                azure_deployment=self.settings.azure_openai_chat_deployment,
                temperature=0,
                max_retries=0,  # retries are handled here so they are bounded and recorded
                timeout=30,
            )
        return self._azure

    def invoke(
        self,
        ctx: RunContext,
        messages: Sequence[BaseMessage],
        *,
        purpose: str,
        classification: str = "internal",
    ) -> str:
        ctx.check_cancel()
        prompt_text = "\n".join(str(m.content) for m in messages)
        ctx.check_budget(estimate_tokens(prompt_text))
        model, model_name = self.route(classification)
        with span("model.call", **{"model.name": model_name, "model.purpose": purpose}):
            text, latency_ms, used_fallback = self._call_with_retries(model, messages, classification)
        if used_fallback:
            model_name = self._offline.model_name
        prompt_tokens = estimate_tokens(prompt_text)
        completion_tokens = estimate_tokens(text)
        ctx.usage.model_calls += 1
        ctx.usage.prompt_tokens += prompt_tokens
        ctx.usage.completion_tokens += completion_tokens
        ctx.usage.latency_ms += latency_ms
        cost = (prompt_tokens / 1000) * self.settings.llm_cost_per_1k_prompt_usd + (
            completion_tokens / 1000
        ) * self.settings.llm_cost_per_1k_completion_usd
        if model_name != self._offline.model_name:
            ctx.usage.estimated_cost_usd += cost
        ctx.event("model.call.completed", {
            "model": model_name,
            "purpose": purpose,
            "latency_ms": round(latency_ms, 2),
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "estimated_cost_usd": round(cost, 6),
            "fallback_used": used_fallback,
        })
        return text

    def _call_with_retries(self, model: BaseChatModel, messages: Sequence[BaseMessage], classification: str) -> tuple[str, float, bool]:
        last_error: Exception | None = None
        for attempt in range(3):  # bounded: no unbounded retries (PRD-002)
            started = time.perf_counter()
            try:
                result = model.invoke(list(messages))
                latency = (time.perf_counter() - started) * 1000
                return str(result.content), latency, False
            except BudgetExceeded:
                raise
            except Exception as exc:  # provider error: map to a stable platform code
                last_error = exc
                log.warning("model provider error on attempt %d: %s", attempt + 1, type(exc).__name__)
                time.sleep(0.2 * (2**attempt))
        if classification in CLOUD_ELIGIBLE and model is not self._offline:
            # Fallback is allowed only where the data classification permits a non-cloud answer path.
            started = time.perf_counter()
            text = str(self._offline.invoke(list(messages)).content)
            return text, (time.perf_counter() - started) * 1000, True
        raise AppError(503, "MODEL_PROVIDER_UNAVAILABLE", "The model provider is unavailable",
                       {"error_type": type(last_error).__name__ if last_error else None})
