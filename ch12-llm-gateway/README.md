# ch12-llm-gateway

**Book chapter 12: Model Adapters, Structured Generation and Model Routing.** LLM gateway: routing by data classification, retries, fallback to an offline model, token budgets.

## Architecture and flow diagrams

### Architecture

```mermaid
flowchart LR
  Caller["Platform service caller (outside this chapter)"] --> GW["LLMGateway in gateway.py"]
  GW --> Cfg["Settings from agentic-core config"]
  GW --> Ctx["RunContext from agent_sdk contracts"]
  GW --> Route{"route by classification"}
  Route -- "azure_openai and cloud eligible" --> Az["AzureChatOpenAI client"]
  Route -- "otherwise or restricted" --> Off["OfflineChatModel local stand-in"]
  Az --> Cloud["Azure OpenAI chat deployment"]
  GW -. "fallback after retries" .-> Off
  GW --> Err["AppError 503 MODEL_PROVIDER_UNAVAILABLE"]
  GW --> Obs["span and logger from agentic-core observability"]
```

Source: [`docs/architecture.md`](docs/architecture.md)

### Request flow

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

Source: [`docs/request-flow.md`](docs/request-flow.md)

### Agentic flow

```mermaid
flowchart TD
  Start["invoke called"] --> Guards{"cancelled or over token budget?"}
  Guards -- "cancelled" --> Cancel["raise RunCancelled"]
  Guards -- "over budget" --> Budget["raise BudgetExceeded"]
  Guards -- "ok" --> Route["route classification to model"]
  Route --> Attempt["attempt model.invoke, up to 3 times"]
  Attempt --> Result{"provider returned?"}
  Result -- "yes" --> Record["add usage and emit model.call.completed"]
  Result -- "BudgetExceeded" --> Budget
  Result -- "other error" --> Backoff["log warning and sleep"]
  Backoff --> More{"attempts left?"}
  More -- "yes" --> Attempt
  More -- "no" --> Eligible{"cloud eligible and not offline model?"}
  Eligible -- "yes" --> Fallback["offline fallback, fallback_used true"]
  Eligible -- "no" --> Unavailable["raise AppError 503"]
  Fallback --> Record
  Record --> Return["return text"]
```

Source: [`docs/agentic-flow.md`](docs/agentic-flow.md)

### MCP and agent invocations

```mermaid
sequenceDiagram
  participant Agent as "Agent loop (outside this chapter)"
  participant GW as "LLMGateway.invoke"
  participant Route as "route classification"
  participant Model as "Model chosen"
  Agent->>GW: invoke(ctx, messages, purpose, classification)
  GW->>Route: route(classification)
  alt classification in public internal confidential and azure_openai
    Route-->>GW: AzureChatOpenAI and deployment name
  else restricted or other provider
    Route-->>GW: OfflineChatModel local stand-in
  end
  GW->>Model: invoke(messages)
  Model-->>GW: text
  GW-->>Agent: text
```

Source: [`docs/mcp-agent-invocations.md`](docs/mcp-agent-invocations.md)

## Contents

| File | Purpose |
|---|---|
| `agentic/llm/gateway.py` | LLM Gateway and model router. |
| `agentic/llm/offline.py` | Offline chat model: a deterministic LangChain BaseChatModel for local development, CI and the demo. |

## Shared package

`agentic-core` is the only shared package. This repo has no other chapter dependency.

## Bundled from other chapters

These modules are copies of the owning repo's files, so this repo runs without it. Coverage omits them: they are tested in the owning repo. Update a copy when the owner changes.

| File | Owned by |
|---|---|
| `agentic/agent_sdk/contracts.py` | `ch11-agent-runtime-sdk` |

## Third-party dependencies (pinned)

- `langchain-core==1.9.7`
- `langchain-openai==1.8.11`

## Install

This repo installs on its own, with `agentic-core` alongside it. Run from the monorepo root folder:

```bash
pip install -e agentic-core
pip install -e ch12-llm-gateway
```

## Tests

29 unit tests in `tests/unit/`.

```bash
cd ch12-llm-gateway
pytest tests/unit
pytest tests/unit --cov=agentic --cov-report=term-missing   # line coverage
```

## Namespace

Python namespace `agentic.*` (PEP 420). This repo ships the modules under its own `agentic/` subpackage, plus the bundled copies listed above.
