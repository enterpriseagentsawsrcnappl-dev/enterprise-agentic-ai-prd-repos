# Request flow of one model call through the LLM gateway

This chapter has no HTTP API, so the sequence starts at a platform service calling LLMGateway.invoke. The gateway checks cancellation and the token budget, routes the call by classification, retries the provider up to three times, and then records usage and emits a redacted completion event. The response is the text returned by the chosen model.

```mermaid
sequenceDiagram
  participant Caller as "Platform service (outside this chapter)"
  participant GW as "LLMGateway"
  participant Ctx as "RunContext"
  participant Model as "Model from route"
  participant Provider as "Azure OpenAI or offline model"
  Caller->>GW: invoke(ctx, messages, purpose, classification)
  GW->>Ctx: check_cancel and check_budget(estimated tokens)
  GW->>GW: route(classification)
  loop up to 3 attempts
    GW->>Model: invoke(messages)
    Model->>Provider: chat request
    alt provider error
      Provider-->>GW: exception
      GW->>GW: sleep 0.2 times 2 to the attempt
    else success
      Provider-->>GW: content
    end
  end
  alt retries exhausted and cloud eligible
    GW->>GW: offline fallback with fallback_used true
  else retries exhausted and not eligible
    GW-->>Caller: AppError 503 MODEL_PROVIDER_UNAVAILABLE
  end
  GW->>Ctx: add usage tokens, latency and cost
  GW->>Ctx: event model.call.completed
  GW-->>Caller: response text
```
